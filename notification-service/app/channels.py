import logging
import time
import uuid
from datetime import datetime, timezone

from .config import (
    EMAIL_ENABLED,
    SMS_ENABLED,
    PUSH_ENABLED,
    IN_APP_ENABLED,
)

logger = logging.getLogger("erp.notification.channels")

DELIVERED = "delivered"
FAILED = "failed"
PENDING = "pending"


class NotificationChannel:
    def __init__(self, name: str, enabled: bool):
        self.name = name
        self.enabled = enabled
        self.delivered_count = 0
        self.failed_count = 0

    def send(self, user_id: str, title: str, message: str, priority: str) -> bool:
        if not self.enabled:
            logger.info(
                "Channel %s is disabled, skipping for user %s",
                self.name,
                user_id,
            )
            return False
        try:
            self._dispatch(user_id, title, message, priority)
            self.delivered_count += 1
            logger.info(
                "Notification sent via %s to user %s",
                self.name,
                user_id,
            )
            return True
        except Exception as e:
            self.failed_count += 1
            logger.error(
                "Failed to send via %s to user %s: %s",
                self.name,
                user_id,
                e,
            )
            return False

    def _dispatch(self, user_id: str, title: str, message: str, priority: str) -> None:
        time.sleep(0.01)
        logger.info(
            "[%s] user=%s title=%s priority=%s",
            self.name,
            user_id,
            title,
            priority,
        )


class EmailChannel(NotificationChannel):
    def __init__(self):
        super().__init__("email", EMAIL_ENABLED)


class SMSChannel(NotificationChannel):
    def __init__(self):
        super().__init__("sms", SMS_ENABLED)


class PushChannel(NotificationChannel):
    def __init__(self):
        super().__init__("push", PUSH_ENABLED)


class InAppChannel(NotificationChannel):
    def __init__(self):
        super().__init__("in_app", IN_APP_ENABLED)


class NotificationDispatcher:
    def __init__(self):
        self.channels = {
            "email": EmailChannel(),
            "sms": SMSChannel(),
            "push": PushChannel(),
            "in_app": InAppChannel(),
        }

    def dispatch(self, event: dict) -> dict:
        channel_name = event.get("channel", "in_app")
        channel = self.channels.get(channel_name)
        if not channel:
            return {
                "success": False,
                "notification_id": event.get("notification_id", ""),
                "message": f"Unknown channel: {channel_name}",
            }

        success = channel.send(
            user_id=event.get("user_id", ""),
            title=event.get("title", ""),
            message=event.get("message", ""),
            priority=event.get("priority", "normal"),
        )

        return {
            "success": success,
            "notification_id": event.get("notification_id", ""),
            "channel": channel_name,
            "message": "sent" if success else "failed",
        }

    def get_stats(self) -> dict:
        return {
            name: {
                "delivered": ch.delivered_count,
                "failed": ch.failed_count,
                "enabled": ch.enabled,
            }
            for name, ch in self.channels.items()
        }


dispatcher = NotificationDispatcher()