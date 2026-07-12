# core/saga/orchestrator.py
"""Saga orchestrator — coordinates distributed transactions with compensation."""

import asyncio
import logging
import os
import threading
import time
from typing import Dict, Optional

from ..messaging.base import RESPONSE_QUEUE, MessageEnvelope, exponential_backoff
from ..messaging.consumer import MessageConsumer, ConsumerConfig
from ..messaging.metrics import registry, track_message
from ..messaging.producer import MessageProducer
from .compensation import CompensationManager
from .workflow import Workflow, WorkflowStatus, WorkflowStep, store

logger = logging.getLogger("erp.saga.orchestrator")

ORCHESTRATOR_TIMEOUT = int(os.getenv("ORCHESTRATOR_STEP_TIMEOUT", "30"))

STEPS = [
    ("reserve_inventory", "inventory_requests", "reserve", "release"),
    ("process_payment", "payment_requests", "charge", "refund"),
    ("create_order", "order_requests", "create", "cancel"),
    ("update_commerce", "commerce_requests", "update_order", "revert_order"),
]


class SagaOrchestrator:
    """Orchestrates Saga workflows with timeout, compensation, and idempotency."""

    def __init__(self):
        self._producer = MessageProducer(service_name="orchestrator")
        self._compensation = CompensationManager(self._producer)
        self._pending_workflows: Dict[str, threading.Event] = {}
        self._workflow_results: Dict[str, dict] = {}
        self._lock = threading.Lock()

    def start_consumer(self) -> None:
        config = ConsumerConfig(
            queue=RESPONSE_QUEUE,
            handler=self._handle_response,
            max_workers=10,
        )
        consumer = MessageConsumer(config, service_name="orchestrator")
        threading.Thread(target=consumer.start, daemon=True).start()
        logger.info("Orchestrator consumer started on %s", RESPONSE_QUEUE)

    def _handle_response(self, body: dict) -> bool:
        workflow_id = body.get("workflow_id", "")
        if not workflow_id:
            return True

        with self._lock:
            self._workflow_results[workflow_id] = body
            event = self._pending_workflows.get(workflow_id)
            if event:
                event.set()

        return True

    def start_workflow(self, order_data: dict) -> Workflow:
        wf = Workflow(order_data=order_data)
        for name, queue, action, comp_action in STEPS:
            wf.add_step(name, queue, action, comp_action)
        wf.status = WorkflowStatus.RUNNING
        logger.info("Workflow started: %s", wf.workflow_id)
        self._run_workflow(wf)
        return wf

    def _run_workflow(self, wf: Workflow) -> None:
        try:
            while True:
                step = wf.next_step()
                if not step:
                    break

                self._execute_step(wf, step)
        except Exception as e:
            logger.error("Workflow %s failed: %s", wf.workflow_id, e, exc_info=True)
            wf.status = WorkflowStatus.FAILED
            wf.error = str(e)

    def _execute_step(self, wf: Workflow, step: WorkflowStep) -> None:
        start = time.time()
        event = threading.Event()
        cid = f"step_{step.name}_{wf.workflow_id}"

        with self._lock:
            self._pending_workflows[wf.workflow_id] = event

        msg = {
            "action": step.action,
            "workflow_id": wf.workflow_id,
            "correlation_id": cid,
            "order_data": wf.order_data,
        }

        logger.info("Executing step: %s → %s (%s)", step.name, step.queue, step.action)

        self._producer.publish(
            queue=step.queue,
            body=msg,
            workflow_id=wf.workflow_id,
            action=step.action,
            correlation_id=cid,
        )

        waited = event.wait(timeout=ORCHESTRATOR_TIMEOUT)
        duration = time.time() - start

        with self._lock:
            result = self._workflow_results.pop(wf.workflow_id, None)
            self._pending_workflows.pop(wf.workflow_id, None)

        if not waited:
            raise TimeoutError(f"Step {step.name} timed out ({ORCHESTRATOR_TIMEOUT}s)")

        if not result or not result.get("success"):
            error = (result or {}).get("error", "Unknown error")
            wf.fail_step(error)
            self._compensate(wf)
            raise Exception(f"Step {step.name} failed: {error}")

        wf.complete_step(result)
        track_message("orchestrator", step.action, duration, True)
        logger.info("Step completed: %s (%.2fs)", step.name, duration)

    def _compensate(self, wf: Workflow) -> None:
        logger.info("Starting compensation for workflow %s", wf.workflow_id)
        wf.status = WorkflowStatus.COMPENSATING
        asyncio.run(self._compensation.compensate(wf))
        wf.status = WorkflowStatus.COMPENSATED
        logger.info("Compensation completed for workflow %s", wf.workflow_id)

    def get_workflow(self, workflow_id: str) -> Optional[Workflow]:
        return store._workflows.get(workflow_id)

    def get_metrics(self) -> dict:
        return registry.snapshot()
