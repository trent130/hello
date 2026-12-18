from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient
from user.models import CustomUser
from fcm_django.models import FCMDevice
from ..models import Favorite, Notification, Property, PropertyOffer

# from rest_framework.test import APITestCase
from unittest.mock import patch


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
