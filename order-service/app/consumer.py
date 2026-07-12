# order-service/app/consumer.py
import logging

from sqlalchemy.orm import Session

from .database import SessionLocal
from . import models

logger = logging.getLogger("erp.order.consumer")


def handle_order_request(body: dict) -> bool:
    action = body.get("action")
    workflow_id = body.get("workflow_id", "")

    logger.info("Order request: action=%s workflow=%s", action, workflow_id)

    db = SessionLocal()
    try:
        if action == "create":
            order_data = body.get("order_data", {})
            total = sum(
                item.get("total_price", 0)
                for item in order_data.get("items", [])
            )
            order = models.Order(
                customer_id=order_data.get("customer_id", ""),
                customer_name=order_data.get("customer_name", ""),
                items=order_data.get("items", []),
                total_amount=total,
                status="paid",
            )
            db.add(order)
            db.commit()
            db.refresh(order)
            logger.info("Order created: ORD-%d for workflow %s", order.id, workflow_id)
            return True

        elif action == "cancel":
            logger.info("Order cancelled for workflow %s", workflow_id)
            return True

    except Exception as e:
        logger.exception("Order handler error: %s", e)
        db.rollback()
        return False
    finally:
        db.close()

    return False
