import time
import uuid

from .producer import MessageProducer


class NotificationProducer(MessageProducer):
    """Producer helper for sending notification events to the notification queue."""

    DEFAULT_QUEUE = "notification_events"

    def __init__(self, service_name: str = ""):
        super().__init__(service_name or "notifier")

    def send_notification(
        self,
        user_id: str,
        title: str,
        message: str,
        channel: str = "in_app",
        priority: str = "normal",
        source_service: str = "",
        correlation_id: str = "",
    ) -> str:
        notification_id = str(uuid.uuid4())
        body = {
            "notification_id": notification_id,
            "user_id": user_id,
            "title": title,
            "message": message,
            "channel": channel,
            "priority": priority,
            "source_service": source_service or self.service_name,
            "correlation_id": correlation_id,
            "timestamp": time.time(),
        }
        return self.publish(
            queue=self.DEFAULT_QUEUE,
            body=body,
            action="notification",
            correlation_id=correlation_id or notification_id,
        )

    def send_batch_notifications(
        self,
        notifications: list[dict],
    ) -> list[str]:
        ids = []
        for n in notifications:
            cid = self.send_notification(
                user_id=n.get("user_id", ""),
                title=n.get("title", ""),
                message=n.get("message", ""),
                channel=n.get("channel", "in_app"),
                priority=n.get("priority", "normal"),
                source_service=n.get("source_service", ""),
                correlation_id=n.get("correlation_id", ""),
            )
            ids.append(cid)
        return ids