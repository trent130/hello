from django.conf import settings
from django.contrib import admin
from django.contrib.auth.forms import ReadOnlyPasswordHashField
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from .admin import CustomUserAdmin
from .models import CustomUser, ProviderApplication


class AuthenticationApiTest(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)
        self.user = CustomUser.objects.create_user(
            username="auth-user",
            email="auth@example.com",
            password="password123",
            first_name="Auth",
        )

    def login(self):
        self.client.get("/user/get_csrf_token/")
        csrf_token = self.client.cookies[settings.CSRF_COOKIE_NAME].value
        return self.client.post(
            "/user/api/v1/auth/login/",
            {"email": "auth@example.com", "password": "password123"},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

    def test_login_sets_http_only_auth_cookies(self):
        response = self.login()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn("token", response.data)
        self.assertIn("realestate_access", response.cookies)
        self.assertTrue(response.cookies["realestate_access"]["httponly"])
        self.assertIn("realestate_refresh", response.cookies)

    def test_refresh_cookie_is_scoped_to_the_refresh_endpoint(self):
        response = self.login()

        self.assertEqual(response.cookies["realestate_access"]["path"], "/")
        self.assertEqual(
            response.cookies["realestate_refresh"]["path"],
            "/user/api/v1/auth/refresh/",
        )

    def test_cookie_authentication_can_fetch_current_user(self):
        login_response = self.login()

        response = self.client.get("/user/api/v1/auth/me/")

        self.assertEqual(login_response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["email"], "auth@example.com")

    def test_refresh_rotates_and_blacklists_the_previous_refresh_cookie(self):
        self.login()
        self.client.get("/user/get_csrf_token/")
        csrf_token = self.client.cookies[settings.CSRF_COOKIE_NAME].value
        original_refresh = self.client.cookies["realestate_refresh"].value

        response = self.client.post(
            "/user/api/v1/auth/refresh/",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        rotated_refresh = response.cookies["realestate_refresh"].value
        self.assertNotEqual(original_refresh, rotated_refresh)

        self.client.cookies["realestate_refresh"] = original_refresh
        replay_response = self.client.post(
            "/user/api/v1/auth/refresh/",
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertEqual(replay_response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_cookie_authentication_requires_csrf_for_state_changes(self):
        self.login()

        response = self.client.post(
            "/user/api/v1/provider/applications/",
            {"requested_type": "landlord"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_cookie_authentication_rejects_a_foreign_origin(self):
        self.login()
        self.client.get("/user/get_csrf_token/")
        csrf_token = self.client.cookies[settings.CSRF_COOKIE_NAME].value

        response = self.client.post(
            "/user/api/v1/provider/applications/",
            {"requested_type": "landlord"},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
            HTTP_ORIGIN="https://evil.example.com",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_logout_clears_cookie_authentication(self):
        self.login()
        self.client.get("/user/get_csrf_token/")
        csrf_token = self.client.cookies[settings.CSRF_COOKIE_NAME].value

        response = self.client.post(
            "/user/logout/",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            self.client.get("/user/api/v1/auth/me/").status_code, status.HTTP_401_UNAUTHORIZED
        )

    @override_settings(SESSION_COOKIE_NAME="custom_session", CSRF_COOKIE_NAME="custom_csrf")
    def test_logout_deletes_the_configured_cookie_names(self):
        self.login()
        self.client.get("/user/get_csrf_token/")
        csrf_token = self.client.cookies["custom_csrf"].value

        response = self.client.post("/user/logout/", HTTP_X_CSRFTOKEN=csrf_token)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("custom_session", response.cookies)
        self.assertIn("custom_csrf", response.cookies)
        self.assertEqual(
            response.cookies["realestate_refresh"]["path"], "/user/api/v1/auth/refresh/"
        )

    def test_legacy_bearer_token_endpoints_are_retired(self):
        response = self.client.post("/api/token/", {}, format="json")

        self.assertEqual(response.status_code, status.HTTP_410_GONE)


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


class RegistrationApiTest(TestCase):
    def setUp(self):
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

    def test_registration_reports_a_duplicate_email_on_the_email_field(self):
        CustomUser.objects.create_user(
            username="existing",
            email="taken@example.com",
            password="password123",
        )

        response = self.register(email="taken@example.com")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("email", response.data)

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


class RemovedProfileEndpointsTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = CustomUser.objects.create_user(
            username="legacy-user",
            email="legacy@example.com",
            password="password123",
        )
        self.client.force_authenticate(self.user)

    def test_retired_profile_endpoints_return_404(self):
        for path in (
            "/user/profile/agent/",
            "/user/profile/client/",
            "/user/profile/owner/",
            "/user/profile/tenant/",
            "/user/appointment/",
            "/user/verify/",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, status.HTTP_404_NOT_FOUND)


class CustomUserAdminTest(TestCase):
    def test_admin_password_field_is_read_only(self):
        request = RequestFactory().get("/admin/")
        request.user = CustomUser(is_staff=True, is_superuser=True)
        admin_instance = CustomUserAdmin(CustomUser, admin.site)

        change_form = admin_instance.get_form(request, obj=CustomUser())

        self.assertIsInstance(change_form.base_fields["password"], ReadOnlyPasswordHashField)

    def test_admin_add_form_uses_password_confirmation(self):
        request = RequestFactory().get("/admin/")
        request.user = CustomUser(is_staff=True, is_superuser=True)
        admin_instance = CustomUserAdmin(CustomUser, admin.site)

        add_form = admin_instance.get_form(request, obj=None)

        self.assertIn("password1", add_form.base_fields)
        self.assertIn("password2", add_form.base_fields)
        self.assertNotIn("password", add_form.base_fields)


class PasswordHasherConfigurationTest(TestCase):
    def test_argon2_is_the_default_hasher(self):
        from django.contrib.auth.hashers import identify_hasher, make_password

        self.assertEqual(identify_hasher(make_password("candidate")).algorithm, "argon2")

    def test_legacy_pbkdf2_hashes_still_verify(self):
        from django.contrib.auth.hashers import check_password, make_password

        legacy = make_password("legacy-pass", hasher="pbkdf2_sha256")

        self.assertTrue(check_password("legacy-pass", legacy))
        self.assertFalse(check_password("wrong-pass", legacy))
