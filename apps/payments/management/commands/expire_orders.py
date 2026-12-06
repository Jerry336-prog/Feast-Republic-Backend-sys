from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from apps.orders.models import Order


class Command(BaseCommand):
    help = "Close expired unpaid orders and release promotion reservations."

    def handle(self, **options):
        count = 0
        for ident in Order.objects.filter(
            status="AWAITING_PAYMENT", expires_at__lte=timezone.now()
        ).values_list("pk", flat=True):
            with transaction.atomic():
                order = Order.objects.select_for_update().get(pk=ident)
                if (
                    order.status == "AWAITING_PAYMENT"
                    and order.payment_status != "PAID"
                ):
                    order.status = "CANCELLED"
                    order.save(update_fields=["status", "updated_at"])
                    order.history.create(status="CANCELLED")
                    count += 1
        self.stdout.write(f"Closed {count} expired unpaid orders.")
