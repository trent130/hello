"""Push device registration view."""

from django.db import IntegrityError
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response
from fcm_django.models import FCMDevice

from ..serializers import FCMDeviceSerializer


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
