from django.core.management.base import BaseCommand
from apps.payments.models import Payment, WebhookEvent
from apps.payments.services import verify, process_event


class Command(BaseCommand):
    help = "Reconcile pending payments and retry retained webhooks."

    def handle(self, **options):
        for payment in Payment.objects.filter(status="PENDING")[:100]:
            try:
                verify(payment.reference)
            except Exception:
                self.stderr.write(
                    "A payment remains pending; retry after checking the provider."
                )
        for event in WebhookEvent.objects.filter(processed=False)[:100]:
            try:
                process_event(event)
            except Exception:
                self.stderr.write("A webhook remains queued for retry.")
