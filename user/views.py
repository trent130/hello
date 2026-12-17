import logging

from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import generics, permissions, serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
from rest_framework.decorators import api_view, permission_classes
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError, InvalidToken
from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from .authentication import (
    LOGIN_AT_CLAIM,
    claim_refresh_token,
    denylist_access_token,
    enforce_csrf,
    revoke_refresh_tokens,
)
from .models import CustomUser, ProviderApplication
from .serializers import (
    CustomUserSerializer,
    LoginSerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    ProviderApplicationReviewSerializer,
    ProviderApplicationSerializer,
    RefreshRotationSerializer,
)
from .throttles import LoginEmailRateThrottle

logger = logging.getLogger(__name__)


# custom user views
class ProviderApplicationCreateView(generics.ListCreateAPIView):
    serializer_class = ProviderApplicationSerializer
    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = "provider_application"

    def get_throttles(self):
        # Reads must not consume the tight 3/day application budget.
        if self.request.method in permissions.SAFE_METHODS:
            return [AnonRateThrottle(), UserRateThrottle()]
        return super().get_throttles()

    def get_queryset(self):
        if self.request.user.is_staff:
            return ProviderApplication.objects.select_related("user", "reviewed_by").all()
        return ProviderApplication.objects.filter(user=self.request.user).select_related("user")

    def perform_create(self, serializer):
        try:
            serializer.save(user=self.request.user)
        except IntegrityError as exc:
            raise ValidationError(
                {"detail": "You already have a provider application under review."}
            ) from exc


class ProviderApplicationReviewView(generics.UpdateAPIView):
    queryset = ProviderApplication.objects.select_related("user")
    serializer_class = ProviderApplicationSerializer
    permission_classes = [permissions.IsAdminUser]

    def update(self, request, *args, **kwargs):
        application = self.get_object()
        serializer = ProviderApplicationReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        next_status = serializer.validated_data["status"]
        with transaction.atomic():
            application.status = next_status
            application.review_notes = serializer.validated_data["review_notes"]
            application.reviewed_by = request.user
            application.reviewed_at = timezone.now()
            application.save(
                update_fields=["status", "review_notes", "reviewed_by", "reviewed_at", "updated_at"]
            )
            user = application.user
            user.provider_status = next_status
            user.is_pending_type_change = False
            if next_status == "approved":
                user.user_type = application.requested_type
            user.save(update_fields=["provider_status", "is_pending_type_change", "user_type"])
        return Response(ProviderApplicationSerializer(application).data)


class UserRegistrationView(generics.CreateAPIView):
    queryset = CustomUser.objects.all()
    serializer_class = CustomUserSerializer
    permission_classes = [permissions.AllowAny]
    throttle_scope = "register"

    def create(self, request, *args, **kwargs):
        enforce_csrf(request)
        serializer = self.get_serializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        # Return validation errors instead of data on failure
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class UserLoginView(generics.GenericAPIView):
    serializer_class = LoginSerializer
    queryset = CustomUser.objects.all()
    permission_classes = [permissions.AllowAny]
    throttle_scope = "login"

    def get_throttles(self):
        # Keep the default per-IP/scoped buckets and add the per-account one.
        return [*super().get_throttles(), LoginEmailRateThrottle()]

    def post(self, request, *args, **kwargs):
        enforce_csrf(request)
        serializer = self.get_serializer(data=request.data)
        if serializer.is_valid():
            user = serializer.validated_data["user"]
            refresh = RefreshToken.for_user(user)
            access = refresh.access_token
            # Signed anchor for the absolute session lifetime; rotation keeps it.
            refresh[LOGIN_AT_CLAIM] = int(timezone.now().timestamp())
            response = Response(
                {
                    "message": "login successful",
                    "user": {
                        "id": str(user.id),
                        "username": user.username,
                        "email": user.email,
                        "first_name": user.first_name,
                        "last_name": user.last_name,
                        "user_type": user.user_type,
                        "provider_status": user.provider_status,
                    },
                },
                status=status.HTTP_200_OK,
            )
            set_auth_cookies(response, str(access), str(refresh))
            return response
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


def get_csrf_token(request):
    csrf_token = get_token(request)
    return JsonResponse({"csrfToken": csrf_token})


@extend_schema(exclude=True)
@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def check_authentification(request):
    user = request.user if request.user and request.user.is_authenticated else None
    if user:
        return Response(
            {
                "authenticated": True,
                "username": user.username,
                "email": user.email,
            }
        )
    return Response({"authenticated": False})


@extend_schema(
    request=None,
    responses={
        200: inline_serializer(
            name="LogoutResponse",
            fields={"message": serializers.CharField()},
        )
    },
)
@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def logout_view(request):
    enforce_csrf(request)
    user = request.user if request.user and request.user.is_authenticated else None
    raw_access = request.COOKIES.get(settings.AUTH_ACCESS_COOKIE)
    if raw_access:
        # The access token is stateless; revoke its jti until it expires.
        denylist_access_token(raw_access)
    authorization = request.META.get("HTTP_AUTHORIZATION", "")
    scheme, _, bearer = authorization.partition(" ")
    if scheme.lower() == "bearer" and bearer.strip():
        denylist_access_token(bearer.strip())
    raw_refresh = request.COOKIES.get(settings.AUTH_REFRESH_COOKIE)
    if raw_refresh:
        try:
            RefreshToken(raw_refresh).blacklist()
        except TokenError:
            pass
    if user is not None:
        # The refresh cookie is path-scoped to the refresh endpoint, so a
        # browser never sends it here. Revoke every session for this user
        # instead of relying on the cookie.
        revoke_refresh_tokens(user)
    logout(request)
    response = Response({"message": "Logged out"}, status=status.HTTP_200_OK)
    response.delete_cookie(settings.SESSION_COOKIE_NAME)
    response.delete_cookie(settings.CSRF_COOKIE_NAME)
    response.delete_cookie(settings.AUTH_ACCESS_COOKIE, path="/")
    response.delete_cookie(settings.AUTH_REFRESH_COOKIE, path=reverse("api-auth-refresh"))
    return response


def set_auth_cookies(response, access_token, refresh_token):
    cookie_options = {
        "httponly": True,
        "secure": settings.AUTH_COOKIE_SECURE,
        "samesite": settings.AUTH_COOKIE_SAMESITE,
    }
    response.set_cookie(
        settings.AUTH_ACCESS_COOKIE,
        access_token,
        path="/",
        max_age=int(settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"].total_seconds()),
        **cookie_options,
    )
    response.set_cookie(
        settings.AUTH_REFRESH_COOKIE,
        refresh_token,
        path=reverse("api-auth-refresh"),
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        **cookie_options,
    )


class CookieTokenRefreshView(generics.GenericAPIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "refresh"

    @extend_schema(
        request=None,
        responses={
            200: inline_serializer(
                name="TokenRefreshResponse",
                fields={"message": serializers.CharField()},
            ),
            401: inline_serializer(
                name="TokenRefreshError",
                fields={"detail": serializers.CharField()},
            ),
        },
    )
    def post(self, request, *args, **kwargs):
        enforce_csrf(request)
        raw_refresh = request.COOKIES.get(settings.AUTH_REFRESH_COOKIE)
        if not raw_refresh:
            return Response(
                {"detail": "Refresh token is required."}, status=status.HTTP_401_UNAUTHORIZED
            )
        try:
            # Exactly one concurrent request can claim a given refresh token;
            # the rest get 401 instead of minting parallel token chains.
            raw_refresh = claim_refresh_token(raw_refresh)
            serializer = RefreshRotationSerializer(data={"refresh": raw_refresh})
            serializer.is_valid(raise_exception=True)
            tokens = serializer.validated_data
            response = Response({"message": "Token refreshed."}, status=status.HTTP_200_OK)
            set_auth_cookies(response, tokens["access"], tokens.get("refresh", raw_refresh))
            return response
        except TokenError as exc:
            raise InvalidToken(str(exc)) from exc


@extend_schema(responses=CustomUserSerializer)
@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def auth_me(request):
    user = request.user
    return Response(
        {
            "id": str(user.id),
            "username": user.username,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "user_type": user.user_type,
            "provider_status": user.provider_status,
        }
    )


class PasswordResetRequestView(generics.GenericAPIView):
    """Always answers 200: the response must not reveal whether the email exists."""

    serializer_class = PasswordResetRequestSerializer
    permission_classes = [permissions.AllowAny]
    throttle_scope = "password_reset"

    @extend_schema(
        request=PasswordResetRequestSerializer,
        responses={
            200: inline_serializer(
                name="PasswordResetRequestResponse",
                fields={"detail": serializers.CharField()},
            )
        },
    )
    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip()
        user = CustomUser.objects.filter(email__iexact=email, is_active=True).first()
        if user is not None and user.has_usable_password():
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            reset_url = f"{settings.FRONTEND_URL}/reset-password?uid={uid}&token={token}"
            try:
                send_mail(
                    subject="Reset your Nyumba password",
                    message=(
                        "We received a request to reset the password for this address.\n\n"
                        f"Open this link to choose a new password:\n{reset_url}\n\n"
                        "The link works once and expires in "
                        f"{settings.PASSWORD_RESET_TIMEOUT // 60} minutes. "
                        "If you did not ask for a reset, you can ignore this e-mail."
                    ),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[user.email],
                )
            except Exception:  # pragma: no cover - backend failure must not leak existence
                logger.exception("Password reset e-mail could not be sent.")
        return Response(
            {"detail": "If an account exists for that address, a reset e-mail has been sent."}
        )


class PasswordResetConfirmView(generics.GenericAPIView):
    serializer_class = PasswordResetConfirmSerializer
    permission_classes = [permissions.AllowAny]
    throttle_scope = "password_reset_confirm"

    @extend_schema(
        request=PasswordResetConfirmSerializer,
        responses={
            200: inline_serializer(
                name="PasswordResetConfirmResponse",
                fields={"detail": serializers.CharField()},
            )
        },
    )
    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])
        revoke_refresh_tokens(user)
        return Response({"detail": "Password has been reset."})


class PasswordChangeView(generics.GenericAPIView):
    serializer_class = PasswordChangeSerializer
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        request=PasswordChangeSerializer,
        responses={
            200: inline_serializer(
                name="PasswordChangeResponse",
                fields={"detail": serializers.CharField()},
            )
        },
    )
    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        revoke_refresh_tokens(request.user)
        return Response({"detail": "Password changed."})


@extend_schema(exclude=True)
@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def deprecated_token_endpoint(request):
    return Response(
        {
            "detail": "Bearer token endpoints are retired. Use the HttpOnly cookie authentication endpoints."
        },
        status=status.HTTP_410_GONE,
    )
