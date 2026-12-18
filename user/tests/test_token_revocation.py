from django.conf import settings
from django.core.cache import cache
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from ..models import CustomUser

from .helpers import csrf_token, login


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


class LogoutRefreshRevocationTest(TestCase):
    """vuln-0003: logout revokes refresh tokens without the path-scoped cookie."""

    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)
        self.user = CustomUser.objects.create_user(
            username="logout-user", email="logout@example.com", password="password123"
        )

    def test_logout_without_refresh_cookie_revokes_outstanding_refresh_tokens(self):
        self.assertEqual(login(self.client, "logout@example.com", "password123").status_code, 200)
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
        self.assertEqual(login(self.client, "logout@example.com", "password123").status_code, 200)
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
