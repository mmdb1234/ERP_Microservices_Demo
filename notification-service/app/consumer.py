import logging
import time

from core.messaging.base import MessageEnvelope

from .channels import dispatcher

logger = logging.getLogger("erp.notification.consumer")


def handle_notification_event(body: dict) -> bool:
    event_id = body.get("notification_id", "")
    user_id = body.get("user_id", "")
    title = body.get("title", "")
    message = body.get("message", "")
    channel = body.get("channel", "in_app")
    priority = body.get("priority", "normal")
    source_service = body.get("source_service", "unknown")

    logger.info(
        "Notification event: id=%s user=%s channel=%s source=%s",
        event_id,
        user_id,
        channel,
        source_service,
    )

    event = {
        "notification_id": event_id,
        "user_id": user_id,
        "title": title,
        "message": message,
        "channel": channel,
        "priority": priority,
        "source_service": source_service,
        "received_at": time.time(),
    }

    result = dispatcher.dispatch(event)
    return result.get("success", False)