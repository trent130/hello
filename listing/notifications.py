import logging
from functools import partial

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from fcm_django.models import FCMDevice
from firebase_admin import messaging

logger = logging.getLogger(__name__)


def sanitize_header_value(value):
    """Collapse whitespace (including CR/LF) so a stored title cannot break a header."""
    return " ".join(str(value).split())


def send_notification_email(subject, message, recipient_list):
    """Send a notification email and never raise.

    Runs from ``transaction.on_commit``: an email failure (for example a
    header rejected by the SMTP backend) must not turn an already committed
    write into an HTTP 500.
    """
    try:
        send_mail(
            subject=sanitize_header_value(subject),
            message=message,
            from_email=None,
            recipient_list=recipient_list,
            fail_silently=True,
        )
    except Exception:
        logger.exception("Could not send notification email to %s", recipient_list)


def queue_notification_email(subject, message, recipient_list):
    """Send a notification email once the surrounding transaction commits."""
    transaction.on_commit(partial(send_notification_email, subject, message, recipient_list))


def send_push_notification(user, message, data=None):
    """Send an FCM push to every active device of ``user``.

    Returns the number of devices the message was dispatched to. Push delivery
    is disabled unless ``FCM_PUSH_ENABLED`` is set, and a delivery error is only
    logged: it must never break the business flow that triggered it.
    """
    if not getattr(settings, "FCM_PUSH_ENABLED", False):
        return 0

    devices = FCMDevice.objects.filter(user=user, active=True)
    sent = 0
    for device in devices:
        try:
            device.send_message(
                messaging.Message(
                    notification=messaging.Notification(title="Nyumba", body=message),
                    data={key: str(value) for key, value in (data or {}).items()},
                )
            )
            sent += 1
        except Exception:
            logger.exception("Could not send an FCM push to device %s", device.pk)
    return sent


def queue_push_notification(user, message, data=None):
    """Send the push once the surrounding transaction commits."""
    transaction.on_commit(partial(send_push_notification, user, message, data))
