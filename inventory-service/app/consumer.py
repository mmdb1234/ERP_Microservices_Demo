# inventory-service/app/consumer.py
from sqlalchemy.orm import Session

from .database import SessionLocal
from . import models


def handle_inventory_request(msg: dict) -> dict | None:
    action = msg.get("action")
    workflow_id = msg.get("workflow_id")
    correlation_id = msg.get("correlation_id", "unknown")

    print(f"[InventoryConsumer] Received: action={action}, workflow={workflow_id}")

    db = SessionLocal()
    try:
        if action == "reserve":
            items = msg.get("items", [])
            result = _reserve(db, items)
            if result["success"]:
                db.commit()
                return {
                    "success": True,
                    "action": action,
                    "workflow_id": workflow_id,
                    "correlation_id": correlation_id,
                    "reserved_items": [i.get("product_id") for i in items],
                    "message": "Inventory reserved",
                }
            db.rollback()
            return {
                "success": False,
                "action": action,
                "workflow_id": workflow_id,
                "correlation_id": correlation_id,
                "error": result["error"],
            }

        elif action == "release":
            items = msg.get("items", [])
            _release(db, items)
            db.commit()
            return {
                "success": True,
                "action": action,
                "workflow_id": workflow_id,
                "correlation_id": correlation_id,
                "message": "Inventory released",
            }
    finally:
        db.close()

    return None


def _reserve(db: Session, items: list[dict]) -> dict:
    for item in items:
        product = db.query(models.Product).filter(models.Product.sku == item.get("product_id")).first()
        if not product:
            return {"success": False, "error": f"Product {item.get('product_id')} not found"}
        if product.quantity < item.get("quantity", 0):
            return {"success": False, "error": f"Insufficient stock for {item.get('product_id')}"}

    for item in items:
        product = db.query(models.Product).filter(models.Product.sku == item.get("product_id")).first()
        product.quantity -= item.get("quantity", 0)

    return {"success": True}


def _release(db: Session, items: list[dict]):
    for item in items:
        product = db.query(models.Product).filter(models.Product.sku == item.get("product_id")).first()
        if product:
            product.quantity += item.get("quantity", 0)
