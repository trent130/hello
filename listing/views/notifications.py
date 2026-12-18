"""Notification list, detail and mark-all-read views."""

from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response

from ..models import Notification
from ..serializers import NotificationMiniSerializer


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
