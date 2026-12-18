"""Inquiry creation and seeker/provider inbox views."""

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.response import Response

from ..models import Inquiry, Notification, Property
from ..notifications import queue_notification_email, queue_push_notification
from ..permissions import IsApprovedProvider
from ..serializers import InquirySerializer, InquiryStatusSerializer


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
