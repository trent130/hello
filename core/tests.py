from django.apps import apps
from django.test import TestCase, override_settings

from .checks import cache_configuration_check, proxy_tls_configuration_check
from .models import TimeStampedModel


class HealthEndpointTest(TestCase):
    def test_health_reports_application_and_database_readiness(self):
        response = self.client.get("/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "database": "ok"})

    def test_health_only_accepts_get_requests(self):
        response = self.client.post("/health/", {})

        self.assertEqual(response.status_code, 405)


class ConfigurationCheckTest(TestCase):
    @override_settings(DEBUG=False, CACHE_URL="", TESTING=False)
    def test_cache_check_fires_without_a_shared_cache_in_production(self):
        errors = cache_configuration_check(None)

        self.assertEqual([error.id for error in errors], ["core.E001"])

    @override_settings(DEBUG=True, CACHE_URL="")
    def test_cache_check_passes_in_debug(self):
        self.assertEqual(cache_configuration_check(None), [])

    @override_settings(DEBUG=False, CACHE_URL="redis://localhost:6379/0")
    def test_cache_check_passes_with_a_shared_cache(self):
        self.assertEqual(cache_configuration_check(None), [])

    @override_settings(DEBUG=False, SECURE_SSL_REDIRECT=True, SECURE_PROXY_SSL_HEADER=None)
    def test_proxy_check_warns_when_redirecting_without_a_proxy_header(self):
        warnings = proxy_tls_configuration_check(None)

        self.assertEqual([warning.id for warning in warnings], ["core.W001"])

    @override_settings(
        DEBUG=False,
        SECURE_SSL_REDIRECT=True,
        SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),
    )
    def test_proxy_check_passes_with_a_proxy_header(self):
        self.assertEqual(proxy_tls_configuration_check(None), [])


class ProjectLayoutTest(TestCase):
    def test_frontend_directory_is_not_an_installed_app(self):
        self.assertFalse(apps.is_installed("frontend"))

    def test_timestamped_model_is_abstract(self):
        self.assertTrue(TimeStampedModel._meta.abstract)

    def test_removed_api_auth_routes_are_gone(self):
        self.assertEqual(self.client.get("/api-auth/login/").status_code, 404)
