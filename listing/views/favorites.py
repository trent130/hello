"""Favorite toggle and list views."""

from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.response import Response

from ..models import Favorite, Property
from ..serializers import FavoriteSerializer
from .properties import filter_visible_properties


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
