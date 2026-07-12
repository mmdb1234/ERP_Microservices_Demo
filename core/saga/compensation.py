# core/saga/compensation.py
"""Compensation manager — rollback with idempotency and partial compensation."""

import logging
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from .workflow import Workflow, WorkflowStep, StepStatus

logger = logging.getLogger("erp.saga.compensation")


class CompensationError(Exception):
    pass


@dataclass
class CompensationTracker:
    """Tracks which compensations have been applied (idempotency)."""
    _compensated: Set[str] = field(default_factory=set)

    def is_compensated(self, step_name: str) -> bool:
        return step_name in self._compensated

    def mark_compensated(self, step_name: str) -> None:
        self._compensated.add(step_name)

    def reset(self) -> None:
        self._compensated.clear()


class CompensationManager:
    """Executes compensation steps in reverse order with idempotency."""

    def __init__(self, producer):
        self._producer = producer
        self._trackers: Dict[str, CompensationTracker] = {}

    def _tracker(self, workflow_id: str) -> CompensationTracker:
        if workflow_id not in self._trackers:
            self._trackers[workflow_id] = CompensationTracker()
        return self._trackers[workflow_id]

    async def compensate(self, wf: Workflow) -> None:
        """Execute compensation for all completed steps in reverse order."""
        tracker = self._tracker(wf.workflow_id)
        completed = wf.compensating_steps()

        if not completed:
            logger.info("No steps to compensate for %s", wf.workflow_id)
            return

        logger.info(
            "Compensating %d steps for %s",
            len(completed), wf.workflow_id,
        )

        for step in completed:
            await self._compensate_step(wf, step, tracker)

    async def _compensate_step(self, wf: Workflow, step: WorkflowStep, tracker: CompensationTracker) -> None:
        if tracker.is_compensated(step.name):
            logger.debug("Step %s already compensated (idempotent)", step.name)
            return

        try:
            msg = {
                "action": step.compensation_action,
                "workflow_id": wf.workflow_id,
                "correlation_id": f"comp_{step.name}_{wf.workflow_id}",
                "order_data": wf.order_data,
                "original_result": step.result,
            }

            self._producer.publish(
                queue=step.queue,
                body=msg,
                workflow_id=wf.workflow_id,
                action=step.compensation_action,
            )

            tracker.mark_compensated(step.name)
            step.status = StepStatus.COMPENSATED
            logger.info("Compensation sent: %s → %s (%s)", step.name, step.queue, step.compensation_action)

        except Exception as e:
            logger.error("Compensation failed for step %s: %s", step.name, e)
            raise CompensationError(f"Compensation failed for {step.name}: {e}")

    def get_compensation_status(self, workflow_id: str) -> dict:
        tracker = self._tracker(workflow_id)
        return {
            "workflow_id": workflow_id,
            "compensated_steps": list(tracker._compensated),
            "total_compensated": len(tracker._compensated),
        }
