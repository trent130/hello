from django.contrib import admin
from django.contrib.auth.forms import ReadOnlyPasswordHashField
from django.test import RequestFactory, TestCase
from rest_framework import status
from rest_framework.test import APIClient

from ..admin import CustomUserAdmin
from ..models import CustomUser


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
