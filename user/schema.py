"""OpenAPI extensions for the cookie-based authentication scheme.

The extension is registered by importing this module. ``UserConfig.ready``
does that, because drf-spectacular only discovers extensions that have been
imported before schema generation runs.
"""

from django.conf import settings
from drf_spectacular.extensions import OpenApiAuthenticationExtension


class CookieJWTAuthenticationScheme(OpenApiAuthenticationExtension):
    """Describe ``CookieJWTAuthentication`` as an API key carried in a cookie."""

    target_class = "user.authentication.CookieJWTAuthentication"
    name = "cookieAuth"

    def get_security_definition(self, auto_schema):
        return {
            "type": "apiKey",
            "in": "cookie",
            "name": settings.AUTH_ACCESS_COOKIE,
        }
