from datetime import date

import django_filters
from django.core.validators import MinValueValidator

from .models import Property

# SQLite converts aware datetimes to the configured timezone before binding
# them. A year-0001 date underflows that conversion (OverflowError), so
# user-supplied filter dates are bounded to a range the database can represent.
MIN_LISTED_DATE = date(1900, 1, 1)


class ListedAtDateFilter(django_filters.DateFilter):
    """Date filter that rejects dates before MIN_LISTED_DATE with a 400."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("validators", [MinValueValidator(MIN_LISTED_DATE)])
        super().__init__(*args, **kwargs)


class PropertyFilter(django_filters.FilterSet):
    # Bounded so a huge term cannot reach SQLite's LIKE-pattern limit (EI-04).
    search = django_filters.CharFilter(field_name="title", lookup_expr="icontains", max_length=100)
    city = django_filters.CharFilter(field_name="city", lookup_expr="icontains", max_length=100)
    status = django_filters.CharFilter(field_name="status", lookup_expr="iexact")
    listing_type = django_filters.CharFilter(field_name="listing_type", lookup_expr="iexact")
    property_type = django_filters.CharFilter(field_name="property_type", lookup_expr="iexact")
    county = django_filters.CharFilter(field_name="county", lookup_expr="icontains", max_length=100)
    neighborhood = django_filters.CharFilter(
        field_name="neighborhood", lookup_expr="icontains", max_length=100
    )
    min_bedrooms = django_filters.NumberFilter(field_name="bedrooms", lookup_expr="gte")
    max_bedrooms = django_filters.NumberFilter(field_name="bedrooms", lookup_expr="lte")
    min_bathrooms = django_filters.NumberFilter(field_name="bathrooms", lookup_expr="gte")
    min_price = django_filters.NumberFilter(field_name="price", lookup_expr="gte")
    max_price = django_filters.NumberFilter(field_name="price", lookup_expr="lte")
    listed_after = ListedAtDateFilter(field_name="listed_at", lookup_expr="gte")
    listed_before = ListedAtDateFilter(field_name="listed_at", lookup_expr="lte")

    class Meta:
        model = Property
        fields = [
            "search",
            "city",
            "status",
            "listing_type",
            "property_type",
            "county",
            "neighborhood",
            "min_bedrooms",
            "max_bedrooms",
            "min_bathrooms",
            "min_price",
            "max_price",
            "listed_after",
            "listed_before",
        ]
