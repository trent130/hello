import re
import threading
from datetime import timedelta
from unittest import mock

from django.conf import settings
from django.contrib import admin
from django.contrib.auth.forms import ReadOnlyPasswordHashField
from django.core import mail
from django.core.cache import cache
from django.db import IntegrityError, connections, transaction
from django.test import RequestFactory, TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from .admin import CustomUserAdmin
from .authentication import LOGIN_AT_CLAIM
from .models import CustomUser, ProviderApplication
from .throttles import LoginEmailRateThrottle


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


# --- Edge-review regressions (EA-01, EA-02, EA-03, EA-04, EA-05, EI-03) ---


def csrf_token(client):
    client.get("/user/get_csrf_token/")
    return client.cookies[settings.CSRF_COOKIE_NAME].value


def login(client, email, password):
    return client.post(
        "/user/api/v1/auth/login/",
        {"email": email, "password": password},
        format="json",
        HTTP_X_CSRFTOKEN=csrf_token(client),
    )


class AccessTokenRevocationTest(TestCase):
    """EA-01: logout revokes the access cookie, not just the refresh token."""

    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)
        self.user = CustomUser.objects.create_user(
            username="revoke-user", email="revoke@example.com", password="password123"
        )

    def test_access_cookie_is_rejected_after_logout(self):
        self.assertEqual(login(self.client, "revoke@example.com", "password123").status_code, 200)
        access = self.client.cookies[settings.AUTH_ACCESS_COOKIE].value

        response = self.client.post("/user/logout/", HTTP_X_CSRFTOKEN=csrf_token(self.client))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Replay the access cookie captured before logout.
        self.client.cookies[settings.AUTH_ACCESS_COOKIE] = access
        replay = self.client.get("/user/api/v1/auth/me/")
        self.assertEqual(replay.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_bearer_access_token_still_works_before_logout(self):
        self.assertEqual(login(self.client, "revoke@example.com", "password123").status_code, 200)
        access = self.client.cookies[settings.AUTH_ACCESS_COOKIE].value

        response = self.client.get("/user/api/v1/auth/me/", HTTP_AUTHORIZATION=f"Bearer {access}")

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_access_token_is_rejected_as_a_bearer_header_after_logout(self):
        self.assertEqual(login(self.client, "revoke@example.com", "password123").status_code, 200)
        access = self.client.cookies[settings.AUTH_ACCESS_COOKIE].value

        self.client.post("/user/logout/", HTTP_X_CSRFTOKEN=csrf_token(self.client))
        replay = self.client.get("/user/api/v1/auth/me/", HTTP_AUTHORIZATION=f"Bearer {access}")

        self.assertEqual(replay.status_code, status.HTTP_401_UNAUTHORIZED)


class StaleAccessCookieTest(TestCase):
    """EA-02: a bad access cookie must not lock the client out."""

    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)
        self.user = CustomUser.objects.create_user(
            username="stale-user", email="stale@example.com", password="password123"
        )

    def set_corrupt_access_cookie(self):
        self.client.cookies[settings.AUTH_ACCESS_COOKIE] = "not-a-jwt"

    def test_login_works_with_a_corrupt_access_cookie(self):
        self.set_corrupt_access_cookie()

        response = login(self.client, "stale@example.com", "password123")

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_login_works_with_an_expired_access_cookie(self):
        expired = AccessToken.for_user(self.user)
        expired.set_exp(
            from_time=timezone.now() - timedelta(hours=1), lifetime=timedelta(minutes=5)
        )
        self.client.cookies[settings.AUTH_ACCESS_COOKIE] = str(expired)

        response = login(self.client, "stale@example.com", "password123")

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_refresh_works_with_a_corrupt_access_cookie(self):
        self.assertEqual(login(self.client, "stale@example.com", "password123").status_code, 200)
        self.set_corrupt_access_cookie()

        response = self.client.post(
            "/user/api/v1/auth/refresh/", HTTP_X_CSRFTOKEN=csrf_token(self.client)
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_register_works_with_a_corrupt_access_cookie(self):
        self.set_corrupt_access_cookie()

        response = self.client.post(
            "/user/api/v1/auth/register/",
            {
                "username": "stale-new",
                "first_name": "New",
                "last_name": "User",
                "email": "stale-new@example.com",
                "password": "Str0ng-Passw0rd!x",
            },
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token(self.client),
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_logout_works_with_a_corrupt_access_cookie(self):
        self.assertEqual(login(self.client, "stale@example.com", "password123").status_code, 200)
        self.set_corrupt_access_cookie()

        response = self.client.post("/user/logout/", HTTP_X_CSRFTOKEN=csrf_token(self.client))

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_public_reads_work_with_a_corrupt_access_cookie(self):
        self.set_corrupt_access_cookie()

        response = self.client.get("/api/v1/listings/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_protected_reads_still_reject_a_corrupt_access_cookie(self):
        self.set_corrupt_access_cookie()

        response = self.client.get("/user/api/v1/auth/me/")

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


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


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class PasswordResetApiTest(TestCase):
    """EA-04: password reset and change password."""

    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)
        self.user = CustomUser.objects.create_user(
            username="reset-user", email="reset@example.com", password="Old-Passw0rd!23"
        )

    def request_reset(self, email):
        return self.client.post(
            "/user/api/v1/auth/password/reset/",
            {"email": email},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token(self.client),
        )

    def confirm_reset(self, uid, token, new_password):
        return self.client.post(
            "/user/api/v1/auth/password/reset/confirm/",
            {"uid": uid, "token": token, "new_password": new_password},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token(self.client),
        )

    def change_password(self, current_password, new_password):
        self.client.force_authenticate(self.user)
        return self.client.post(
            "/user/api/v1/auth/password/change/",
            {"current_password": current_password, "new_password": new_password},
            format="json",
        )

    def extract_credentials(self):
        match = re.search(r"uid=([^&\s]+)&token=([^\s]+)", mail.outbox[-1].body)
        self.assertIsNotNone(match)
        return match.group(1), match.group(2)

    def test_unknown_email_gets_the_same_response_and_no_mail(self):
        known = self.request_reset("reset@example.com")
        sent = len(mail.outbox)

        unknown = self.request_reset("nobody@example.com")

        self.assertEqual(known.status_code, status.HTTP_200_OK)
        self.assertEqual(unknown.status_code, status.HTTP_200_OK)
        self.assertEqual(known.data, unknown.data)
        self.assertEqual(len(mail.outbox), sent)

    def test_inactive_user_gets_no_mail(self):
        CustomUser.objects.create_user(
            username="inactive-reset",
            email="inactive@example.com",
            password="password123",
            is_active=False,
        )
        sent = len(mail.outbox)

        response = self.request_reset("inactive@example.com")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), sent)

    def test_reset_link_is_single_use_and_changes_the_password(self):
        self.request_reset("reset@example.com")
        self.assertIn(f"{settings.FRONTEND_URL}/reset-password", mail.outbox[-1].body)
        uid, token = self.extract_credentials()

        response = self.confirm_reset(uid, token, "New-Passw0rd!23")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("New-Passw0rd!23"))

        replay = self.confirm_reset(uid, token, "Other-Passw0rd!23")
        self.assertEqual(replay.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("token", replay.data)

    def test_old_password_no_longer_works_after_a_reset(self):
        self.request_reset("reset@example.com")
        uid, token = self.extract_credentials()
        self.confirm_reset(uid, token, "New-Passw0rd!23")

        old_login = login(
            APIClient(enforce_csrf_checks=True), "reset@example.com", "Old-Passw0rd!23"
        )
        new_login = login(
            APIClient(enforce_csrf_checks=True), "reset@example.com", "New-Passw0rd!23"
        )

        self.assertEqual(old_login.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(new_login.status_code, status.HTTP_200_OK)

    def test_expired_token_is_rejected(self):
        self.request_reset("reset@example.com")
        uid, token = self.extract_credentials()

        with override_settings(PASSWORD_RESET_TIMEOUT=-1):
            response = self.confirm_reset(uid, token, "New-Passw0rd!23")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.user.refresh_from_db()
        self.assertFalse(self.user.check_password("New-Passw0rd!23"))

    def test_weak_new_password_is_rejected(self):
        self.request_reset("reset@example.com")
        uid, token = self.extract_credentials()

        response = self.confirm_reset(uid, token, "password")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("new_password", response.data)

    def test_malformed_uid_is_a_400_not_a_500(self):
        response = self.confirm_reset("not-a-uid!", "token", "New-Passw0rd!23")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("token", response.data)

    def test_change_password_requires_the_current_password(self):
        response = self.change_password("wrong-password", "New-Passw0rd!23")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("current_password", response.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Old-Passw0rd!23"))

    def test_change_password_updates_it_and_enforces_validators(self):
        weak = self.change_password("Old-Passw0rd!23", "password")
        self.assertEqual(weak.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("new_password", weak.data)

        response = self.change_password("Old-Passw0rd!23", "New-Passw0rd!23")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("New-Passw0rd!23"))

    def test_reset_revokes_existing_refresh_tokens(self):
        self.assertEqual(
            login(self.client, "reset@example.com", "Old-Passw0rd!23").status_code, 200
        )
        refresh = self.client.cookies[settings.AUTH_REFRESH_COOKIE].value
        self.request_reset("reset@example.com")
        uid, token = self.extract_credentials()
        self.confirm_reset(uid, token, "New-Passw0rd!23")

        self.client.cookies[settings.AUTH_REFRESH_COOKIE] = refresh
        response = self.client.post(
            "/user/api/v1/auth/refresh/", HTTP_X_CSRFTOKEN=csrf_token(self.client)
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_change_password_revokes_existing_refresh_tokens(self):
        self.assertEqual(
            login(self.client, "reset@example.com", "Old-Passw0rd!23").status_code, 200
        )
        refresh = self.client.cookies[settings.AUTH_REFRESH_COOKIE].value
        self.change_password("Old-Passw0rd!23", "New-Passw0rd!23")

        self.client.cookies[settings.AUTH_REFRESH_COOKIE] = refresh
        response = self.client.post(
            "/user/api/v1/auth/refresh/", HTTP_X_CSRFTOKEN=csrf_token(self.client)
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_confirm_has_its_own_throttle_bucket(self):
        for _ in range(5):
            self.request_reset("reset@example.com")
        blocked = self.request_reset("reset@example.com")
        self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        uid, token = self.extract_credentials()

        response = self.confirm_reset(uid, token, "New-Passw0rd!23")

        self.assertEqual(response.status_code, status.HTTP_200_OK)


class AccessTokenRevocationDurabilityTest(TestCase):
    """Revocation must survive a cache flush (Redis restart, eviction)."""

    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)
        self.user = CustomUser.objects.create_user(
            username="durable-user", email="durable@example.com", password="password123"
        )

    def test_revocation_survives_cache_clear(self):
        self.assertEqual(login(self.client, "durable@example.com", "password123").status_code, 200)
        access = self.client.cookies[settings.AUTH_ACCESS_COOKIE].value
        self.client.post("/user/logout/", HTTP_X_CSRFTOKEN=csrf_token(self.client))

        cache.clear()  # simulate a flushed/evicted cache

        bearer = self.client.get("/user/api/v1/auth/me/", HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(bearer.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.cookies[settings.AUTH_ACCESS_COOKIE] = access
        cookie = self.client.get("/user/api/v1/auth/me/")
        self.assertEqual(cookie.status_code, status.HTTP_401_UNAUTHORIZED)


class EmailDuplicatesCommandTest(TestCase):
    def setUp(self):
        # create() bypasses manager normalization on purpose: legacy rows.
        self.conflict_a = CustomUser.objects.create(
            username="legacy-a", email="Mixed@Example.com", password="x"
        )
        self.conflict_b = CustomUser.objects.create(
            username="legacy-b", email="mixed@example.com", password="x"
        )
        self.clean = CustomUser.objects.create(
            username="legacy-c", email="Clean@Example.com", password="x"
        )

    def run_command(self, *args):
        from io import StringIO

        from django.core.management import call_command

        output = StringIO()
        call_command("email_duplicates", *args, stdout=output)
        return output.getvalue()

    def test_dry_run_reports_conflicts_and_changes_nothing(self):
        output = self.run_command()

        self.assertIn("CONFLICT mixed@example.com", output)
        self.assertTrue(CustomUser.objects.filter(pk=self.clean.pk, email="Clean@Example.com").exists())
        self.assertEqual(
            CustomUser.objects.filter(email__iexact="mixed@example.com").count(), 2
        )

    def test_normalize_lowercases_unambiguous_only(self):
        output = self.run_command("--normalize")

        self.clean.refresh_from_db()
        self.conflict_a.refresh_from_db()
        self.conflict_b.refresh_from_db()
        self.assertEqual(self.clean.email, "clean@example.com")
        self.assertEqual(self.conflict_a.email, "Mixed@Example.com")
        self.assertEqual(self.conflict_b.email, "mixed@example.com")
        self.assertIn("1 conflict group(s)", output)


class LoginThrottleIdentityTest(TestCase):
    """vuln-0002: a client-supplied X-Forwarded-For must not pick the bucket.

    Runs against the real configured NUM_PROXIES (0 in the shipped default),
    so a regression to ``None`` - which trusts XFF - fails this test.
    """

    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)

    def test_rotating_x_forwarded_for_still_hits_the_login_throttle(self):
        statuses = []
        for attempt in range(6):
            response = self.client.post(
                "/user/api/v1/auth/login/",
                {"email": "throttle@example.com", "password": "wrong-password"},
                format="json",
                HTTP_X_CSRFTOKEN=csrf_token(self.client),
                HTTP_X_FORWARDED_FOR=f"203.0.113.{attempt + 1}",
            )
            statuses.append(response.status_code)

        self.assertEqual(statuses[:5], [status.HTTP_400_BAD_REQUEST] * 5)
        self.assertEqual(statuses[5], status.HTTP_429_TOO_MANY_REQUESTS)


class _FakeTimer:
    """Stand-in for ``SimpleRateThrottle.timer`` with a controllable clock."""

    def __init__(self, start):
        self.now = start

    def __call__(self):
        return self.now


class LoginEmailThrottleTest(TestCase):
    """R2: the login throttle also follows the account, not only the address."""

    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)
        self.user = CustomUser.objects.create_user(
            username="email-throttle",
            email="known@example.com",
            password="password123",
        )

    def attempt(
        self,
        email,
        password="wrong-password",
        remote_addr="127.0.0.1",
        forwarded_for=None,
    ):
        return self.client.post(
            "/user/api/v1/auth/login/",
            {"email": email, "password": password},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token(self.client),
            REMOTE_ADDR=remote_addr,
            HTTP_X_FORWARDED_FOR=forwarded_for or remote_addr,
        )

    def login_rate(self, rate):
        framework = {
            **settings.REST_FRAMEWORK,
            "DEFAULT_THROTTLE_RATES": {
                **settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"],
                "login_email": rate,
            },
        }
        return override_settings(REST_FRAMEWORK=framework)

    def test_same_account_is_throttled_across_rotating_addresses(self):
        with self.login_rate("2/minute"):
            statuses = [
                self.attempt(
                    "victim@example.com",
                    remote_addr=f"198.51.100.{n}",
                    forwarded_for=f"203.0.113.{n}",
                ).status_code
                for n in range(1, 4)
            ]

        self.assertEqual(
            statuses,
            [
                status.HTTP_400_BAD_REQUEST,
                status.HTTP_400_BAD_REQUEST,
                status.HTTP_429_TOO_MANY_REQUESTS,
            ],
        )

    def test_different_accounts_have_independent_buckets(self):
        with self.login_rate("1/minute"):
            self.assertEqual(
                self.attempt("first@example.com", remote_addr="192.0.2.1").status_code,
                status.HTTP_400_BAD_REQUEST,
            )
            self.assertEqual(
                self.attempt("first@example.com", remote_addr="192.0.2.2").status_code,
                status.HTTP_429_TOO_MANY_REQUESTS,
            )
            self.assertEqual(
                self.attempt("second@example.com", remote_addr="192.0.2.3").status_code,
                status.HTTP_400_BAD_REQUEST,
            )

    def test_per_ip_login_throttle_still_applies(self):
        statuses = [
            self.attempt(
                f"user{n}@example.com",
                remote_addr="192.0.2.50",
                forwarded_for="192.0.2.50",
            ).status_code
            for n in range(6)
        ]

        self.assertEqual(statuses[:5], [status.HTTP_400_BAD_REQUEST] * 5)
        self.assertEqual(statuses[5], status.HTTP_429_TOO_MANY_REQUESTS)

    def test_account_throttle_does_not_apply_to_other_endpoints(self):
        with self.login_rate("1/minute"):
            self.attempt("only-login@example.com", remote_addr="192.0.2.10")
            self.assertEqual(
                self.attempt("only-login@example.com", remote_addr="192.0.2.11").status_code,
                status.HTTP_429_TOO_MANY_REQUESTS,
            )
            response = self.client.post(
                "/user/api/v1/auth/password/reset/",
                {"email": "only-login@example.com"},
                format="json",
                REMOTE_ADDR="192.0.2.12",
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_throttled_response_is_identical_for_registered_and_unknown_email(self):
        timer = _FakeTimer(1_700_000_000.0)
        with self.login_rate("1/minute"), mock.patch.object(LoginEmailRateThrottle, "timer", timer):
            self.attempt("known@example.com", remote_addr="192.0.2.21")
            registered = self.attempt("known@example.com", remote_addr="192.0.2.22")
            self.attempt("nobody@example.com", remote_addr="192.0.2.23")
            unknown = self.attempt("nobody@example.com", remote_addr="192.0.2.24")

        self.assertEqual(registered.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(unknown.status_code, registered.status_code)
        self.assertEqual(unknown.data, registered.data)

    def test_successful_login_works_again_after_the_throttle_window(self):
        timer = _FakeTimer(1_700_000_000.0)
        with self.login_rate("1/minute"), mock.patch.object(LoginEmailRateThrottle, "timer", timer):
            self.assertEqual(
                self.attempt("known@example.com", remote_addr="192.0.2.31").status_code,
                status.HTTP_400_BAD_REQUEST,
            )
            self.assertEqual(
                self.attempt("known@example.com", remote_addr="192.0.2.32").status_code,
                status.HTTP_429_TOO_MANY_REQUESTS,
            )

            timer.now += 61

            response = self.attempt(
                "known@example.com",
                password="password123",
                remote_addr="192.0.2.33",
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)


class LogoutRefreshRevocationTest(TestCase):
    """vuln-0003: logout revokes refresh tokens without the path-scoped cookie."""

    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)
        self.user = CustomUser.objects.create_user(
            username="logout-user", email="logout@example.com", password="password123"
        )

    def test_logout_without_refresh_cookie_revokes_outstanding_refresh_tokens(self):
        self.assertEqual(
            login(self.client, "logout@example.com", "password123").status_code, 200
        )
        refresh = self.client.cookies[settings.AUTH_REFRESH_COOKIE].value
        # A browser never sends the path-scoped refresh cookie to /user/logout/.
        del self.client.cookies[settings.AUTH_REFRESH_COOKIE]

        response = self.client.post("/user/logout/", HTTP_X_CSRFTOKEN=csrf_token(self.client))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.client.cookies[settings.AUTH_REFRESH_COOKIE] = refresh
        replay = self.client.post(
            "/user/api/v1/auth/refresh/", HTTP_X_CSRFTOKEN=csrf_token(self.client)
        )
        self.assertEqual(replay.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_bearer_logout_revokes_the_presented_access_token_and_refresh_tokens(self):
        self.assertEqual(
            login(self.client, "logout@example.com", "password123").status_code, 200
        )
        access = self.client.cookies[settings.AUTH_ACCESS_COOKIE].value
        refresh = self.client.cookies[settings.AUTH_REFRESH_COOKIE].value

        response = self.client.post(
            "/user/logout/",
            HTTP_AUTHORIZATION=f"Bearer {access}",
            HTTP_X_CSRFTOKEN=csrf_token(self.client),
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        replay_access = self.client.get(
            "/user/api/v1/auth/me/", HTTP_AUTHORIZATION=f"Bearer {access}"
        )
        self.assertEqual(replay_access.status_code, status.HTTP_401_UNAUTHORIZED)
        self.client.cookies[settings.AUTH_REFRESH_COOKIE] = refresh
        replay_refresh = self.client.post(
            "/user/api/v1/auth/refresh/", HTTP_X_CSRFTOKEN=csrf_token(self.client)
        )
        self.assertEqual(replay_refresh.status_code, status.HTTP_401_UNAUTHORIZED)


class RefreshRotationConcurrencyTest(TransactionTestCase):
    """vuln-0004: one refresh token rotates exactly once under concurrency."""

    def setUp(self):
        cache.clear()
        self.user = CustomUser.objects.create_user(
            username="race-user", email="race@example.com", password="password123"
        )
        self.login_client = APIClient(enforce_csrf_checks=True)
        self.assertEqual(
            login(self.login_client, "race@example.com", "password123").status_code, 200
        )
        self.refresh = self.login_client.cookies[settings.AUTH_REFRESH_COOKIE].value
        self.csrf = csrf_token(self.login_client)

    def test_concurrent_refresh_of_one_token_has_exactly_one_winner(self):
        workers = 6
        barrier = threading.Barrier(workers, timeout=10)
        results = []
        errors = []

        def refresh_once():
            client = APIClient(enforce_csrf_checks=True)
            client.cookies[settings.CSRF_COOKIE_NAME] = self.csrf
            client.cookies[settings.AUTH_REFRESH_COOKIE] = self.refresh
            try:
                barrier.wait()
                response = client.post(
                    "/user/api/v1/auth/refresh/", HTTP_X_CSRFTOKEN=self.csrf
                )
                rotated = response.cookies.get(settings.AUTH_REFRESH_COOKIE)
                results.append((response.status_code, rotated.value if rotated else None))
            except Exception as exc:  # noqa: BLE001 - reported in the main thread
                errors.append(exc)
            finally:
                connections.close_all()

        threads = [threading.Thread(target=refresh_once) for _ in range(workers)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(errors, [])
        statuses = [status_code for status_code, _ in results]
        self.assertEqual(statuses.count(200), 1)
        self.assertEqual(statuses.count(401), workers - 1)
        winner = next(token for status_code, token in results if status_code == 200)
        self.assertIsNotNone(winner)

        client = APIClient(enforce_csrf_checks=True)
        client.cookies[settings.CSRF_COOKIE_NAME] = self.csrf
        client.cookies[settings.AUTH_REFRESH_COOKIE] = self.refresh
        replay = client.post("/user/api/v1/auth/refresh/", HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(replay.status_code, status.HTTP_401_UNAUTHORIZED)

        client.cookies[settings.AUTH_REFRESH_COOKIE] = winner
        follow_up = client.post("/user/api/v1/auth/refresh/", HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(follow_up.status_code, status.HTTP_200_OK)


class _FrozenTime:
    """Replacement for ``timezone.now`` whose value a test can advance."""

    def __init__(self, start):
        self.current = start

    def now(self):
        return self.current

    def advance(self, **delta):
        self.current += timedelta(**delta)


class RefreshAbsoluteLifetimeTest(TestCase):
    """R1: rotation cannot extend a session past the absolute lifetime."""

    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)
        self.user = CustomUser.objects.create_user(
            username="absolute-user",
            email="absolute@example.com",
            password="password123",
        )

    def refresh(self, data=None):
        return self.client.post(
            "/user/api/v1/auth/refresh/",
            data or {},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token(self.client),
        )

    def test_rotation_preserves_the_original_login_claim(self):
        self.assertEqual(login(self.client, "absolute@example.com", "password123").status_code, 200)
        original = RefreshToken(self.client.cookies[settings.AUTH_REFRESH_COOKIE].value)
        self.assertIn(LOGIN_AT_CLAIM, original.payload)

        response = self.refresh()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        rotated = RefreshToken(response.cookies[settings.AUTH_REFRESH_COOKIE].value)
        self.assertEqual(rotated[LOGIN_AT_CLAIM], original[LOGIN_AT_CLAIM])
        self.assertNotEqual(rotated["jti"], original["jti"])

    @override_settings(AUTH_REFRESH_ABSOLUTE_LIFETIME=timedelta(minutes=30))
    def test_refresh_after_the_cap_is_401_and_mints_no_access_token(self):
        # Start in the past: PyJWT validates `iat`/`exp` against the real
        # clock, so a frozen clock ahead of real time would make rotated
        # tokens immature and reject them before the cap check runs.
        clock = _FrozenTime(timezone.now() - timedelta(hours=2))
        with (
            mock.patch("django.utils.timezone.now", new=clock.now),
            mock.patch("rest_framework_simplejwt.tokens.aware_utcnow", new=clock.now),
        ):
            self.assertEqual(
                login(self.client, "absolute@example.com", "password123").status_code, 200
            )
            clock.advance(minutes=1)
            rotated_response = self.refresh()
            self.assertEqual(rotated_response.status_code, status.HTTP_200_OK)
            self.client.cookies[settings.AUTH_REFRESH_COOKIE] = rotated_response.cookies[
                settings.AUTH_REFRESH_COOKIE
            ].value

            # 31 minutes after login: inside the rotated token's sliding window
            # and not blacklisted, but past the absolute cap. The client-sent
            # login_at must not extend it.
            clock.advance(minutes=30)
            denied = self.refresh({"login_at": int(clock.current.timestamp()) + 86400})

        self.assertEqual(denied.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn("detail", denied.data)
        self.assertNotIn(settings.AUTH_ACCESS_COOKIE, denied.cookies)
        self.assertNotIn(settings.AUTH_REFRESH_COOKIE, denied.cookies)
