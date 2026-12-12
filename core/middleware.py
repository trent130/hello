import ipaddress
import logging
import re

from django.conf import settings
from django.http import HttpResponseForbidden

logger = logging.getLogger(__name__)

ADMIN_PATH_PREFIX = "/admin/"

# Legacy aliases kept for compatibility. Canonical endpoints live under
# /api/v1/ (or the resource-relative path documented in docs/api.md).
# Remove an alias and its pattern together once traffic logging shows none.
LEGACY_API_PATHS = (
    r"^/propertylist/?$",
    r"^/property/[^/]+/?$",
    r"^/notifications$",
    r"^/notification/read/?$",
    r"^/user/register/?$",
    r"^/user/login/?$",
    r"^/user/check_authentication/?$",
    r"^/payment/payment/?$",
    r"^/payment/transactions$",
)
LEGACY_API_PATTERNS = tuple(re.compile(pattern) for pattern in LEGACY_API_PATHS)


def _client_address(request):
    """Return the client IP, unwrapping IPv4-mapped IPv6 addresses."""
    try:
        address = ipaddress.ip_address(request.META.get("REMOTE_ADDR", ""))
    except ValueError:
        return None
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        return address.ipv4_mapped
    return address


def _allowed_networks():
    networks = []
    for entry in getattr(settings, "ADMIN_ALLOWED_NETWORKS", []):
        try:
            networks.append(ipaddress.ip_network(entry, strict=False))
        except ValueError:
            logger.error("Ignoring invalid ADMIN_ALLOWED_NETWORKS entry: %r", entry)
    return networks


class AdminNetworkRestrictionMiddleware:
    """Restrict ``/admin/`` to configured networks in production.

    Set ``ADMIN_ALLOWED_NETWORKS`` to a comma-separated list of CIDRs (for
    example a VPN range) to require admin traffic to originate there. An empty
    list disables the restriction, which keeps local development unchanged.
    If every configured entry is invalid the middleware fails closed.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (
            request.path.startswith(ADMIN_PATH_PREFIX)
            and not settings.DEBUG
            and getattr(settings, "ADMIN_ALLOWED_NETWORKS", [])
        ):
            networks = _allowed_networks()
            client = _client_address(request)
            if client is None or not any(client in network for network in networks):
                logger.warning(
                    "Blocked admin request from %s",
                    request.META.get("REMOTE_ADDR", "unknown"),
                )
                return HttpResponseForbidden("Admin access is restricted.")

        return self.get_response(request)


class LegacyEndpointDeprecationMiddleware:
    """Mark legacy API aliases with Deprecation/Sunset headers and log hits.

    This is the observation phase of the deprecation: aliases keep working
    while their usage is logged, so they can be deleted once traffic is zero.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if any(pattern.match(request.path_info) for pattern in LEGACY_API_PATTERNS):
            user = getattr(request, "user", None)
            user_id = user.pk if user is not None and user.is_authenticated else "anonymous"
            logger.warning("Deprecated API alias used: %s user=%s", request.path_info, user_id)
            response["Deprecation"] = "true"
            response["Sunset"] = settings.LEGACY_API_SUNSET
        return response
