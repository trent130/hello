from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient
from user.models import CustomUser
from fcm_django.models import FCMDevice
from ..models import Notification, Property, PropertyOffer

# from rest_framework.test import APITestCase
from unittest.mock import patch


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
