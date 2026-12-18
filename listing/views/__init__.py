from django.db import IntegrityError
from drf_spectacular.utils import extend_schema, inline_serializer
from fcm_django.models import FCMDevice
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response

from ..models import Notification
from ..serializers import (
    FCMDeviceSerializer,
    NotificationMiniSerializer,
)
from .favorites import FavoriteListView, FavoriteToggleView
from .offers import (
    PropertyOfferCreateView,
    ProviderOfferListView,
    ProviderOfferUpdateView,
    SeekerOfferListView,
    SeekerOfferWithdrawView,
    expire_property_offers,
)
from .inquiries import (
    InquiryCreateView,
    ProviderInquiryListView,
    ProviderInquiryUpdateView,
    SeekerInquiryListView,
)
from .properties import (
    PROPERTY_PREFETCHES,
    PropertyDetailView,
    PropertyListCreateView,
    PropertyModerationView,
    ProviderPropertyListCreateView,
    filter_visible_properties,
)

__all__ = [
    "PROPERTY_PREFETCHES",
    "FavoriteListView",
    "FavoriteToggleView",
    "InquiryCreateView",
    "PropertyDetailView",
    "PropertyListCreateView",
    "PropertyModerationView",
    "ProviderInquiryListView",
    "ProviderInquiryUpdateView",
    "ProviderPropertyListCreateView",
    "PropertyOfferCreateView",
    "ProviderOfferListView",
    "ProviderOfferUpdateView",
    "SeekerOfferListView",
    "SeekerOfferWithdrawView",
    "expire_property_offers",
    "SeekerInquiryListView",
    "filter_visible_properties",
]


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
