from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient
from user.models import CustomUser
from fcm_django.models import FCMDevice
from .models import (
    Favorite,
    Inquiry,
    Notification,
    Property,
    PropertyFeature,
    Image,
    PropertyOffer,
)

# from rest_framework.test import APITestCase
from .serializers import ImageSerializer, PropertySerializer
from django.test.client import RequestFactory
from django.core.files.uploadedfile import SimpleUploadedFile
from unittest.mock import patch
import struct
import zlib


# Create your tests here.
class CustomUserTest(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username="username", email="email@gmail.com", password="password"
        )

    def test_user_creation(self):
        self.assertEqual(self.user.email, "email@gmail.com")
        self.assertNotEqual(self.user.password, "password")  # Password should be hashed
        self.assertEqual(self.user.username, "username")


class PropertyTest(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username="username", email="example@gmail.com", password="password"
        )
        self.property = Property.objects.create(
            title="test name",
            description="test description",
            city="location",
            status="available",
            address="test address",
            price=100000,
            stock=1,
        )
        self.image = Image.objects.create(
            image="path/to/image.png",
            image_alt="test image alt",
            property=self.property,
        )

    def test_property_creation(self):
        self.assertEqual(self.property.title, "test name")
        self.assertEqual(self.property.status, "available")

    def test_str(self):
        self.assertEqual(str(self.property), "test name")


class PropertyFeatureTest(TestCase):
    def setUp(self):
        self.property = Property.objects.create(
            title="test name",
            description="test description",
            city="location",
            address="test address",
            price=100000,
        )
        self.feature = PropertyFeature.objects.create(
            property=self.property, feature_value=1, feature_name="feature 1"
        )

    def test_feature_creation(self):
        self.assertEqual(self.feature.feature_name, "feature 1")
        self.assertEqual(self.feature.feature_value, 1)

    def test_str(self):
        self.assertEqual(str(self.feature), "feature 1")


# class property_feature_test(TestCase):
#     def setUp(self):
#         self.user = CustomUser.objects.create(
#             email = 'example@gmail.com',
#             password = 'password',
#             username='username',
#         )

#         self.image = Image.objects.create(
#             image = 'image.png',
#             image_alt = 'test image alt'
#         )

#         self.property = Property.objects.create(
#             title ='test name',
#             description = 'test description',
#             city = 'location',
#             status = 'available',
#             image = self.image,
#             landlord = self.user,
#         )

#         self.features = PropertyFeature.objects.create(
#             property = self.property,
#             property_name = 'test name',
#             property_value = '3'
#         )

#     def feature_addition_test(self):
#         self.assertEqual(self.features.property.title, 'test name')
#         self.assertEqual(self.features.proprty_name, 'test name')
#         self.assertEqual(self.property.property_value, '3')

#     def feature_str_test(self):
#         self.assertEqual(self.features.property_name, 'test name')


class PropertySerializerTest(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username="owner", email="owner@gmail.com", password="password"
        )
        self.property = Property.objects.create(
            title="House 1",
            description="A great house",
            city="Nairobi",
            address="123 Main St",
            price=500000,
            created_by=self.user,
        )
        self.image = Image.objects.create(
            image="image.png", image_alt="image alt", property=self.property
        )

        PropertyFeature.objects.create(property=self.property, feature_name="pool", feature_value=5)

    def test_serializer_fields(self):
        serializer = PropertySerializer(instance=self.property)
        data = serializer.data
        expected_fields = {
            "slug",
            "title",
            "owners",
            "description",
            "price",
            "currency",
            "listing_type",
            "property_type",
            "status",
            "moderation_status",
            "bedrooms",
            "bathrooms",
            "area_sqm",
            "city",
            "county",
            "neighborhood",
            "address",
            "listed_at",
            "updated_at",
            "images",
            "features",
            "created_by_name",
            "is_featured",
        }
        self.assertEqual(set(data.keys()), expected_fields)

    def test_create_property(self):
        data = {
            "title": "new place",
            "description": "new description",
            "price": 300000,
            "city": "Nairobi",
            "address": "456 Elm St",
            "features": [{"feature_name": "pool", "feature_value": 1}],
            "images": [],
        }
        serializer = PropertySerializer(data=data)
        self.assertTrue(serializer.is_valid())
        property_instance = serializer.save()
        self.assertEqual(property_instance.title, "new place")
        self.assertEqual(property_instance.features.count(), 1)
        self.assertEqual(property_instance.images.count(), 0)

    def test_invalid_create_data(self):
        invalid_data = {
            "title": "",
            "description": "description",
            "price": 200000,
            "city": "Nairobi",
            "address": "789 Oak St",
            "features": [],
            "images": [],
        }
        serializer = PropertySerializer(data=invalid_data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("title", serializer.errors)

    def test_image_upload_rejects_oversized_files(self):
        upload = SimpleUploadedFile(
            "oversized.png",
            b"0" * (10 * 1024 * 1024 + 1),
            content_type="image/png",
        )
        serializer = ImageSerializer(data={"image": upload, "image_alt": "Oversized image"})

        self.assertFalse(serializer.is_valid())
        self.assertIn("image", serializer.errors)

    def test_property_serializer_rejects_non_positive_prices(self):
        serializer = PropertySerializer(
            data={
                "title": "Invalid place",
                "description": "An invalid place",
                "price": 0,
                "city": "Nairobi",
                "address": "Unknown",
            }
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("price", serializer.errors)


class PropertyUpdateTest(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.user = CustomUser.objects.create_user(
            username="updater", email="updater@gmail.com", password="password"
        )
        self.property = Property.objects.create(
            title="old title",
            description="old description",
            city="nakuru",
            address="123, westside",
            price=4000000,
            created_by=self.user,
        )
        PropertyFeature.objects.create(
            property=self.property, feature_name="old feature", feature_value=1
        )
        Image.objects.create(property=self.property, image_alt="old image", image="old image url")

    def test_update_property(self):
        updated_data = {
            "slug": self.property.slug,
            "title": "new title",
            "description": "new description",
            "price": 5000000,
            "city": "nairobi",
            "address": "124, westside",
            "features": [{"feature_name": "updated pool", "feature_value": 2}],
            "images": [],
        }

        serializer = PropertySerializer(self.property, data=updated_data)

        self.assertTrue(serializer.is_valid())
        updated_instance = serializer.save()

        self.assertEqual(updated_instance.title, "new title")
        self.assertEqual(updated_instance.description, "new description")
        self.assertEqual(updated_instance.price, 5000000)

        self.assertEqual(updated_instance.features.count(), 1)
        self.assertEqual(updated_instance.images.count(), 0)

        feature = updated_instance.features.first()
        self.assertEqual(feature.feature_name, "updated pool")

    def test_invalid_update_data(self):
        invalid_data = {
            "title": "",
            "description": "invalid description",
            "price": "invalid price",
            "features": [{"feature_name": "pool", "feature_value": 1}],
            "images": [{"image_alt": "image update", "image": "image_url_update_invalid"}],
        }

        serializer = PropertySerializer(data=invalid_data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("price", serializer.errors)
        self.assertIn("title", serializer.errors)


class PropertyPermissionsApiTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.customer = CustomUser.objects.create_user(
            username="customer", email="customer@example.com", password="password"
        )
        self.provider = CustomUser.objects.create_user(
            username="provider",
            email="provider@example.com",
            password="password",
            user_type="landlord",
            provider_status="approved",
        )
        self.other_provider = CustomUser.objects.create_user(
            username="other-provider",
            email="other@example.com",
            password="password",
            user_type="agent",
            provider_status="approved",
        )
        self.property = Property.objects.create(
            title="Published home",
            description="A published home",
            city="Nairobi",
            address="Westlands",
            price=500000,
            created_by=self.provider,
            moderation_status="published",
        )

    def test_anonymous_user_can_browse_published_listings(self):
        response = self.client.get("/api/v1/listings/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["slug"], self.property.slug)

    def test_unapproved_user_cannot_access_provider_workspace(self):
        self.client.force_authenticate(self.customer)
        response = self.client.get("/api/v1/provider/listings/")

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_customer_cannot_create_listing(self):
        self.client.force_authenticate(self.customer)
        response = self.client.post(
            "/api/v1/listings/",
            {
                "title": "Unauthorized listing",
                "description": "Should not be accepted",
                "city": "Nairobi",
                "address": "Kilimani",
                "price": 200000,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_approved_provider_creates_pending_listing(self):
        self.client.force_authenticate(self.provider)
        response = self.client.post(
            "/api/v1/listings/",
            {
                "title": "New listing",
                "description": "A new provider listing",
                "city": "Nairobi",
                "address": "Kilimani",
                "price": 200000,
                "listing_type": "rent",
                "property_type": "apartment",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        created = Property.objects.get(slug=response.data["slug"])
        self.assertEqual(created.created_by, self.provider)
        self.assertEqual(created.moderation_status, "pending_review")

    def test_provider_cannot_modify_another_providers_listing(self):
        self.client.force_authenticate(self.other_provider)
        response = self.client.patch(
            f"/api/v1/listings/{self.property.slug}/",
            {"title": "Tampered listing"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.property.refresh_from_db()
        self.assertEqual(self.property.title, "Published home")

    def test_authenticated_seeker_can_save_and_remove_listing(self):
        self.client.force_authenticate(self.customer)
        response = self.client.post(f"/api/v1/listings/{self.property.slug}/favorite/")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.client.get("/api/v1/favorites/").data["count"], 1)

        response = self.client.delete(f"/api/v1/listings/{self.property.slug}/favorite/")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_authenticated_seeker_can_submit_inquiry(self):
        self.client.force_authenticate(self.customer)
        response = self.client.post(
            f"/api/v1/listings/{self.property.slug}/inquiries/",
            {"inquiry_type": "inquiry", "message": "Could I learn more about this home?"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.property.inquiries.count(), 1)
        self.assertEqual(Notification.objects.filter(user=self.provider).count(), 1)

    def test_provider_can_update_inquiry_and_notify_seeker(self):
        self.client.force_authenticate(self.customer)
        inquiry_response = self.client.post(
            f"/api/v1/listings/{self.property.slug}/inquiries/",
            {"inquiry_type": "inquiry", "message": "Please share viewing times."},
            format="json",
        )
        inquiry_id = inquiry_response.data["id"]

        self.client.force_authenticate(self.provider)
        response = self.client.patch(
            f"/api/v1/provider/inquiries/{inquiry_id}/",
            {"status": "contacted", "provider_response": "I can help this afternoon."},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "contacted")
        self.assertEqual(Notification.objects.filter(user=self.customer).count(), 1)

    def test_seeker_can_submit_offer_and_provider_can_accept_it(self):
        self.client.force_authenticate(self.customer)
        response = self.client.post(
            f"/api/v1/listings/{self.property.slug}/offers/",
            {
                "offer_type": "offer",
                "amount": "450000.00",
                "message": "I would like to proceed with this property.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        offer = PropertyOffer.objects.get(pk=response.data["id"])
        self.assertEqual(offer.provider, self.provider)
        self.assertEqual(Notification.objects.filter(user=self.provider).count(), 1)

        self.client.force_authenticate(self.provider)
        response = self.client.patch(
            f"/api/v1/provider/offers/{offer.pk}/",
            {"status": "accepted", "provider_response": "Offer accepted."},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        offer.refresh_from_db()
        self.assertEqual(offer.status, "accepted")
        self.assertEqual(Notification.objects.filter(user=self.customer).count(), 1)

    def test_provider_cannot_accept_two_offers_for_one_listing(self):
        first = PropertyOffer.objects.create(
            property=self.property,
            seeker=self.customer,
            provider=self.provider,
            amount=400000,
            status="accepted",
        )
        second = PropertyOffer.objects.create(
            property=self.property,
            seeker=self.other_provider,
            provider=self.provider,
            amount=410000,
        )

        self.client.force_authenticate(self.provider)
        response = self.client.patch(
            f"/api/v1/provider/offers/{second.pk}/",
            {"status": "accepted"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        second.refresh_from_db()
        self.assertEqual(second.status, "submitted")
        self.assertEqual(first.status, "accepted")

    def test_seeker_can_withdraw_submitted_offer(self):
        offer = PropertyOffer.objects.create(
            property=self.property,
            seeker=self.customer,
            provider=self.provider,
            amount=420000,
        )

        self.client.force_authenticate(self.customer)
        response = self.client.patch(
            f"/api/v1/account/offers/{offer.pk}/withdraw/",
            {},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        offer.refresh_from_db()
        self.assertEqual(offer.status, "withdrawn")
        self.assertEqual(Notification.objects.filter(user=self.provider).count(), 1)


def png_header(width, height):
    """A minimal PNG signature + IHDR chunk declaring the given dimensions."""
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    chunk = struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr
    chunk += struct.pack(">I", zlib.crc32(b"IHDR" + ihdr) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk


class ImageValidationTest(TestCase):
    def test_image_upload_rejects_decompression_bombs(self):
        upload = SimpleUploadedFile(
            "bomb.png",
            png_header(20000, 20000),
            content_type="image/png",
        )
        serializer = ImageSerializer(data={"image": upload, "image_alt": "Bomb image"})

        self.assertFalse(serializer.is_valid())
        self.assertIn("image", serializer.errors)


class PropertyUpdateConsistencyTest(TestCase):
    def test_update_only_persists_fields_that_changed(self):
        property_instance = Property.objects.create(
            title="Original title",
            description="Original description",
            city="Nairobi",
            address="Westlands",
            price=500000,
        )
        stale_instance = Property.objects.get(pk=property_instance.pk)
        Property.objects.filter(pk=property_instance.pk).update(title="Changed elsewhere")

        serializer = PropertySerializer(
            stale_instance,
            data={"description": "New description"},
            partial=True,
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        serializer.save()

        property_instance.refresh_from_db()
        self.assertEqual(property_instance.title, "Changed elsewhere")
        self.assertEqual(property_instance.description, "New description")

    def test_notification_has_a_user_read_index(self):
        indexed_fields = {tuple(index.fields) for index in Notification._meta.indexes}

        self.assertIn(("user", "is_read", "received_at"), indexed_fields)


class MarketplaceApiTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.customer = CustomUser.objects.create_user(
            username="customer",
            email="customer@example.com",
            password="password",
        )
        self.provider = CustomUser.objects.create_user(
            username="provider",
            email="provider@example.com",
            password="password",
            user_type="landlord",
            provider_status="approved",
        )
        self.property = Property.objects.create(
            title="Published home",
            description="A published home",
            city="Nairobi",
            address="Westlands",
            price=500000,
            created_by=self.provider,
            moderation_status="published",
        )

    def test_anonymous_listing_payload_exposes_only_public_owner_info(self):
        response = self.client.get("/api/v1/listings/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        owner_payload = response.data["results"][0]["owners"][0]
        self.assertEqual(owner_payload["user"], "provider")
        self.assertEqual(owner_payload["first_name"], "")
        self.assertNotIn("phone_number", owner_payload)

    def test_favorite_toggle_is_idempotent(self):
        self.client.force_authenticate(self.customer)

        first = self.client.post(f"/api/v1/listings/{self.property.slug}/favorite/")
        second = self.client.post(f"/api/v1/listings/{self.property.slug}/favorite/")

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        self.assertEqual(
            Favorite.objects.filter(user=self.customer, property=self.property).count(),
            1,
        )

    def test_provider_can_update_an_offer_response_without_a_status(self):
        offer = PropertyOffer.objects.create(
            property=self.property,
            seeker=self.customer,
            provider=self.provider,
            amount=400000,
        )
        self.client.force_authenticate(self.provider)

        response = self.client.patch(
            f"/api/v1/provider/offers/{offer.pk}/",
            {"provider_response": "Thanks, reviewing it."},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        offer.refresh_from_db()
        self.assertEqual(offer.provider_response, "Thanks, reviewing it.")
        self.assertEqual(offer.status, "submitted")

    def test_notification_detail_is_not_found_for_another_user(self):
        notification = Notification.objects.create(user=self.provider, message="Hello")
        self.client.force_authenticate(self.customer)

        self.assertEqual(
            self.client.get(f"/notification/{notification.pk}/").status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.delete(f"/notification/{notification.pk}/").status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertTrue(Notification.objects.filter(pk=notification.pk).exists())

    def test_mark_all_as_read_returns_an_object(self):
        Notification.objects.create(user=self.customer, message="Unread")
        self.client.force_authenticate(self.customer)

        response = self.client.post("/api/v1/notifications/read/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsInstance(response.data, dict)
        self.assertIn("detail", response.data)
        self.assertFalse(Notification.objects.filter(user=self.customer, is_read=False).exists())

    def test_device_registration_is_scoped_to_the_user(self):
        payload = {"registration_id": "device-token-1", "type": "android"}
        self.client.force_authenticate(self.customer)

        first = self.client.post("/create/device/", payload, format="json")
        second = self.client.post("/create/device/", payload, format="json")

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        self.assertEqual(FCMDevice.objects.filter(registration_id="device-token-1").count(), 1)

        self.client.force_authenticate(self.provider)
        third = self.client.post("/create/device/", payload, format="json")

        self.assertEqual(third.status_code, status.HTTP_400_BAD_REQUEST)


class PushNotificationTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.customer = CustomUser.objects.create_user(
            username="push-customer",
            email="push-customer@example.com",
            password="password",
        )
        self.provider = CustomUser.objects.create_user(
            username="push-provider",
            email="push-provider@example.com",
            password="password",
            user_type="landlord",
            provider_status="approved",
        )
        self.property = Property.objects.create(
            title="Push home",
            description="A home",
            city="Nairobi",
            address="Westlands",
            price=500000,
            created_by=self.provider,
            moderation_status="published",
        )
        FCMDevice.objects.create(user=self.provider, registration_id="push-token-1", type="android")
        FCMDevice.objects.create(user=self.provider, registration_id="push-token-2", type="ios")

    def submit_inquiry(self):
        self.client.force_authenticate(self.customer)
        return self.client.post(
            f"/api/v1/listings/{self.property.slug}/inquiries/",
            {"inquiry_type": "inquiry", "message": "Is this available?"},
            format="json",
        )

    @override_settings(FCM_PUSH_ENABLED=True)
    @patch.object(FCMDevice, "send_message")
    def test_inquiry_sends_one_push_per_device(self, send_message):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.submit_inquiry()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(send_message.call_count, 2)

    @override_settings(FCM_PUSH_ENABLED=True)
    @patch.object(FCMDevice, "send_message")
    def test_offer_update_pushes_to_the_seeker(self, send_message):
        FCMDevice.objects.create(user=self.customer, registration_id="seeker-token", type="android")
        offer = PropertyOffer.objects.create(
            property=self.property,
            seeker=self.customer,
            provider=self.provider,
            amount=400000,
        )
        self.client.force_authenticate(self.provider)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.patch(
                f"/api/v1/provider/offers/{offer.pk}/",
                {"status": "accepted"},
                format="json",
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(send_message.call_count, 1)

    @override_settings(FCM_PUSH_ENABLED=True)
    @patch.object(FCMDevice, "send_message", side_effect=Exception("firebase down"))
    def test_push_failure_does_not_break_the_request(self, send_message):
        with self.assertLogs("listing.notifications", level="ERROR"):
            with self.captureOnCommitCallbacks(execute=True):
                response = self.submit_inquiry()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(send_message.call_count, 2)
        self.assertEqual(Notification.objects.filter(user=self.provider).count(), 1)

    @patch.object(FCMDevice, "send_message")
    def test_no_push_is_sent_when_push_is_disabled(self, send_message):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.submit_inquiry()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        send_message.assert_not_called()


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
            username="lock-staff", email="lock-staff@example.com", password="password123", is_staff=True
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


class NotificationEmailSafetyApiTest(TestCase):
    """vuln-0008: CRLF titles and email failures must not cause post-commit 500s."""

    def setUp(self):
        self.client = APIClient()
        self.seeker = CustomUser.objects.create_user(
            username="mail-seeker", email="mail-seeker@example.com", password="password"
        )
        self.provider = CustomUser.objects.create_user(
            username="mail-provider",
            email="mail-provider@example.com",
            password="password",
            user_type="landlord",
            provider_status="approved",
        )
        self.property = Property.objects.create(
            title="Email-safe listing",
            description="A listing",
            city="Nairobi",
            address="Kilimani",
            price=200000,
            created_by=self.provider,
            moderation_status="published",
        )

    def listing_payload(self, **overrides):
        payload = {
            "title": "Email-safe listing",
            "description": "A listing",
            "city": "Nairobi",
            "address": "Kilimani",
            "price": 200000,
        }
        payload.update(overrides)
        return payload

    def test_title_with_line_breaks_is_rejected(self):
        self.client.force_authenticate(self.provider)

        for title in ("Bad\rTitle", "Bad\nTitle", "Bad\r\nTitle"):
            with self.subTest(title=title):
                response = self.client.post(
                    "/api/v1/listings/", self.listing_payload(title=title), format="json"
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("title", response.data)
        self.assertFalse(Property.objects.filter(title__startswith="Bad").exists())

        response = self.client.patch(
            f"/api/v1/listings/{self.property.slug}/",
            {"title": "Bad\r\nTitle"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("title", response.data)
        self.property.refresh_from_db()
        self.assertEqual(self.property.title, "Email-safe listing")

    def test_inquiry_creation_survives_an_email_failure(self):
        self.client.force_authenticate(self.seeker)

        with patch(
            "listing.notifications.send_mail", side_effect=ValueError("bad header")
        ):
            with self.assertLogs("listing.notifications", level="ERROR"):
                with self.captureOnCommitCallbacks(execute=True):
                    response = self.client.post(
                        f"/api/v1/listings/{self.property.slug}/inquiries/",
                        {"inquiry_type": "inquiry", "message": "Is this available?"},
                        format="json",
                    )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(
            Inquiry.objects.filter(property=self.property, seeker=self.seeker).exists()
        )

    def test_provider_inquiry_update_survives_an_email_failure(self):
        inquiry = Inquiry.objects.create(
            property=self.property, seeker=self.seeker, message="Question"
        )
        self.client.force_authenticate(self.provider)

        with patch(
            "listing.notifications.send_mail", side_effect=ValueError("bad header")
        ):
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.patch(
                    f"/api/v1/provider/inquiries/{inquiry.pk}/",
                    {"status": "contacted", "provider_response": "We replied"},
                    format="json",
                )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        inquiry.refresh_from_db()
        self.assertEqual(inquiry.status, "contacted")

    def test_provider_offer_update_survives_an_email_failure(self):
        offer = PropertyOffer.objects.create(
            property=self.property,
            seeker=self.seeker,
            provider=self.provider,
            amount=100000,
        )
        self.client.force_authenticate(self.provider)

        with patch(
            "listing.notifications.send_mail", side_effect=ValueError("bad header")
        ):
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.patch(
                    f"/api/v1/provider/offers/{offer.pk}/",
                    {"status": "accepted", "provider_response": "Accepted"},
                    format="json",
                )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        offer.refresh_from_db()
        self.assertEqual(offer.status, "accepted")

    def test_legacy_crlf_title_is_sanitized_before_sending(self):
        self.property.title = "Legacy\r\nBcc: attacker@example.test"
        self.property.save(update_fields=["title"])
        self.client.force_authenticate(self.seeker)

        def send(subject, *args, **kwargs):
            if "\r" in subject or "\n" in subject:
                raise ValueError("Header values may not contain linefeed or carriage return")
            return 1

        with patch("listing.notifications.send_mail", side_effect=send) as send_mail:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(
                    f"/api/v1/listings/{self.property.slug}/inquiries/",
                    {"inquiry_type": "inquiry", "message": "Legacy title inquiry"},
                    format="json",
                )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Inquiry.objects.filter(message="Legacy title inquiry").exists())
        send_mail.assert_called_once()
        subject = send_mail.call_args.kwargs["subject"]
        self.assertIn("Legacy", subject)
        self.assertNotIn("\r", subject)
        self.assertNotIn("\n", subject)
