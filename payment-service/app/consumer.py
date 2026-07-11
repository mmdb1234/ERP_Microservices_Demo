# payment-service/app/consumer.py
import random
import time


def handle_payment_request(msg: dict) -> dict | None:
    action = msg.get("action")
    workflow_id = msg.get("workflow_id")
    correlation_id = msg.get("correlation_id", "unknown")

    print(f"[PaymentConsumer] Received: action={action}, workflow={workflow_id}")

    if action == "charge":
        time.sleep(1)
        success = random.random() > 0.15
        if success:
            txn_id = f"txn_{int(time.time())}_{random.randint(100, 999)}"
            return {
                "success": True,
                "action": action,
                "workflow_id": workflow_id,
                "correlation_id": correlation_id,
                "transaction_id": txn_id,
                "amount": msg.get("amount"),
                "message": "Payment processed successfully",
            }
        else:
            return {
                "success": False,
                "action": action,
                "workflow_id": workflow_id,
                "correlation_id": correlation_id,
                "error": "Payment failed: insufficient funds",
            }

    elif action == "refund":
        time.sleep(0.5)
        return {
            "success": True,
            "action": action,
            "workflow_id": workflow_id,
            "correlation_id": correlation_id,
            "amount": msg.get("amount"),
            "message": "Payment refunded successfully",
        }

    return None
