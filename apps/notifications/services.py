import logging
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from .models import EmailOutbox

logger = logging.getLogger("feast")


def queue_email(recipient, subject, body):
    if not recipient:
        return
    message = EmailOutbox.objects.create(
        recipient=recipient, subject=subject, body=body
    )
    transaction.on_commit(lambda: deliver(message.pk))


def deliver(ident):
    try:
        with transaction.atomic():
            message = EmailOutbox.objects.select_for_update().get(pk=ident)
            if message.sent_at:
                return
            message.attempts += 1
            send_mail(
                message.subject,
                message.body,
                settings.DEFAULT_FROM_EMAIL,
                [message.recipient],
                fail_silently=False,
            )
            message.sent_at = timezone.now()
            message.save()
    except Exception:
        EmailOutbox.objects.filter(pk=ident).update(attempts=models_f_increment())
        logger.warning("Transactional email retained for retry.")


def models_f_increment():
    from django.db.models import F

    return F("attempts") + 1
