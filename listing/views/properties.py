"""Property listing, detail and moderation views."""

from django.db import models
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import generics, serializers, status
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.response import Response

from ..filters import PropertyFilter
from ..models import Property
from ..permissions import CanManageListings, IsApprovedProvider, IsStaff
from ..serializers import PropertyModerationSerializer, PropertySerializer


PROPERTY_PREFETCHES = (
    "images",
    "features",
)


def filter_visible_properties(queryset, user):
    """Apply the listing visibility rule shared by detail and favorite views.

    Staff see every listing; providers with listing-management rights see
    published listings plus their own; everyone else sees published listings.
    """
    if user.is_authenticated and user.is_staff:
        return queryset
    if user.is_authenticated and user.can_manage_listings:
        return queryset.filter(models.Q(moderation_status="published") | models.Q(created_by=user))
    return queryset.filter(moderation_status="published")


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
        return filter_visible_properties(super().get_queryset(), self.request.user)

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
        serializer = PropertyModerationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        moderation_status = serializer.validated_data["moderation_status"]
        property_instance.moderation_status = moderation_status
        property_instance.moderated_by = request.user
        property_instance.moderated_at = timezone.now()
        property_instance.save(
            update_fields=["moderation_status", "moderated_by", "moderated_at", "updated_at"]
        )
        return Response(PropertySerializer(property_instance, context={"request": request}).data)
