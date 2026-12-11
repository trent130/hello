from django.conf import settings
from django.core.checks import Error, Tags, Warning, register


@register(Tags.security)
def cache_configuration_check(app_configs, **kwargs):
    if settings.DEBUG or settings.CACHE_URL or getattr(settings, "TESTING", False):
        return []

    return [
        Error(
            "CACHE_URL must be configured when DEBUG is False so throttling is shared across workers.",
            id="core.E001",
        )
    ]


@register(Tags.security)
def proxy_tls_configuration_check(app_configs, **kwargs):
    if settings.DEBUG:
        return []
    if settings.SECURE_SSL_REDIRECT and not getattr(settings, "SECURE_PROXY_SSL_HEADER", None):
        return [
            Warning(
                "SECURE_SSL_REDIRECT is enabled but SECURE_PROXY_SSL_HEADER is not set. "
                "Behind a TLS-terminating proxy Django sees plain HTTP and redirects "
                "forever; set USE_X_FORWARDED_PROTO=True only when the proxy overwrites "
                "X-Forwarded-Proto, or disable SECURE_SSL_REDIRECT for direct HTTP setups.",
                id="core.W001",
            )
        ]
    return []
