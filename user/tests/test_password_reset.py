import re

from django.conf import settings
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from ..models import CustomUser

from .helpers import csrf_token, login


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
