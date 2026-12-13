from django.apps import apps
from django.http import HttpResponse
from django.test import RequestFactory, TestCase, override_settings

from .checks import cache_configuration_check, proxy_tls_configuration_check
from .middleware import AdminNetworkRestrictionMiddleware
from .models import TimeStampedModel


class HealthEndpointTest(TestCase):
    def test_health_reports_application_and_database_readiness(self):
        response = self.client.get("/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "database": "ok"})

    def test_health_accepts_head_requests(self):
        response = self.client.head("/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"")

    def test_health_rejects_post_requests(self):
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


class AdminNetworkRestrictionTest(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.middleware = AdminNetworkRestrictionMiddleware(lambda request: HttpResponse("ok"))

    def request_admin(self, path="/admin/login/", remote_addr="10.1.2.3"):
        return self.middleware(self.factory.get(path, REMOTE_ADDR=remote_addr))

    @override_settings(DEBUG=False, ADMIN_ALLOWED_NETWORKS=["10.0.0.0/8"])
    def test_allows_admin_from_an_allowed_network(self):
        self.assertEqual(self.request_admin().status_code, 200)

    @override_settings(DEBUG=False, ADMIN_ALLOWED_NETWORKS=["10.0.0.0/8"])
    def test_allows_ipv4_mapped_ipv6_clients(self):
        self.assertEqual(self.request_admin(remote_addr="::ffff:10.1.2.3").status_code, 200)

    @override_settings(DEBUG=False, ADMIN_ALLOWED_NETWORKS=["10.0.0.0/8"])
    def test_blocks_admin_from_another_network(self):
        self.assertEqual(self.request_admin(remote_addr="192.168.1.5").status_code, 403)

    @override_settings(DEBUG=False, ADMIN_ALLOWED_NETWORKS=["10.0.0.0/8"])
    def test_does_not_block_non_admin_paths(self):
        self.assertEqual(
            self.request_admin(path="/health/", remote_addr="192.168.1.5").status_code,
            200,
        )

    @override_settings(DEBUG=False, ADMIN_ALLOWED_NETWORKS=[])
    def test_empty_allowlist_disables_the_restriction(self):
        self.assertEqual(self.request_admin(remote_addr="192.168.1.5").status_code, 200)

    @override_settings(DEBUG=True, ADMIN_ALLOWED_NETWORKS=["10.0.0.0/8"])
    def test_debug_is_never_restricted(self):
        self.assertEqual(self.request_admin(remote_addr="192.168.1.5").status_code, 200)

    @override_settings(DEBUG=False, ADMIN_ALLOWED_NETWORKS=["not-a-network"])
    def test_invalid_configuration_fails_closed(self):
        self.assertEqual(self.request_admin().status_code, 403)

    @override_settings(DEBUG=False, ADMIN_ALLOWED_NETWORKS=["10.0.0.0/8"])
    def test_invalid_client_address_is_blocked(self):
        self.assertEqual(self.request_admin(remote_addr="not-an-ip").status_code, 403)


class LegacyEndpointDeprecationTest(TestCase):
    def test_legacy_alias_is_marked_and_logged(self):
        with self.assertLogs("core.middleware", level="WARNING") as logs:
            response = self.client.get("/propertylist/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Deprecation"], "true")
        self.assertIn("Sunset", response.headers)
        self.assertIn("Deprecated API alias used: /propertylist/", logs.output[0])

    def test_canonical_endpoint_is_not_marked(self):
        response = self.client.get("/api/v1/listings/")

        self.assertNotIn("Deprecation", response.headers)
        self.assertNotIn("Sunset", response.headers)

    def test_legacy_alias_is_marked_even_when_unauthenticated(self):
        response = self.client.get("/payment/payment")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["Deprecation"], "true")


class ApiExceptionHandlerTest(TestCase):
    def test_permission_errors_keep_the_detail_envelope(self):
        from rest_framework.exceptions import PermissionDenied

        from core.exceptions import api_exception_handler

        response = api_exception_handler(PermissionDenied("You do not own this."), {})

        self.assertEqual(str(response.data["detail"]), "You do not own this.")

    def test_field_errors_stay_field_keyed(self):
        from rest_framework.exceptions import ValidationError

        from core.exceptions import api_exception_handler

        response = api_exception_handler(ValidationError({"email": ["Enter a valid email."]}), {})

        self.assertEqual(response.data, {"email": ["Enter a valid email."]})

    def test_list_payloads_are_wrapped(self):
        from rest_framework.exceptions import ValidationError

        from core.exceptions import api_exception_handler

        response = api_exception_handler(ValidationError(["Something is wrong."]), {})

        self.assertEqual(response.data, {"detail": ["Something is wrong."]})

    def test_unhandled_exceptions_fall_through(self):
        from core.exceptions import api_exception_handler

        self.assertIsNone(api_exception_handler(ValueError("boom"), {}))


class CookiePrefixTest(TestCase):
    def test_host_prefix_is_only_applied_to_secure_cookies(self):
        from main.settings import _host_prefixed

        self.assertEqual(_host_prefixed("realestate_access", False), "realestate_access")
        self.assertEqual(_host_prefixed("realestate_access", True), "__Host-realestate_access")
        self.assertEqual(_host_prefixed("__Host-custom", True), "__Host-custom")


class ProjectLayoutTest(TestCase):
    def test_frontend_directory_is_not_an_installed_app(self):
        self.assertFalse(apps.is_installed("frontend"))

    def test_timestamped_model_is_abstract(self):
        self.assertTrue(TimeStampedModel._meta.abstract)

    def test_removed_api_auth_routes_are_gone(self):
        self.assertEqual(self.client.get("/api-auth/login/").status_code, 404)
