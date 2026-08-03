import logging
from concurrent import futures

import grpc

from .rpc.notification_pb2 import (
    SendNotificationResponse,
    GetNotificationStatusResponse,
    ListNotificationsResponse,
    NotificationInfo,
)
from .rpc.notification_pb2_grpc import (
    NotificationServiceServicer,
    add_NotificationServiceServicer_to_server,
)
from .channels import dispatcher

logger = logging.getLogger("erp.notification.grpc")

_STORE = {}


class NotificationServicer(NotificationServiceServicer):
    def SendNotification(self, request, context):
        event = {
            "notification_id": request.notification_id or str(
                __import__("uuid").uuid4()
            ),
            "user_id": request.user_id,
            "title": request.title,
            "message": request.message,
            "channel": request.channel or "in_app",
            "priority": request.priority or "normal",
            "source_service": request.source_service or "grpc",
            "correlation_id": request.correlation_id,
            "received_at": __import__("time").time(),
        }

        result = dispatcher.dispatch(event)
        notification_id = event["notification_id"]

        if result.get("success"):
            _STORE[notification_id] = {
                "notification_id": notification_id,
                "status": "delivered",
                "delivered_at": str(event["received_at"]),
                "channel": event["channel"],
            }

        return SendNotificationResponse(
            success=result.get("success", False),
            notification_id=notification_id,
            message=result.get("message", ""),
        )

    def GetNotificationStatus(self, request, context):
        notification_id = request.notification_id
        info = _STORE.get(notification_id)
        if not info:
            return GetNotificationStatusResponse(
                notification_id=notification_id,
                status="not_found",
            )
        return GetNotificationStatusResponse(
            notification_id=info["notification_id"],
            status=info["status"],
            delivered_at=info.get("delivered_at", ""),
            channel=info.get("channel", ""),
        )

    def ListNotifications(self, request, context):
        notifications = []
        for info in reversed(_STORE.values()):
            notifications.append(NotificationInfo(
                notification_id=info["notification_id"],
                title="",
                message="",
                channel=info.get("channel", ""),
                status=info.get("status", ""),
                created_at=info.get("delivered_at", ""),
                read=False,
            ))
        start = request.offset
        end = start + request.limit
        return ListNotificationsResponse(
            notifications=notifications[start:end],
            total=len(notifications),
        )


def start_grpc_server():
    from .config import GRPC_HOST, GRPC_PORT

    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=10),
        options=[
            ("grpc.max_send_message_length", 10 * 1024 * 1024),
            ("grpc.max_receive_message_length", 10 * 1024 * 1024),
        ],
    )
    add_NotificationServiceServicer_to_server(NotificationServicer(), server)
    server.add_insecure_port(f"{GRPC_HOST}:{GRPC_PORT}")
    server.start()
    logger.info("gRPC Notification server started on %s:%d", GRPC_HOST, GRPC_PORT)
    return server