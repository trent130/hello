from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from ..models import CustomUser

from .helpers import csrf_token, login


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
