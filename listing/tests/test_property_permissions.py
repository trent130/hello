from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient
from user.models import CustomUser
from ..models import Notification, Property, PropertyOffer

# from rest_framework.test import APITestCase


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
