from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient
from user.models import CustomUser
from ..models import Inquiry, Property, PropertyOffer

# from rest_framework.test import APITestCase
from unittest.mock import patch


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

        with patch("listing.notifications.send_mail", side_effect=ValueError("bad header")):
            with self.assertLogs("listing.notifications", level="ERROR"):
                with self.captureOnCommitCallbacks(execute=True):
                    response = self.client.post(
                        f"/api/v1/listings/{self.property.slug}/inquiries/",
                        {"inquiry_type": "inquiry", "message": "Is this available?"},
                        format="json",
                    )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Inquiry.objects.filter(property=self.property, seeker=self.seeker).exists())

    def test_provider_inquiry_update_survives_an_email_failure(self):
        inquiry = Inquiry.objects.create(
            property=self.property, seeker=self.seeker, message="Question"
        )
        self.client.force_authenticate(self.provider)

        with patch("listing.notifications.send_mail", side_effect=ValueError("bad header")):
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

        with patch("listing.notifications.send_mail", side_effect=ValueError("bad header")):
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
