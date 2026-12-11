import logging
from functools import partial

from django.conf import settings
from django.db import transaction
from fcm_django.models import FCMDevice
from firebase_admin import messaging

logger = logging.getLogger(__name__)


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
