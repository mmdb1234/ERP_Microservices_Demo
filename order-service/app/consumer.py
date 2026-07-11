# order-service/app/consumer.py
from sqlalchemy.orm import Session

from .database import SessionLocal
from . import models


def handle_order_request(msg: dict) -> dict | None:
    action = msg.get("action")
    workflow_id = msg.get("workflow_id")
    correlation_id = msg.get("correlation_id", "unknown")

    print(f"[OrderConsumer] Received: action={action}, workflow={workflow_id}")

    db = SessionLocal()
    try:
        if action == "create":
            order_data = msg.get("order_data", {})
            total = sum(item.get("total_price", 0) for item in order_data.get("items", []))
            order = models.Order(
                customer_id=order_data.get("customer_id"),
                customer_name=order_data.get("customer_name", ""),
                items=order_data.get("items", []),
                total_amount=total,
                status="paid",
            )
            db.add(order)
            db.commit()
            db.refresh(order)
            return {
                "success": True,
                "action": action,
                "workflow_id": workflow_id,
                "correlation_id": correlation_id,
                "order_id": f"ORD-{order.id}",
                "message": "Order created",
            }

        elif action == "cancel":
            order_data = msg.get("order_data", {})
            return {
                "success": True,
                "action": action,
                "workflow_id": workflow_id,
                "correlation_id": correlation_id,
                "message": "Order cancelled",
            }
    finally:
        db.close()

    return None
