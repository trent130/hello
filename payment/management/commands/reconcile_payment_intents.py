from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from payment.models import PaymentIntent
from payment.services import PaymentGatewayError, get_payment_gateway, record_successful_payment


class Command(BaseCommand):
    help = (
        "Expire stale payment intents and reconcile unresolved ones with M-Pesa. "
        "Run it from cron (for example every five minutes)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--limit",
            type=int,
            default=100,
            help="Maximum number of intents to query against M-Pesa in one run.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would be processed without writing anything.",
        )

    def handle(self, *args, **options):
        now = timezone.now()
        dry_run = options["dry_run"]

        stale = PaymentIntent.objects.filter(
            status__in=("pending", "processing"),
            callback_expires_at__lte=now,
        )
        if dry_run:
            self.stdout.write(f"Would expire {stale.count()} stale payment intent(s).")
        else:
            expired = stale.update(
                status="failed",
                failure_reason="Payment attempt expired.",
                updated_at=now,
            )
            self.stdout.write(f"Expired {expired} stale payment intent(s).")

        if settings.PAYMENT_PROVIDER != "mpesa":
            self.stdout.write("Payment provider is disabled; skipping M-Pesa reconciliation.")
            return

        # Processing intents plus intents that received a successful callback
        # while the provider was unavailable (recorded for reconciliation).
        candidates = (
            PaymentIntent.objects.filter(
                checkout_request_id__gt="",
                payment__isnull=True,
            )
            .filter(Q(status="processing") | Q(status="failed", callback_payload__ResultCode="0"))
            .order_by("created_at")[: options["limit"]]
        )

        reconciled = 0
        for pk in list(candidates.values_list("pk", flat=True)):
            intent = PaymentIntent.objects.get(pk=pk)
            try:
                confirmed = get_payment_gateway().confirm(intent)
            except PaymentGatewayError as exc:
                self.stderr.write(f"{pk}: confirmation uncertain: {exc}")
                continue

            if not confirmed:
                if intent.callback_expires_at and intent.callback_expires_at <= now:
                    PaymentIntent.objects.filter(pk=pk, status="processing").update(
                        status="failed",
                        failure_reason="M-Pesa did not confirm the payment.",
                        updated_at=now,
                    )
                continue

            if dry_run:
                self.stdout.write(f"Would reconcile payment intent {pk}.")
                reconciled += 1
                continue

            with transaction.atomic():
                locked = PaymentIntent.objects.select_for_update().get(pk=pk)
                if locked.status == "succeeded":
                    continue
                metadata = (locked.callback_payload or {}).get("CallbackMetadata", {})
                record_successful_payment(locked, metadata)
            reconciled += 1

        self.stdout.write(f"Reconciled {reconciled} payment intent(s).")
