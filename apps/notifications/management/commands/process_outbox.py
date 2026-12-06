from django.core.management.base import BaseCommand
from apps.notifications.models import EmailOutbox
from apps.notifications.services import deliver


class Command(BaseCommand):
    help = "Retry queued transactional emails (use a scheduler in production)."

    def handle(self, **options):
        ids = list(
            EmailOutbox.objects.filter(sent_at=None, attempts__lt=10).values_list(
                "pk", flat=True
            )[:100]
        )
        for ident in ids:
            deliver(ident)
        self.stdout.write(f"Processed {len(ids)} queued messages.")
