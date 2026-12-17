import hashlib
import time
from datetime import datetime, UTC

from django.conf import settings
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.middleware.csrf import CsrfViewMiddleware
from django.utils import timezone
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken
from rest_framework_simplejwt.utils import datetime_from_epoch
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework.permissions import SAFE_METHODS

ACCESS_DENYLIST_CACHE_PREFIX = "auth:access-denylist:"
REFRESH_CLAIM_CACHE_PREFIX = "auth:refresh-claim:"
# Signed epoch-seconds timestamp of the login that started this session.
# Rotation keeps it, so it anchors the absolute refresh lifetime.
LOGIN_AT_CLAIM = "login_at"


def denylist_access_token(raw_token):
    """Revoke an access token until its own expiry (used by logout).

    The jti is written to the database (durable across cache flushes) and to
    the cache as a fast path.
    """
    try:
        token = AccessToken(raw_token)
    except TokenError:
        return
    expires_at = datetime.fromtimestamp(token["exp"], tz=UTC)
    ttl = int((expires_at - timezone.now()).total_seconds())
    if ttl <= 0:
        return

    from .models import RevokedAccessToken

    RevokedAccessToken.objects.update_or_create(
        jti=token["jti"], defaults={"expires_at": expires_at}
    )
    RevokedAccessToken.objects.filter(expires_at__lte=timezone.now()).delete()
    cache.set(f"{ACCESS_DENYLIST_CACHE_PREFIX}{token['jti']}", True, timeout=ttl)


def is_access_token_denylisted(token):
    key = f"{ACCESS_DENYLIST_CACHE_PREFIX}{token['jti']}"
    if cache.get(key):
        return True

    from .models import RevokedAccessToken

    if not RevokedAccessToken.objects.filter(jti=token["jti"]).exists():
        return False
    ttl = int(token["exp"] - time.time())
    if ttl > 0:
        cache.set(key, True, timeout=ttl)
    return True


def check_absolute_refresh_lifetime(refresh):
    """Reject a refresh token older than the absolute session lifetime.

    The age is counted from the signed login claim (see ``LOGIN_AT_CLAIM``),
    which rotation preserves, so refreshing within the sliding window cannot
    extend a session past the cap. A token issued before the claim existed is
    anchored at its signed ``iat`` instead.
    """
    lifetime = settings.AUTH_REFRESH_ABSOLUTE_LIFETIME
    if not lifetime:
        return
    login_at = refresh.payload.get(LOGIN_AT_CLAIM, refresh.payload.get("iat"))
    if login_at is None:
        return
    try:
        age = refresh.current_time.timestamp() - float(login_at)
    except (TypeError, ValueError) as exc:
        raise TokenError("Refresh token has expired") from exc
    if age >= lifetime.total_seconds():
        raise TokenError("Refresh token has expired")


def claim_refresh_token(raw_token):
    """Atomically claim a refresh token for rotation.

    Returns the verified token to rotate for the request that wins the claim;
    every concurrent request holding the same token gets ``TokenError``, so at
    most one can rotate it.

    The cache entry (keyed by a hash of the presented token, so a forged token
    cannot block a real one) serialises the common case: one process, or
    workers sharing Redis. The unique ``BlacklistedToken`` row is the durable
    arbiter when the cache is per-process or was flushed, and
    ``select_for_update`` serialises that claim on PostgreSQL. SQLite ignores
    ``select_for_update``, which is why the unique row - not the lock - decides.
    """
    from rest_framework_simplejwt.token_blacklist.models import (
        BlacklistedToken,
        OutstandingToken,
    )

    # Read only the expiry before touching the database: losers must not even
    # open a read transaction while the winner rotates.
    unverified = RefreshToken(raw_token, verify=False)
    try:
        ttl = max(int(unverified.payload["exp"] - time.time()), 1)
    except (KeyError, TypeError, ValueError):
        # The verified decode below rejects malformed claims; a short claim
        # here only affects this unusable token.
        ttl = 60
    claim_key = (
        f"{REFRESH_CLAIM_CACHE_PREFIX}{hashlib.sha256(raw_token.encode()).hexdigest()}"
    )
    if not cache.add(claim_key, True, timeout=ttl):
        raise TokenError("Token is blacklisted")

    refresh = RefreshToken(raw_token)  # verifies signature, expiry and blacklist
    check_absolute_refresh_lifetime(refresh)
    if LOGIN_AT_CLAIM not in refresh:
        # Legacy token: anchor the cap at its signed issue time so rotation
        # cannot slide it forward.
        refresh[LOGIN_AT_CLAIM] = refresh["iat"]
    jti = refresh[api_settings.JTI_CLAIM]

    try:
        with transaction.atomic():
            outstanding, _ = OutstandingToken.objects.get_or_create(
                jti=jti,
                defaults={
                    "user_id": refresh.payload.get(api_settings.USER_ID_CLAIM),
                    "created_at": refresh.current_time,
                    "token": str(refresh),
                    "expires_at": datetime_from_epoch(refresh["exp"]),
                },
            )
            # PostgreSQL-only row lock; on SQLite the unique row below decides.
            OutstandingToken.objects.select_for_update().filter(pk=outstanding.pk).first()
            _, created = BlacklistedToken.objects.get_or_create(token=outstanding)
            if not created:
                raise TokenError("Token is blacklisted")
    except IntegrityError as exc:
        raise TokenError("Token is blacklisted") from exc

    return str(refresh)


def revoke_refresh_tokens(user):
    """Blacklist every outstanding refresh token for ``user`` (all sessions).

    Access tokens are stateless and not tracked, so they stay valid until
    their short lifetime expires; refresh tokens are what keep a session alive.
    """
    from rest_framework_simplejwt.token_blacklist.models import (
        BlacklistedToken,
        OutstandingToken,
    )

    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)


class CookieJWTAuthentication(JWTAuthentication):
    """Accept the standard Bearer token and the browser auth cookie."""

    def authenticate(self, request):
        header = self.get_header(request)
        if header is not None:
            result = super().authenticate(request)
            if result is not None and is_access_token_denylisted(result[1]):
                # An explicit credential must fail closed: returning None
                # would let the plain JWTAuthentication class in the chain
                # accept the same revoked token.
                raise AuthenticationFailed("Token has been revoked.")
            return result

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
