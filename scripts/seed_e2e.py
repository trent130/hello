#!/usr/bin/env python
"""Create deterministic fixture data for the Playwright smoke suite.

The script is standalone (no management command) and expects an already
migrated, throwaway database:

    DB_NAME=/tmp/opencode/e2e.sqlite3 \\
        .venv/bin/python scripts/seed_e2e.py

It never runs migrations and refuses to touch the repository's development
database. Re-running is idempotent: users and properties are keyed by their
fixed email/title, and the seeker's favorites are reset so the save-property
smoke test starts from a known state every run.
"""

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "main.settings")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.db import OperationalError, transaction  # noqa: E402
from django.utils import timezone  # noqa: E402

from listing.models import Favorite, Property  # noqa: E402
from user.models import ProviderApplication  # noqa: E402

SEEKER_EMAIL = "seeker@e2e.nyumba.test"
SEEKER_USERNAME = "e2e_seeker"
SEEKER_PASSWORD = "E2eSeeker!2345"

PROVIDER_EMAIL = "provider@e2e.nyumba.test"
PROVIDER_USERNAME = "e2e_provider"
PROVIDER_PASSWORD = "E2eProvider!2345"

PROPERTIES = (
    {
        "title": "E2E Kilimani Apartment",
        "description": "A two-bedroom apartment in Kilimani used by the e2e smoke tests.",
        "city": "Nairobi",
        "county": "Nairobi",
        "neighborhood": "Kilimani",
        "address": "12 Argwings Kodhek Road",
        "price": "8500000.00",
        "currency": "KES",
        "listing_type": "sale",
        "property_type": "apartment",
        "bedrooms": 2,
        "bathrooms": "1.5",
        "area_sqm": "96.00",
    },
    {
        "title": "E2E Karen Townhouse",
        "description": "A three-bedroom townhouse in Karen used by the e2e smoke tests.",
        "city": "Nairobi",
        "county": "Nairobi",
        "neighborhood": "Karen",
        "address": "48 Ngong Road",
        "price": "180000.00",
        "currency": "KES",
        "listing_type": "rent",
        "property_type": "townhouse",
        "bedrooms": 3,
        "bathrooms": "2.0",
        "area_sqm": "180.00",
    },
)


def guard_database() -> str:
    db_name = str(settings.DATABASES["default"]["NAME"])
    development_db = (Path(settings.BASE_DIR) / "db.sqlite3").resolve()
    try:
        same_file = Path(db_name).resolve() == development_db
    except OSError:  # Non-file databases (PostgreSQL) have a plain name.
        same_file = False
    if same_file:
        sys.exit(
            "Refusing to seed the development database "
            f"({db_name}). Set DB_NAME to a throwaway database, e.g. "
            "DB_NAME=/tmp/opencode/e2e.sqlite3."
        )
    return db_name


def main() -> None:
    db_name = guard_database()

    try:
        with transaction.atomic():
            User = get_user_model()
            seeker, _ = User.objects.update_or_create(
                email=SEEKER_EMAIL,
                defaults={
                    "username": SEEKER_USERNAME,
                    "first_name": "E2E",
                    "last_name": "Seeker",
                    "user_type": "customer",
                },
            )
            seeker.set_password(SEEKER_PASSWORD)
            seeker.save()

            provider, _ = User.objects.update_or_create(
                email=PROVIDER_EMAIL,
                defaults={
                    "username": PROVIDER_USERNAME,
                    "first_name": "E2E",
                    "last_name": "Provider",
                    "user_type": "agent",
                    "provider_status": "approved",
                },
            )
            provider.set_password(PROVIDER_PASSWORD)
            provider.save()

            ProviderApplication.objects.update_or_create(
                user=provider,
                defaults={
                    "requested_type": "agent",
                    "organization_name": "E2E Realty",
                    "status": "approved",
                    "reviewed_at": timezone.now(),
                },
            )

            properties = []
            for data in PROPERTIES:
                title = data["title"]
                property_instance, _ = Property.objects.update_or_create(
                    created_by=provider,
                    title=title,
                    defaults={
                        **data,
                        "status": "available",
                        "moderation_status": "published",
                    },
                )
                properties.append(property_instance)

            # Deterministic starting point for the favorite-toggle smoke test.
            Favorite.objects.filter(user=seeker).delete()
    except OperationalError as error:
        sys.exit(f"Database is not migrated ({error}). Run manage.py migrate first.")

    print("E2E fixtures ready")
    print(f"  database: {db_name}")
    print(f"  seeker:   {SEEKER_EMAIL} / {SEEKER_PASSWORD}")
    print(f"  provider: {PROVIDER_EMAIL} / {PROVIDER_PASSWORD}")
    for property_instance in properties:
        print(f"  property: {property_instance.title} -> /properties/{property_instance.slug}")


if __name__ == "__main__":
    main()
