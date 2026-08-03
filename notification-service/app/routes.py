import logging
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .channels import dispatcher

logger = logging.getLogger("erp.notification.routes")

router = APIRouter(prefix="/notifications", tags=["notifications"])
security = HTTPBearer(auto_error=False)


class SendNotificationRequest(BaseModel):
    user_id: str
    title: str
    message: str
    channel: str = "in_app"
    priority: str = "normal"
    source_service: str = "api"
    correlation_id: str = ""


class SendNotificationResponse(BaseModel):
    success: bool
    notification_id: str
    message: str


class NotificationStatusResponse(BaseModel):
    notification_id: str
    status: str
    delivered_at: str = ""
    channel: str = ""


class NotificationListResponse(BaseModel):
    notifications: list[dict]
    total: int


@router.post("", response_model=SendNotificationResponse, status_code=201)
def send_notification(request: SendNotificationRequest):
    notification_id = request.notification_id or str(uuid.uuid4())
    event = {
        "notification_id": notification_id,
        "user_id": request.user_id,
        "title": request.title,
        "message": request.message,
        "channel": request.channel,
        "priority": request.priority,
        "source_service": request.source_service,
        "correlation_id": request.correlation_id,
        "received_at": time.time(),
    }

    result = dispatcher.dispatch(event)
    return SendNotificationResponse(
        success=result.get("success", False),
        notification_id=notification_id,
        message=result.get("message", ""),
    )


@router.get("/{notification_id}", response_model=NotificationStatusResponse)
def get_status(notification_id: str):
    from .grpc_server import _STORE

    info = _STORE.get(notification_id)
    if not info:
        raise HTTPException(status_code=404, detail="Notification not found")
    return NotificationStatusResponse(
        notification_id=info["notification_id"],
        status=info["status"],
        delivered_at=info.get("delivered_at", ""),
        channel=info.get("channel", ""),
    )


@router.get("", response_model=NotificationListResponse)
def list_notifications(user_id: str = "", limit: int = 20, offset: int = 0):
    from .grpc_server import _STORE

    notifications = []
    for info in reversed(_STORE.values()):
        if user_id and info.get("channel", "") == "in_app":
            pass
        notifications.append(info)
    total = len(notifications)
    return NotificationListResponse(
        notifications=notifications[offset : offset + limit],
        total=total,
    )


@router.get("/stats")
def stats():
    return dispatcher.get_stats()