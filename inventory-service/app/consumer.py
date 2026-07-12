# inventory-service/app/consumer.py
import logging

from core.messaging.base import RESPONSE_QUEUE, MessageEnvelope
from sqlalchemy.orm import Session

from .database import SessionLocal
from . import models

logger = logging.getLogger("erp.inventory.consumer")


def handle_inventory_request(body: dict) -> bool:
    action = body.get("action")
    workflow_id = body.get("workflow_id", "")
    correlation_id = body.get("correlation_id", "")

    logger.info("Inventory request: action=%s workflow=%s", action, workflow_id)

    db = SessionLocal()
    try:
        if action == "reserve":
            items = body.get("order_data", {}).get("items", [])
            result = _reserve(db, items)
            if not result.get("success"):
                logger.error("Reserve failed: %s", result.get("error"))
                return False
            db.commit()
            logger.info("Reserved items for workflow %s", workflow_id)
            return True

        elif action == "release":
            items = body.get("order_data", {}).get("items", [])
            _release(db, items)
            db.commit()
            logger.info("Released items for workflow %s", workflow_id)
            return True

    except Exception as e:
        logger.exception("Inventory handler error: %s", e)
        db.rollback()
        return False
    finally:
        db.close()

    return False


def _reserve(db: Session, items: list[dict]) -> dict:
    for item in items:
        sku = item.get("product_id")
        qty = item.get("quantity", 0)
        product = db.query(models.Product).filter(models.Product.sku == sku).first()
        if not product:
            return {"success": False, "error": f"Product {sku} not found"}
        if product.quantity < qty:
            return {"success": False, "error": f"Insufficient stock for {sku}"}

    for item in items:
        product = db.query(models.Product).filter(models.Product.sku == item["product_id"]).first()
        product.quantity -= item.get("quantity", 0)

    return {"success": True}


def _release(db: Session, items: list[dict]):
    for item in items:
        product = db.query(models.Product).filter(models.Product.sku == item.get("product_id")).first()
        if product:
            product.quantity += item.get("quantity", 0)
