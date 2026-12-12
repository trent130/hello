from functools import partial

from .serializers import (
    FavoriteSerializer,
    InquirySerializer,
    InquiryStatusSerializer,
    PropertyOfferSerializer,
    PropertyOfferStatusSerializer,
    NotificationMiniSerializer,
    FCMDeviceSerializer,
    PropertySerializer,
)
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import status, generics, permissions, serializers
from rest_framework.filters import OrderingFilter, SearchFilter
from .models import Favorite, Inquiry, Property, Notification, PropertyOffer
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from .filters import PropertyFilter
from fcm_django.models import FCMDevice
from django.shortcuts import get_object_or_404
from django.db import IntegrityError, transaction
from django.db import models
from django.utils import timezone
from django.core.mail import send_mail
from .permissions import CanManageListings, IsApprovedProvider, IsStaff
from .notifications import queue_push_notification

PROPERTY_PREFETCHES = (
    "images",
    "features",
)


# property views
class PropertyListCreateView(generics.ListCreateAPIView):
    queryset = (
        Property.objects.select_related("created_by")
        .prefetch_related(*PROPERTY_PREFETCHES)
        .all()
        .order_by("-listed_at")
    )
    serializer_class = PropertySerializer
    filter_backends = (DjangoFilterBackend, SearchFilter, OrderingFilter)
    filterset_class = PropertyFilter
    search_fields = ["title", "description", "city", "address"]
    ordering_fields = ["price", "listed_at"]
    ordering = ["-listed_at"]
    permission_classes = [CanManageListings]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.method == "GET":
            return queryset.filter(
                moderation_status="published", status__in=("available", "pending")
            )
        return queryset

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, moderation_status="pending_review")


class ProviderPropertyListCreateView(generics.ListCreateAPIView):
    serializer_class = PropertySerializer
    permission_classes = [IsApprovedProvider]
    filter_backends = (DjangoFilterBackend, SearchFilter, OrderingFilter)
    filterset_class = PropertyFilter
    search_fields = ["title", "description", "city", "address", "county", "neighborhood"]
    ordering_fields = ["price", "listed_at", "updated_at"]
    ordering = ["-updated_at"]

    def get_queryset(self):
        queryset = (
            Property.objects.select_related("created_by")
            .prefetch_related(*PROPERTY_PREFETCHES)
            .all()
        )
        if not self.request.user.is_authenticated:
            # Schema generation inspects the view with an AnonymousUser.
            return queryset.none()
        if self.request.user.is_staff:
            return queryset
        return queryset.filter(created_by=self.request.user)

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, moderation_status="pending_review")


class PropertyDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = (
        Property.objects.select_related("created_by").prefetch_related(*PROPERTY_PREFETCHES).all()
    )
    serializer_class = PropertySerializer
    permission_classes = [CanManageListings]
    lookup_field = "slug"

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        if user.is_authenticated and (user.is_staff or user.can_manage_listings):
            return queryset.filter(
                models.Q(moderation_status="published") | models.Q(created_by=user)
            )
        return queryset.filter(moderation_status="published")

    def perform_update(self, serializer):
        if self.request.user.is_staff:
            serializer.save()
        else:
            serializer.save(moderation_status="pending_review")

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        try:
            instance.delete()
        except models.ProtectedError:
            # Payment/offer records are immutable financial history (B-02/S-04).
            return Response(
                {"detail": "This listing has payment or offer history and cannot be deleted."},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class PropertyModerationView(generics.UpdateAPIView):
    queryset = Property.objects.all()
    serializer_class = PropertySerializer
    permission_classes = [IsStaff]
    lookup_field = "slug"

    @extend_schema(
        request=inline_serializer(
            name="PropertyModerationRequest",
            fields={
                "moderation_status": serializers.ChoiceField(
                    choices=Property.MODERATION_STATUS_CHOICES
                )
            },
        ),
        responses=PropertySerializer,
    )
    def update(self, request, *args, **kwargs):
        property_instance = self.get_object()
        moderation_status = request.data.get("moderation_status")
        valid_statuses = {choice[0] for choice in Property.MODERATION_STATUS_CHOICES}
        if moderation_status not in valid_statuses:
            return Response(
                {"moderation_status": "Choose a valid moderation status."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        property_instance.moderation_status = moderation_status
        property_instance.moderated_by = request.user
        property_instance.moderated_at = timezone.now()
        property_instance.save(
            update_fields=["moderation_status", "moderated_by", "moderated_at", "updated_at"]
        )
        return Response(PropertySerializer(property_instance, context={"request": request}).data)


class FavoriteToggleView(generics.GenericAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = FavoriteSerializer
    throttle_scope = "marketplace_write"

    def post(self, request, slug):
        property_instance = get_object_or_404(Property, slug=slug, moderation_status="published")
        favorite, created = Favorite.objects.get_or_create(
            user=request.user, property=property_instance
        )
        return Response(
            self.get_serializer(favorite).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    def delete(self, request, slug):
        deleted, _ = Favorite.objects.filter(
            user=request.user,
            property__slug=slug,
        ).delete()
        if not deleted:
            return Response({"detail": "Favorite not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)


class FavoriteListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = FavoriteSerializer

    def get_queryset(self):
        return (
            Favorite.objects.filter(user=self.request.user)
            .select_related("property__created_by")
            .prefetch_related(
                "property__images",
                "property__features",
            )
        )


class InquiryCreateView(generics.CreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = InquirySerializer
    throttle_scope = "marketplace_write"

    def create(self, request, *args, **kwargs):
        property_instance = get_object_or_404(
            Property,
            slug=kwargs["slug"],
            moderation_status="published",
        )
        if property_instance.created_by_id == request.user.id:
            return Response(
                {"detail": "You cannot inquire about your own listing."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            inquiry = serializer.save(property=property_instance, seeker=request.user)
            if property_instance.created_by_id:
                message = f"New inquiry received for {property_instance.title}."
                Notification.objects.create(
                    user=property_instance.created_by,
                    message=message,
                )
                transaction.on_commit(
                    partial(
                        send_mail,
                        subject=f"New inquiry for {property_instance.title}",
                        message=f"A seeker sent a new {inquiry.inquiry_type} request.",
                        from_email=None,
                        recipient_list=[property_instance.created_by.email],
                        fail_silently=True,
                    )
                )
                queue_push_notification(property_instance.created_by, message)
        return Response(self.get_serializer(inquiry).data, status=status.HTTP_201_CREATED)


class SeekerInquiryListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = InquirySerializer

    def get_queryset(self):
        return Inquiry.objects.filter(seeker=self.request.user).select_related("property", "seeker")


class ProviderInquiryListView(generics.ListAPIView):
    permission_classes = [IsApprovedProvider]
    serializer_class = InquirySerializer

    def get_queryset(self):
        queryset = Inquiry.objects.select_related("property", "seeker")
        if self.request.user.is_staff:
            return queryset
        return queryset.filter(property__created_by=self.request.user)


class ProviderInquiryUpdateView(generics.UpdateAPIView):
    permission_classes = [IsApprovedProvider]
    serializer_class = InquiryStatusSerializer
    lookup_url_kwarg = "pk"
    throttle_scope = "marketplace_write"

    def get_queryset(self):
        queryset = Inquiry.objects.all()
        if self.request.user.is_staff:
            return queryset
        return queryset.filter(property__created_by=self.request.user)

    def perform_update(self, serializer):
        inquiry = serializer.save()
        message = f"The provider replied to your inquiry about {inquiry.property.title}."
        Notification.objects.create(
            user=inquiry.seeker,
            message=message,
        )
        transaction.on_commit(
            partial(
                send_mail,
                subject=f"Update on your inquiry for {inquiry.property.title}",
                message=inquiry.provider_response
                or f"Your inquiry status is now {inquiry.status}.",
                from_email=None,
                recipient_list=[inquiry.seeker.email],
                fail_silently=True,
            )
        )
        queue_push_notification(inquiry.seeker, message)


def expire_property_offers(queryset):
    queryset.filter(
        status="submitted",
        expires_at__isnull=False,
        expires_at__lte=timezone.now(),
    ).update(status="expired", updated_at=timezone.now())


class PropertyOfferCreateView(generics.CreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = PropertyOfferSerializer
    throttle_scope = "marketplace_write"

    def create(self, request, *args, **kwargs):
        property_instance = get_object_or_404(
            Property,
            slug=kwargs["slug"],
            moderation_status="published",
            status__in=("available", "pending"),
        )
        if property_instance.created_by_id == request.user.id:
            return Response(
                {"detail": "You cannot make an offer on your own listing."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not property_instance.created_by_id:
            return Response(
                {"detail": "This listing is not connected to a provider yet."},
                status=status.HTTP_409_CONFLICT,
            )
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            offer = serializer.save(
                property=property_instance,
                seeker=request.user,
                provider=property_instance.created_by,
                currency=property_instance.currency,
            )
            message = f"New {offer.offer_type} received for {property_instance.title}."
            Notification.objects.create(
                user=property_instance.created_by,
                message=message,
            )
            transaction.on_commit(
                partial(
                    send_mail,
                    subject=f"New {offer.offer_type} for {property_instance.title}",
                    message=f"A seeker submitted {offer.amount} {offer.currency}.",
                    from_email=None,
                    recipient_list=[property_instance.created_by.email],
                    fail_silently=True,
                )
            )
            queue_push_notification(property_instance.created_by, message)
        return Response(self.get_serializer(offer).data, status=status.HTTP_201_CREATED)


class SeekerOfferListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = PropertyOfferSerializer

    def get_queryset(self):
        queryset = PropertyOffer.objects.filter(seeker=self.request.user).select_related(
            "property", "seeker"
        )
        expire_property_offers(queryset)
        return queryset


class SeekerOfferWithdrawView(generics.UpdateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = PropertyOfferSerializer
    throttle_scope = "marketplace_write"

    def get_queryset(self):
        return PropertyOffer.objects.filter(seeker=self.request.user).select_related(
            "property", "seeker"
        )

    def update(self, request, *args, **kwargs):
        with transaction.atomic():
            offer = get_object_or_404(
                self.get_queryset().select_for_update(),
                pk=kwargs["pk"],
            )
            if offer.status != "submitted":
                return Response(
                    {"detail": "Only submitted offers can be withdrawn."},
                    status=status.HTTP_409_CONFLICT,
                )
            offer.status = "withdrawn"
            offer.save(update_fields=["status", "updated_at"])
            if offer.provider_id:
                message = (
                    f"The seeker withdrew their {offer.offer_type} for {offer.property.title}."
                )
                Notification.objects.create(
                    user=offer.provider,
                    message=message,
                )
                queue_push_notification(offer.provider, message)
        return Response(self.get_serializer(offer).data)


class ProviderOfferListView(generics.ListAPIView):
    permission_classes = [IsApprovedProvider]
    serializer_class = PropertyOfferSerializer

    def get_queryset(self):
        queryset = PropertyOffer.objects.select_related("property", "seeker", "provider")
        if not self.request.user.is_staff:
            queryset = queryset.filter(provider=self.request.user)
        expire_property_offers(queryset)
        return queryset


class ProviderOfferUpdateView(generics.UpdateAPIView):
    permission_classes = [IsApprovedProvider]
    serializer_class = PropertyOfferStatusSerializer
    lookup_url_kwarg = "pk"
    throttle_scope = "marketplace_write"

    def get_queryset(self):
        queryset = PropertyOffer.objects.select_related("property", "seeker", "provider")
        if self.request.user.is_staff:
            return queryset
        return queryset.filter(provider=self.request.user)

    def update(self, request, *args, **kwargs):
        with transaction.atomic():
            offer = get_object_or_404(self.get_queryset().select_for_update(), pk=kwargs["pk"])
            property_instance = get_object_or_404(
                Property.objects.select_for_update(),
                pk=offer.property_id,
            )
            if offer.status != "submitted":
                return Response(
                    {"detail": "Only submitted offers can be reviewed."},
                    status=status.HTTP_409_CONFLICT,
                )
            if offer.expires_at and offer.expires_at <= timezone.now():
                offer.status = "expired"
                offer.save(update_fields=["status", "updated_at"])
                return Response(
                    {"detail": "This offer has expired."},
                    status=status.HTTP_409_CONFLICT,
                )
            serializer = self.get_serializer(offer, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            new_status = serializer.validated_data.get("status")
            if new_status == "accepted":
                accepted_exists = (
                    PropertyOffer.objects.filter(
                        property=property_instance,
                        status="accepted",
                    )
                    .exclude(pk=offer.pk)
                    .exists()
                )
                if accepted_exists:
                    return Response(
                        {"detail": "This listing already has an accepted offer."},
                        status=status.HTTP_409_CONFLICT,
                    )
            offer = serializer.save()
            message = f"Your {offer.offer_type} for {property_instance.title} was {offer.status}."
            Notification.objects.create(
                user=offer.seeker,
                message=message,
            )
            transaction.on_commit(
                partial(
                    send_mail,
                    subject=f"Offer update for {property_instance.title}",
                    message=offer.provider_response or f"Your offer was {offer.status}.",
                    from_email=None,
                    recipient_list=[offer.seeker.email],
                    fail_silently=True,
                )
            )
            queue_push_notification(offer.seeker, message)
        return Response(PropertyOfferSerializer(offer, context={"request": request}).data)


# notification views


class NotificationListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = NotificationMiniSerializer

    def get_queryset(self):
        user = self.request.user
        queryset = Notification.objects.filter(user=user, is_read=False).order_by("-received_at")
        return queryset


class NotificationAPIView(generics.RetrieveDestroyAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = NotificationMiniSerializer

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user)


class MarkAllAsReadView(generics.GenericAPIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        request=None,
        responses={
            200: inline_serializer(
                name="MarkAllAsReadResponse",
                fields={"detail": serializers.CharField()},
            )
        },
    )
    def post(self, request):
        user = self.request.user
        Notification.objects.filter(user=user, is_read=False).update(is_read=True)
        return Response({"detail": "Notifications marked as read."}, status=status.HTTP_200_OK)


class CreateDeviceAPIView(generics.CreateAPIView):
    """Register an FCM device token for the current user.

    Push delivery is not wired yet: devices are only stored (B-38).
    """

    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = "marketplace_write"
    serializer_class = FCMDeviceSerializer

    def create(self, request):
        user = request.user
        serializer = FCMDeviceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        registration_id = serializer.validated_data.get("registration_id")
        device_type = serializer.validated_data.get("type")
        existing = FCMDevice.objects.filter(
            user=user,
            registration_id=registration_id,
            type=device_type,
        ).first()
        if existing:
            return Response(FCMDeviceSerializer(existing).data, status=status.HTTP_200_OK)
        try:
            serializer.save(user=user)
        except IntegrityError as exc:
            raise serializers.ValidationError(
                {"detail": "This device could not be registered."}
            ) from exc
        return Response(serializer.data, status=status.HTTP_201_CREATED)
