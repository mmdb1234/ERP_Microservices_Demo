# payment-service/app/consumer.py
import logging
import random
import time

logger = logging.getLogger("erp.payment.consumer")


def handle_payment_request(body: dict) -> bool:
    action = body.get("action")
    workflow_id = body.get("workflow_id", "")
    logger.info("Payment request: action=%s workflow=%s", action, workflow_id)

    if action == "charge":
        time.sleep(1)
        success = random.random() > 0.15
        if success:
            logger.info("Payment approved for workflow %s", workflow_id)
            return True
        else:
            logger.warning("Payment declined for workflow %s", workflow_id)
            return False

    elif action == "refund":
        time.sleep(0.5)
        logger.info("Refund processed for workflow %s", workflow_id)
        return True

    return False
