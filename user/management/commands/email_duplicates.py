from collections import defaultdict

from django.core.management.base import BaseCommand

from user.models import CustomUser


class Command(BaseCommand):
    help = (
        "Report case-variant duplicate e-mails. With --normalize, lowercase only "
        "addresses that have no case-variant conflict; conflicts are never touched."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--normalize",
            action="store_true",
            help="Lowercase unambiguous e-mail addresses (dry run by default).",
        )

    def handle(self, *args, **options):
        users = list(CustomUser.objects.only("id", "email", "is_active").order_by("id"))
        groups = defaultdict(list)
        for user in users:
            groups[user.email.lower()].append(user)

        conflicts = {key: rows for key, rows in groups.items() if len(rows) > 1}
        variants = [
            user
            for user in users
            if user.email != user.email.lower() and user.email.lower() not in conflicts
        ]

        self.stdout.write(
            f"{len(users)} user(s), {len(conflicts)} case-variant conflict group(s), "
            f"{len(variants)} unambiguous non-lowercase address(es)."
        )
        for key, rows in sorted(conflicts.items()):
            detail = ", ".join(
                f"{user.id} ({user.email!r}{'' if user.is_active else ', inactive'})" for user in rows
            )
            self.stdout.write(self.style.WARNING(f"CONFLICT {key}: {detail}"))

        if not options["normalize"]:
            self.stdout.write(
                "Dry run: pass --normalize to lowercase unambiguous addresses. "
                "Conflict groups are never modified."
            )
            return

        for user in variants:
            previous = user.email
            user.email = user.email.lower()
            user.save(update_fields=["email"])
            self.stdout.write(f"normalized {user.id}: {previous!r} -> {user.email!r}")

        self.stdout.write(
            self.style.SUCCESS(
                f"Normalized {len(variants)} address(es); "
                f"{len(conflicts)} conflict group(s) need a human decision."
            )
        )
