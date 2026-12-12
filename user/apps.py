from django.apps import AppConfig


class UserConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "user"

    def ready(self):
        # drf-spectacular only sees authentication extensions that were
        # imported before schema generation, so register the cookie scheme here.
        from . import schema  # noqa: F401
