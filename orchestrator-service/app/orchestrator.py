# orchestrator-service/app/orchestrator.py
import json
import threading
import time
import uuid
from datetime import datetime

from .messaging import MessagePublisher, ResponseConsumer

WORKFLOWS: dict[str, dict] = {}
_lock = threading.Lock()

SERVICE_QUEUES = {
    "reserve_inventory": "inventory_requests",
    "process_payment": "payment_requests",
    "create_order": "order_requests",
    "update_commerce": "commerce_requests",
}

COMPENSATION_QUEUES = {
    "reserve_inventory": "inventory_requests",
    "process_payment": "payment_requests",
    "create_order": "order_requests",
    "update_commerce": "commerce_requests",
}


def _new_workflow(order_data: dict) -> str:
    workflow_id = f"wf_{int(time.time())}_{uuid.uuid4().hex[:6]}"
    with _lock:
        WORKFLOWS[workflow_id] = {
            "workflow_id": workflow_id,
            "status": "started",
            "order_data": order_data,
            "steps": [],
            "completed_steps": [],
            "failed_step": None,
            "error": None,
            "result": None,
            "created_at": datetime.utcnow().isoformat(),
        }
    return workflow_id


def _get_workflow(workflow_id: str) -> dict | None:
    with _lock:
        return WORKFLOWS.get(workflow_id)


def _update_workflow(workflow_id: str, **kwargs):
    with _lock:
        if workflow_id in WORKFLOWS:
            WORKFLOWS[workflow_id].update(kwargs)


publisher = MessagePublisher()
_response_events: dict[str, threading.Event] = {}
_response_data: dict[str, dict] = {}


def _on_response(msg: dict):
    correlation_id = msg.get("correlation_id")
    if correlation_id:
        _response_data[correlation_id] = msg
        event = _response_events.get(correlation_id)
        if event:
            event.set()


consumer = ResponseConsumer(callback=_on_response)
consumer.start()

publisher.connect()


def _send_and_wait(queue: str, message: dict, timeout: int = 30) -> dict | None:
    correlation_id = message.get("correlation_id", str(uuid.uuid4()))
    message["correlation_id"] = correlation_id
    event = threading.Event()
    _response_events[correlation_id] = event
    publisher.publish(queue, message)
    event.wait(timeout=timeout)
    _response_events.pop(correlation_id, None)
    return _response_data.pop(correlation_id, None)


def start_order_workflow(order_data: dict) -> dict:
    workflow_id = _new_workflow(order_data)
    wf = _get_workflow(workflow_id)

    steps = [
        ("reserve_inventory", _step_reserve_inventory),
        ("process_payment", _step_process_payment),
        ("create_order", _step_create_order),
        ("update_commerce", _step_update_commerce),
    ]

    try:
        for step_name, step_fn in steps:
            wf = _get_workflow(workflow_id)
            wf["current_step"] = step_name
            result = step_fn(workflow_id, order_data)
            if not result or not result.get("success"):
                raise Exception(result.get("error", f"{step_name} failed"))
            wf["completed_steps"].append(step_name)

        _update_workflow(workflow_id, status="completed", current_step=None)
    except Exception as e:
        _update_workflow(workflow_id, status="failed", error=str(e), failed_step=wf.get("current_step"))
        _compensate(workflow_id)

    return _get_workflow(workflow_id)


def _step_reserve_inventory(workflow_id: str, order_data: dict) -> dict | None:
    items = order_data.get("items", [])
    msg = {
        "action": "reserve",
        "workflow_id": workflow_id,
        "correlation_id": f"corr_reserve_{workflow_id}",
        "items": items,
        "order_data": order_data,
    }
    return _send_and_wait("inventory_requests", msg)


def _step_process_payment(workflow_id: str, order_data: dict) -> dict | None:
    msg = {
        "action": "charge",
        "workflow_id": workflow_id,
        "correlation_id": f"corr_payment_{workflow_id}",
        "customer_id": order_data.get("customer_id"),
        "amount": order_data.get("total_amount"),
        "payment_method": order_data.get("payment_method", "unknown"),
    }
    return _send_and_wait("payment_requests", msg)


def _step_create_order(workflow_id: str, order_data: dict) -> dict | None:
    msg = {
        "action": "create",
        "workflow_id": workflow_id,
        "correlation_id": f"corr_order_{workflow_id}",
        "order_data": order_data,
    }
    return _send_and_wait("order_requests", msg)


def _step_update_commerce(workflow_id: str, order_data: dict) -> dict | None:
    msg = {
        "action": "update_order",
        "workflow_id": workflow_id,
        "correlation_id": f"corr_commerce_{workflow_id}",
        "order_data": order_data,
    }
    return _send_and_wait("commerce_requests", msg)


def _compensate(workflow_id: str):
    wf = _get_workflow(workflow_id)
    if not wf:
        return

    completed = list(wf.get("completed_steps", []))
    for step_name in reversed(completed):
        _execute_compensation(step_name, workflow_id, wf.get("order_data", {}))

    _update_workflow(workflow_id, compensation_status="completed")


COMPENSATIONS = {
    "reserve_inventory": ("release", _compensate_release_inventory),
    "process_payment": ("refund", _compensate_refund_payment),
    "create_order": ("cancel", _compensate_cancel_order),
    "update_commerce": ("revert_order", _compensate_revert_commerce),
}


def _execute_compensation(step_name: str, workflow_id: str, order_data: dict):
    comp = COMPENSATIONS.get(step_name)
    if not comp:
        return
    action, fn = comp
    fn(workflow_id, order_data, action)


def _compensate_release_inventory(workflow_id: str, order_data: dict, action: str):
    items = order_data.get("items", [])
    msg = {
        "action": action,
        "workflow_id": workflow_id,
        "correlation_id": f"corr_release_{workflow_id}",
        "items": items,
    }
    publisher.publish("inventory_requests", msg)


def _compensate_refund_payment(workflow_id: str, order_data: dict, action: str):
    msg = {
        "action": action,
        "workflow_id": workflow_id,
        "correlation_id": f"corr_refund_{workflow_id}",
        "amount": order_data.get("total_amount"),
        "customer_id": order_data.get("customer_id"),
    }
    publisher.publish("payment_requests", msg)


def _compensate_cancel_order(workflow_id: str, order_data: dict, action: str):
    msg = {
        "action": action,
        "workflow_id": workflow_id,
        "correlation_id": f"corr_cancel_{workflow_id}",
        "order_data": order_data,
    }
    publisher.publish("order_requests", msg)


def _compensate_revert_commerce(workflow_id: str, order_data: dict, action: str):
    msg = {
        "action": action,
        "workflow_id": workflow_id,
        "correlation_id": f"corr_revert_{workflow_id}",
        "order_data": order_data,
    }
    publisher.publish("commerce_requests", msg)
