from django.conf import settings
from django.contrib import admin
from django.contrib.auth.forms import ReadOnlyPasswordHashField
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from datetime import timedelta

from .admin import CustomUserAdmin
from .models import Agent, Client, CustomUser, ProviderApplication, Tenant, Verification
from .serializers import AppointmentSerializer, VerificationSerializer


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

    def test_successful_registration_creates_the_user_and_tenant_profile(self):
        response = self.register()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = CustomUser.objects.get(email="new@example.com")
        self.assertTrue(Tenant.objects.filter(name=user).exists())


class ProfileApiTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = CustomUser.objects.create_user(
            username="profile-user",
            email="profile@example.com",
            password="password123",
        )
        self.other = CustomUser.objects.create_user(
            username="other-user",
            email="other@example.com",
            password="password123",
        )

    def test_agent_profile_includes_the_nested_user(self):
        Agent.objects.create(agent=self.user, dob=timezone.now() - timedelta(days=30 * 365))
        self.client.force_authenticate(self.user)

        response = self.client.get("/user/profile/agent/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["user"]["username"], "profile-user")

    def test_client_profile_includes_the_nested_user(self):
        Client.objects.create(
            customer=self.user,
            dob=timezone.now() - timedelta(days=30 * 365),
            phone_number="+254700111222",
        )
        self.client.force_authenticate(self.user)

        response = self.client.get("/user/profile/client/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["tenant"]["username"], "profile-user")

    def test_profile_endpoints_return_404_without_a_profile(self):
        self.client.force_authenticate(self.user)

        for path in ("/user/profile/agent/", "/user/profile/client/", "/user/profile/owner/"):
            self.assertEqual(self.client.get(path).status_code, status.HTTP_404_NOT_FOUND)

    def test_a_user_cannot_have_two_agent_profiles(self):
        Agent.objects.create(agent=self.user, dob=timezone.now() - timedelta(days=30 * 365))

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Agent.objects.create(agent=self.user, dob=timezone.now() - timedelta(days=30 * 365))

    def test_appointment_serializer_can_be_instantiated(self):
        self.assertIsNotNone(AppointmentSerializer())


class TenantProfileApiTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = CustomUser.objects.create_user(
            username="tenant-user",
            email="tenant@example.com",
            password="password123",
        )

    def test_get_does_not_create_a_tenant_profile(self):
        self.client.force_authenticate(self.user)

        response = self.client.get("/user/profile/tenant/")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(Tenant.objects.filter(name=self.user).exists())

    def test_get_returns_the_existing_tenant_profile(self):
        Tenant.objects.create(name=self.user, email=self.user.email)
        self.client.force_authenticate(self.user)

        response = self.client.get("/user/profile/tenant/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["email"], self.user.email)


class VerificationSerializerTest(TestCase):
    def test_protected_fields_are_read_only(self):
        user = CustomUser.objects.create_user(
            username="verify-user",
            email="verify@example.com",
            password="password123",
        )
        other = CustomUser.objects.create_user(
            username="verify-other",
            email="verify-other@example.com",
            password="password123",
        )
        verification = Verification.objects.create(
            user=user,
            expires=timezone.now() + timedelta(days=1),
        )

        serializer = VerificationSerializer(
            verification,
            data={
                "user": other.pk,
                "status": "verified",
                "expires": (timezone.now() + timedelta(days=3650)).isoformat(),
            },
            partial=True,
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data, {})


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
