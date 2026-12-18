from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient
from user.models import CustomUser
from ..models import Favorite, Property

# from rest_framework.test import APITestCase


class FavoriteVisibilityApiTest(TestCase):
    """vuln-0001: favorites must not expose listings the caller cannot read."""

    def setUp(self):
        self.client = APIClient()
        self.seeker = CustomUser.objects.create_user(
            username="fav-seeker", email="fav-seeker@example.com", password="password"
        )
        self.provider = CustomUser.objects.create_user(
            username="fav-provider",
            email="fav-provider@example.com",
            password="password",
            user_type="landlord",
            provider_status="approved",
        )
        self.staff = CustomUser.objects.create_user(
            username="fav-staff",
            email="fav-staff@example.com",
            password="password",
            is_staff=True,
        )
        self.property = Property.objects.create(
            title="Favorite home",
            description="Favorited while published",
            city="Nairobi",
            address="Westlands",
            price=500000,
            created_by=self.provider,
            moderation_status="published",
        )
        Favorite.objects.create(user=self.seeker, property=self.property)

    def favorite_slugs(self, user):
        self.client.force_authenticate(user)
        response = self.client.get("/api/v1/favorites/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return [row["property_slug"] for row in response.data["results"]]

    def assert_withdrawn_from_seeker(self):
        self.client.force_authenticate(self.seeker)
        detail = self.client.get(f"/api/v1/listings/{self.property.slug}/")
        favorites = self.client.get("/api/v1/favorites/")
        self.assertEqual(detail.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(favorites.status_code, status.HTTP_200_OK)
        self.assertEqual(favorites.data["results"], [])

    def test_favorites_hide_a_listing_withdrawn_by_moderation(self):
        self.assertIn(self.property.slug, self.favorite_slugs(self.seeker))

        self.client.force_authenticate(self.provider)
        response = self.client.patch(
            f"/api/v1/listings/{self.property.slug}/",
            {"description": "Unmoderated edit"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.property.refresh_from_db()
        self.assertEqual(self.property.moderation_status, "pending_review")
        self.assert_withdrawn_from_seeker()

        self.client.force_authenticate(self.staff)
        response = self.client.patch(
            f"/api/v1/listings/{self.property.slug}/moderate/",
            {"moderation_status": "rejected"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assert_withdrawn_from_seeker()

    def test_favorites_follow_the_detail_visibility_rule(self):
        self.property.moderation_status = "pending_review"
        self.property.save(update_fields=["moderation_status"])
        Favorite.objects.create(user=self.provider, property=self.property)
        Favorite.objects.create(user=self.staff, property=self.property)

        self.assertNotIn(self.property.slug, self.favorite_slugs(self.seeker))
        self.assertIn(self.property.slug, self.favorite_slugs(self.provider))
        self.assertIn(self.property.slug, self.favorite_slugs(self.staff))


class ListingDateFilterApiTest(TestCase):
    """vuln-0006: out-of-range dates must be a 400, never an overflow 500."""

    def setUp(self):
        self.client = APIClient()
        self.provider = CustomUser.objects.create_user(
            username="date-provider",
            email="date-provider@example.com",
            password="password",
            user_type="landlord",
            provider_status="approved",
        )
        self.property = Property.objects.create(
            title="Dated home",
            description="A dated home",
            city="Nairobi",
            address="Westlands",
            price=500000,
            created_by=self.provider,
            moderation_status="published",
        )

    def test_public_endpoints_reject_out_of_range_dates(self):
        for url in ("/api/v1/listings/", "/propertylist/"):
            for field in ("listed_after", "listed_before"):
                with self.subTest(url=url, field=field):
                    response = self.client.get(url, {field: "0001-01-01"})
                    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                    self.assertIn(field, response.data)

    def test_provider_endpoint_rejects_out_of_range_dates(self):
        self.client.force_authenticate(self.provider)

        for field in ("listed_after", "listed_before"):
            with self.subTest(field=field):
                response = self.client.get("/api/v1/provider/listings/", {field: "0001-01-01"})
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn(field, response.data)

    def test_valid_dates_still_filter(self):
        response = self.client.get("/api/v1/listings/", {"listed_after": "1900-01-01"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)

        response = self.client.get("/api/v1/listings/", {"listed_after": "2000-01-01"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)

        response = self.client.get("/api/v1/listings/", {"listed_before": "2000-01-01"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 0)
