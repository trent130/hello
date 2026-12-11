from django.conf import settings
from django.middleware.csrf import CsrfViewMiddleware
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.exceptions import PermissionDenied


class CookieJWTAuthentication(JWTAuthentication):
    """Accept the standard Bearer token and the browser auth cookie."""

    def authenticate(self, request):
        header = self.get_header(request)
        if header is not None:
            return super().authenticate(request)

        raw_token = request.COOKIES.get(settings.AUTH_ACCESS_COOKIE)
        if not raw_token:
            return None

        if request.method not in {"GET", "HEAD", "OPTIONS", "TRACE"}:
            enforce_csrf(request)

        validated_token = self.get_validated_token(raw_token)
        return self.get_user(validated_token), validated_token


def _csrf_check_target(request):
    """Dummy view so the middleware's public ``process_view`` hook can run."""


def enforce_csrf(request):
    """Run Django's supported CSRF checks for a cookie-authenticated request.

    ``CsrfViewMiddleware.process_view`` is the public hook Django itself uses
    for views; running it against a dummy view checks the token *and* the
    Origin/Referer headers without relying on the private ``_check_token``.
    """
    middleware = CsrfViewMiddleware(lambda _request: None)
    response = middleware.process_view(request, _csrf_check_target, (), {})
    if response is not None:
        raise PermissionDenied("CSRF validation failed.")
