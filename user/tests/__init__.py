from unittest import mock

from django.conf import settings
from django.contrib import admin
from django.contrib.auth.forms import ReadOnlyPasswordHashField
from django.core.cache import cache
from django.test import RequestFactory, TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from ..admin import CustomUserAdmin
from ..models import CustomUser
from ..throttles import LoginEmailRateThrottle

from .helpers import _FakeTimer, csrf_token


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
        self.assertTrue(
            CustomUser.objects.filter(pk=self.clean.pk, email="Clean@Example.com").exists()
        )
        self.assertEqual(CustomUser.objects.filter(email__iexact="mixed@example.com").count(), 2)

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
