from django.conf import settings
from django.core.cache import cache
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from ..models import CustomUser

from .helpers import csrf_token, login


class RegistrationApiTest(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)

    def register(self, **overrides):
        payload = {
            "username": "new-user",
            "first_name": "New",
            "last_name": "User",
            "email": "new@example.com",
            "password": "Str0ng-Passw0rd!x",
        }
        payload.update(overrides)
        self.client.get("/user/get_csrf_token/")
        csrf_token = self.client.cookies[settings.CSRF_COOKIE_NAME].value
        return self.client.post(
            "/user/api/v1/auth/register/",
            payload,
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

    def test_registration_rejects_common_passwords(self):
        response = self.register(password="password")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", response.data)

    def test_registration_hides_a_duplicate_email_behind_a_generic_error(self):
        CustomUser.objects.create_user(
            username="existing",
            email="taken@example.com",
            password="password123",
        )

        response = self.register(email="taken@example.com")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertNotIn("email", response.data)
        self.assertNotIn("already exists", str(response.data).lower())
        self.assertEqual(CustomUser.objects.filter(email="taken@example.com").count(), 1)

    def test_incomplete_registration_probe_is_identical_for_known_and_unknown_email(self):
        CustomUser.objects.create_user(
            username="probe-existing",
            email="probe-known@example.com",
            password="password123",
        )
        self.client.get("/user/get_csrf_token/")
        csrf = self.client.cookies[settings.CSRF_COOKIE_NAME].value

        def probe(email):
            return self.client.post(
                "/user/api/v1/auth/register/",
                {
                    "email": email,
                    "first_name": "QA",
                    "last_name": "Probe",
                    "password": "Str0ng-Passw0rd!x",
                },
                format="json",
                HTTP_X_CSRFTOKEN=csrf,
            )

        known = probe("probe-known@example.com")
        unknown = probe("probe-unknown@example.com")

        self.assertEqual(known.status_code, unknown.status_code)
        self.assertEqual(known.data, unknown.data)
        self.assertNotIn("email", known.data)

    def test_successful_registration_creates_only_the_user(self):
        response = self.register()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = CustomUser.objects.get(email="new@example.com")
        self.assertEqual(user.user_type, "customer")
        self.assertEqual(user.provider_status, "none")
        self.assertFalse(hasattr(user, "tenant_profile"))
        self.assertFalse(hasattr(user, "owners"))
        self.assertFalse(hasattr(user, "agents"))
        self.assertFalse(hasattr(user, "clients"))


class EmailCaseInsensitivityTest(TestCase):
    """EA-03: one mailbox maps to one account and login ignores case."""

    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)

    def register(self, email):
        return self.client.post(
            "/user/api/v1/auth/register/",
            {
                "username": "case-new",
                "first_name": "Case",
                "last_name": "New",
                "email": email,
                "password": "Str0ng-Passw0rd!x",
            },
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token(self.client),
        )

    def test_registration_stores_the_whole_address_lowercase(self):
        response = self.register("Mixed@Example.COM")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(CustomUser.objects.get(username="case-new").email, "mixed@example.com")

    def test_registration_rejects_a_case_variant_of_an_existing_email(self):
        CustomUser.objects.create_user(
            username="case-existing", email="Taken@Example.com", password="password123"
        )

        response = self.register("taken@example.com")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertNotIn("email", response.data)

    def test_login_accepts_a_case_variant(self):
        CustomUser.objects.create_user(
            username="case-login", email="Case@Example.com", password="password123"
        )

        response = login(self.client, "Case@Example.COM", "password123")

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_login_accepts_a_case_variant_of_a_legacy_mixed_case_row(self):
        user = CustomUser(username="legacy-case", email="Legacy@Example.com", first_name="Legacy")
        user.set_password("password123")
        user.save()

        response = login(self.client, "legacy@example.com", "password123")

        self.assertEqual(response.status_code, status.HTTP_200_OK)


class PasswordLengthTest(TestCase):
    """EA-05: passwords have a sane upper bound."""

    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)

    def register(self, password):
        return self.client.post(
            "/user/api/v1/auth/register/",
            {
                "username": "length-user",
                "first_name": "Length",
                "last_name": "User",
                "email": "length@example.com",
                "password": password,
            },
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token(self.client),
        )

    def test_registration_rejects_a_password_over_the_maximum(self):
        response = self.register("Aa1!" + "x" * 125)  # 129 characters

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", response.data)

    def test_registration_accepts_a_password_at_the_maximum(self):
        response = self.register("Aa1!" + "x" * 124)  # 128 characters

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
