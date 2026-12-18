from datetime import timedelta

from django.conf import settings


def csrf_token(client):
    client.get("/user/get_csrf_token/")
    return client.cookies[settings.CSRF_COOKIE_NAME].value


def login(client, email, password):
    return client.post(
        "/user/api/v1/auth/login/",
        {"email": email, "password": password},
        format="json",
        HTTP_X_CSRFTOKEN=csrf_token(client),
    )


class _FakeTimer:
    """Stand-in for ``SimpleRateThrottle.timer`` with a controllable clock."""

    def __init__(self, start):
        self.now = start

    def __call__(self):
        return self.now


class _FrozenTime:
    """Replacement for ``timezone.now`` whose value a test can advance."""

    def __init__(self, start):
        self.current = start

    def now(self):
        return self.current

    def advance(self, **delta):
        self.current += timedelta(**delta)
