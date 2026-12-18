from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient
from user.models import CustomUser
from ..models import Property

# from rest_framework.test import APITestCase
from ..serializers import PropertySerializer
from django.test.client import RequestFactory


class ListingInputHardeningApiTest(TestCase):
    """Regression coverage for the edge-review findings EI-02, EI-04, EI-06,
    EI-07, EI-08, EI-10 and EI-11."""

    def setUp(self):
        self.client = APIClient()
        self.staff = CustomUser.objects.create_user(
            username="edge-staff",
            email="edge-staff@example.com",
            password="password",
            is_staff=True,
        )
        self.provider = CustomUser.objects.create_user(
            username="edge-provider",
            email="edge-provider@example.com",
            password="password",
            user_type="landlord",
            provider_status="approved",
        )
        self.other_provider = CustomUser.objects.create_user(
            username="edge-other-provider",
            email="edge-other-provider@example.com",
            password="password",
            user_type="agent",
            provider_status="approved",
        )
        self.pending = Property.objects.create(
            title="Pending home",
            description="Awaiting review",
            city="Nairobi",
            address="Westlands",
            price=450000,
            created_by=self.provider,
            moderation_status="pending_review",
        )

    def listing_payload(self, **overrides):
        payload = {
            "title": "Edge listing",
            "description": "An edge-case listing",
            "city": "Nairobi",
            "address": "Kilimani",
            "price": 200000,
        }
        payload.update(overrides)
        return payload

    # EI-02
    def test_moderation_rejects_non_object_or_non_string_status(self):
        self.client.force_authenticate(self.staff)
        url = f"/api/v1/listings/{self.pending.slug}/moderate/"

        for body in ("null", "[]", '{"moderation_status": ["published"]}'):
            with self.subTest(body=body):
                response = self.client.patch(url, body, content_type="application/json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        self.pending.refresh_from_db()
        self.assertEqual(self.pending.moderation_status, "pending_review")

    def test_moderation_accepts_a_valid_status(self):
        self.client.force_authenticate(self.staff)

        response = self.client.patch(
            f"/api/v1/listings/{self.pending.slug}/moderate/",
            {"moderation_status": "published"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.moderation_status, "published")
        self.assertEqual(self.pending.moderated_by, self.staff)

    # EI-04
    def test_search_term_length_is_bounded(self):
        response = self.client.get("/api/v1/listings/", {"search": "a" * 60000})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("search", response.data)

        response = self.client.get("/api/v1/listings/", {"search": "Nairobi"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Other icontains filters are bounded the same way.
        for field in ("city", "county", "neighborhood"):
            response = self.client.get("/api/v1/listings/", {field: "a" * 60000})
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn(field, response.data)

    # EI-06 / EI-07
    def test_listing_rejects_out_of_range_bedrooms_and_bathrooms(self):
        self.client.force_authenticate(self.provider)

        for field, value in (
            ("bedrooms", 99999),
            ("bathrooms", "-1.5"),
            ("bathrooms", "100.5"),
        ):
            with self.subTest(field=field, value=value):
                response = self.client.post(
                    "/api/v1/listings/",
                    self.listing_payload(**{field: value}),
                    format="json",
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn(field, response.data)

    def test_listing_accepts_in_range_bedrooms_and_bathrooms(self):
        self.client.force_authenticate(self.provider)

        response = self.client.post(
            "/api/v1/listings/",
            self.listing_payload(bedrooms=3, bathrooms="2.5"),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        created = Property.objects.get(slug=response.data["slug"])
        self.assertEqual(created.bedrooms, 3)
        self.assertEqual(str(created.bathrooms), "2.5")

    # EI-08
    def test_staff_can_read_an_unpublished_listing_detail(self):
        url = f"/api/v1/listings/{self.pending.slug}/"

        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)

        self.client.force_authenticate(self.other_provider)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)

        self.client.force_authenticate(self.provider)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK)

        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK)

    # EI-10
    def test_device_registration_bounds_the_registration_id(self):
        self.client.force_authenticate(self.provider)

        response = self.client.post(
            "/create/device/",
            {"registration_id": "x" * 1025, "type": "android"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("registration_id", response.data)

        response = self.client.post(
            "/create/device/",
            {"registration_id": "y" * 1024, "type": "android"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    # EI-11
    def test_provider_cannot_mark_a_listing_sold(self):
        self.client.force_authenticate(self.provider)
        url = f"/api/v1/listings/{self.pending.slug}/"

        response = self.client.patch(url, {"status": "sold"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("status", response.data)

        response = self.client.post(
            "/api/v1/listings/", self.listing_payload(status="sold"), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        response = self.client.patch(url, {"status": "pending"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.client.force_authenticate(self.staff)
        response = self.client.patch(url, {"status": "sold"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, "sold")


class SoldListingStatusLockTest(TestCase):
    """Once staff mark a listing sold, providers cannot reopen it."""

    def setUp(self):
        self.provider = CustomUser.objects.create_user(
            username="lock-provider", email="lock-provider@example.com", password="password123"
        )
        self.staff = CustomUser.objects.create_user(
            username="lock-staff",
            email="lock-staff@example.com",
            password="password123",
            is_staff=True,
        )
        self.property = Property.objects.create(
            title="Locked home",
            description="A sold home",
            city="Nairobi",
            status="sold",
            address="1 Main St",
            price=100000,
            created_by=self.provider,
        )

    def validate(self, user, value):
        request = RequestFactory().patch("/")
        request.user = user
        serializer = PropertySerializer(
            self.property, data={"status": value}, partial=True, context={"request": request}
        )
        serializer.is_valid()
        return serializer

    def test_provider_cannot_reopen_a_sold_listing(self):
        serializer = self.validate(self.provider, "available")

        self.assertIn("status", serializer.errors)

    def test_staff_can_reopen_a_sold_listing(self):
        serializer = self.validate(self.staff, "available")

        self.assertNotIn("status", serializer.errors)
