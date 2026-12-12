import ipaddress
import logging

from django.conf import settings
from django.http import HttpResponseForbidden

logger = logging.getLogger(__name__)

ADMIN_PATH_PREFIX = "/admin/"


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
