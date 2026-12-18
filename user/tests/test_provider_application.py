from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from ..models import CustomUser, ProviderApplication


class ProviderApplicationApiTest(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = CustomUser.objects.create_user(
            username="applicant",
            email="applicant@example.com",
            password="password123",
        )
        self.admin = CustomUser.objects.create_superuser(
            username="admin",
            email="admin@example.com",
            password="password123",
        )

    def test_user_can_apply_to_become_a_provider(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            "/user/api/v1/provider/applications/",
            {"requested_type": "landlord", "organization_name": "Applicant Homes"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(
            ProviderApplication.objects.filter(user=self.user, status="pending").exists()
        )

    def test_reading_applications_does_not_consume_the_application_throttle(self):
        self.client.force_authenticate(self.user)
        for _ in range(4):
            self.assertEqual(
                self.client.get("/user/api/v1/provider/applications/").status_code,
                status.HTTP_200_OK,
            )

        response = self.client.post(
            "/user/api/v1/provider/applications/",
            {"requested_type": "landlord"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_second_pending_application_is_rejected_by_the_database(self):
        ProviderApplication.objects.create(user=self.user, requested_type="agent")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProviderApplication.objects.create(user=self.user, requested_type="agent")

    def test_duplicate_pending_application_returns_a_validation_error(self):
        self.client.force_authenticate(self.user)
        payload = {"requested_type": "landlord"}
        self.assertEqual(
            self.client.post(
                "/user/api/v1/provider/applications/", payload, format="json"
            ).status_code,
            status.HTTP_201_CREATED,
        )

        response = self.client.post("/user/api/v1/provider/applications/", payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_admin_approval_promotes_provider(self):
        application = ProviderApplication.objects.create(user=self.user, requested_type="agent")
        self.client.force_authenticate(self.admin)

        response = self.client.patch(
            f"/user/api/v1/provider/applications/{application.pk}/review/",
            {"status": "approved", "review_notes": "Verified"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.user_type, "agent")
        self.assertEqual(self.user.provider_status, "approved")

    def test_review_rejects_non_object_and_invalid_bodies(self):
        application = ProviderApplication.objects.create(user=self.user, requested_type="agent")
        self.client.force_authenticate(self.admin)

        for body in (None, [], {"status": ["approved"]}, {"status": "bogus"}):
            with self.subTest(body=body):
                response = self.client.patch(
                    f"/user/api/v1/provider/applications/{application.pk}/review/",
                    body,
                    format="json",
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        application.refresh_from_db()
        self.assertEqual(application.status, "pending")
