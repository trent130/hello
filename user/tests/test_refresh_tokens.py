import threading
from datetime import timedelta
from unittest import mock

from django.conf import settings
from django.core.cache import cache
from django.db import connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from ..authentication import LOGIN_AT_CLAIM
from ..models import CustomUser

from .helpers import _FrozenTime, csrf_token, login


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
                response = client.post("/user/api/v1/auth/refresh/", HTTP_X_CSRFTOKEN=self.csrf)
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
