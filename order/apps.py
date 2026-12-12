from django.apps import AppConfig


class OrderConfig(AppConfig):
    """Retired commerce app, kept only so its migrations can run.

    The models are gone (see the final migration); this app stays installed
    until every database has applied the table drops.
    """

    default_auto_field = "django.db.models.BigAutoField"
    name = "order"
