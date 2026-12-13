import time

from django.conf import settings
from django.core.cache import cache
from django.middleware.csrf import CsrfViewMiddleware
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.tokens import AccessToken
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS

ACCESS_DENYLIST_CACHE_PREFIX = "auth:access-denylist:"


def denylist_access_token(raw_token):
    """Revoke an access token until its own expiry (used by logout)."""
    try:
        token = AccessToken(raw_token)
    except TokenError:
        return
    ttl = int(token["exp"] - time.time())
    if ttl > 0:
        cache.set(f"{ACCESS_DENYLIST_CACHE_PREFIX}{token['jti']}", True, timeout=ttl)


def is_access_token_denylisted(token):
    return bool(cache.get(f"{ACCESS_DENYLIST_CACHE_PREFIX}{token['jti']}"))


class CookieJWTAuthentication(JWTAuthentication):
    """Accept the standard Bearer token and the browser auth cookie."""

    def authenticate(self, request):
        header = self.get_header(request)
        if header is not None:
            return super().authenticate(request)

        raw_token = request.COOKIES.get(settings.AUTH_ACCESS_COOKIE)
        if not raw_token:
            return None

        try:
            validated_token = self.get_validated_token(raw_token)
        except InvalidToken:
            # A stale, corrupt or attacker-planted cookie must not turn every
            # request into a 401: treat it as anonymous. Protected views still
            # reject the request through their permissions.
            return None

        if is_access_token_denylisted(validated_token):
            return None

        if request.method not in SAFE_METHODS:
            enforce_csrf(request)

        return self.get_user(validated_token), validated_token


def _csrf_check_target(request):
    """Dummy view so the middleware's public ``process_view`` hook can run."""


def enforce_csrf(request):
    """Run Django's supported CSRF checks for a cookie-authenticated request.

    ``CsrfViewMiddleware.process_view`` is the public hook Django itself uses
    for views; running it against a dummy view checks the token *and* the
    Origin/Referer headers without relying on the private ``_check_token``.
    """
    middleware = CsrfViewMiddleware(lambda _request: None)
    response = middleware.process_view(request, _csrf_check_target, (), {})
    if response is not None:
        raise PermissionDenied("CSRF validation failed.")
