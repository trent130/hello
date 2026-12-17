import hashlib

from django.core.exceptions import ImproperlyConfigured
from rest_framework.settings import api_settings
from rest_framework.throttling import SimpleRateThrottle


class LoginEmailRateThrottle(SimpleRateThrottle):
    """Per-account login throttle, keyed by the submitted e-mail address.

    The per-IP ``login`` throttle cannot bound guessing against one account
    from many addresses; this bucket follows the account instead. The address
    is hashed into the cache key so the cache does not store raw e-mails.
    """

    scope = "login_email"

    def get_rate(self):
        # Read at request time so setting overrides and reloads are honoured.
        try:
            return api_settings.DEFAULT_THROTTLE_RATES[self.scope]
        except KeyError as exc:
            raise ImproperlyConfigured(
                f"No default throttle rate set for '{self.scope}' scope"
            ) from exc

    def get_cache_key(self, request, view):
        data = request.data
        email = data.get("email") if hasattr(data, "get") else None
        if not isinstance(email, str) or not email.strip():
            # The serializer rejects a missing or malformed address; there is
            # no account bucket to protect.
            return None
        ident = hashlib.sha256(email.strip().lower().encode()).hexdigest()
        return self.cache_format % {"scope": self.scope, "ident": ident}
