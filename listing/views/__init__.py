from drf_spectacular.utils import extend_schema, inline_serializer
from fcm_django.models import FCMDevice
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.db import IntegrityError, transaction
from django.utils import timezone

from ..models import Favorite, Inquiry, Notification, Property, PropertyOffer
from ..notifications import queue_notification_email, queue_push_notification
from ..permissions import IsApprovedProvider
from .properties import (
    PROPERTY_PREFETCHES,
    PropertyDetailView,
    PropertyListCreateView,
    PropertyModerationView,
    ProviderPropertyListCreateView,
    filter_visible_properties,
)
from ..serializers import (
    FavoriteSerializer,
    InquirySerializer,
    InquiryStatusSerializer,
    PropertyOfferSerializer,
    PropertyOfferStatusSerializer,
    NotificationMiniSerializer,
    FCMDeviceSerializer,
)

__all__ = [
    "PROPERTY_PREFETCHES",
    "PropertyDetailView",
    "PropertyListCreateView",
    "PropertyModerationView",
    "ProviderPropertyListCreateView",
    "filter_visible_properties",
]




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
        visible_properties = filter_visible_properties(Property.objects.all(), self.request.user)
        return (
            Favorite.objects.filter(user=self.request.user, property__in=visible_properties)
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
                queue_notification_email(
                    subject=f"New inquiry for {property_instance.title}",
                    message=f"A seeker sent a new {inquiry.inquiry_type} request.",
                    recipient_list=[property_instance.created_by.email],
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
        queue_notification_email(
            subject=f"Update on your inquiry for {inquiry.property.title}",
            message=inquiry.provider_response or f"Your inquiry status is now {inquiry.status}.",
            recipient_list=[inquiry.seeker.email],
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
            queue_notification_email(
                subject=f"New {offer.offer_type} for {property_instance.title}",
                message=f"A seeker submitted {offer.amount} {offer.currency}.",
                recipient_list=[property_instance.created_by.email],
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
            queue_notification_email(
                subject=f"Offer update for {property_instance.title}",
                message=offer.provider_response or f"Your offer was {offer.status}.",
                recipient_list=[offer.seeker.email],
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
