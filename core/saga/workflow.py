# core/saga/workflow.py
"""Workflow state machine for Saga orchestration."""

import json
import logging
import os
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

logger = logging.getLogger("erp.saga.workflow")

REDIS_HOST = os.getenv("REDIS_HOST", "redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))

WORKFLOW_TIMEOUT = int(os.getenv("WORKFLOW_STEP_TIMEOUT", "30"))


class WorkflowStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    COMPENSATING = "compensating"
    COMPENSATED = "compensated"


class StepStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    COMPENSATED = "compensated"


@dataclass
class WorkflowStep:
    name: str
    queue: str
    action: str
    compensation_action: str
    status: StepStatus = StepStatus.PENDING
    result: Optional[dict] = None
    error: Optional[str] = None
    started_at: Optional[float] = None
    completed_at: Optional[float] = None

    @property
    def duration(self) -> Optional[float]:
        if self.started_at and self.completed_at:
            return self.completed_at - self.started_at
        return None


@dataclass
class Workflow:
    workflow_id: str = ""
    status: WorkflowStatus = WorkflowStatus.PENDING
    order_data: dict = field(default_factory=dict)
    steps: List[WorkflowStep] = field(default_factory=list)
    current_step: int = 0
    error: Optional[str] = None
    created_at: float = 0.0
    updated_at: float = 0.0
    metadata: dict = field(default_factory=dict)

    def __post_init__(self):
        if not self.workflow_id:
            self.workflow_id = f"wf_{int(time.time())}_{uuid.uuid4().hex[:8]}"
        if not self.created_at:
            self.created_at = time.time()
        self.updated_at = time.time()

    def add_step(self, name: str, queue: str, action: str, compensation_action: str) -> "WorkflowStep":
        step = WorkflowStep(
            name=name, queue=queue, action=action,
            compensation_action=compensation_action,
        )
        self.steps.append(step)
        return step

    def next_step(self) -> Optional[WorkflowStep]:
        if self.current_step >= len(self.steps):
            return None
        step = self.steps[self.current_step]
        step.status = StepStatus.RUNNING
        step.started_at = time.time()
        return step

    def complete_step(self, result: dict) -> None:
        if self.current_step < len(self.steps):
            step = self.steps[self.current_step]
            step.status = StepStatus.SUCCESS
            step.result = result
            step.completed_at = time.time()
            self.current_step += 1
            self.updated_at = time.time()

    def fail_step(self, error: str) -> None:
        if self.current_step < len(self.steps):
            step = self.steps[self.current_step]
            step.status = StepStatus.FAILED
            step.error = error
            step.completed_at = time.time()
            self.updated_at = time.time()
        self.status = WorkflowStatus.FAILED
        self.error = error

    def compensating_steps(self) -> List[WorkflowStep]:
        completed = [s for s in self.steps if s.status == StepStatus.SUCCESS]
        return list(reversed(completed))

    def to_dict(self) -> dict:
        return {
            "workflow_id": self.workflow_id,
            "status": self.status.value,
            "order_data": self.order_data,
            "steps": [
                {
                    "name": s.name,
                    "queue": s.queue,
                    "action": s.action,
                    "status": s.status.value,
                    "result": s.result,
                    "error": s.error,
                    "duration": s.duration,
                }
                for s in self.steps
            ],
            "current_step": self.current_step,
            "error": self.error,
            "created_at": datetime.fromtimestamp(self.created_at).isoformat(),
            "updated_at": datetime.fromtimestamp(self.updated_at).isoformat(),
        }


class WorkflowStore:
    """In-memory workflow store with optional Redis persistence."""

    def __init__(self):
        self._workflows: Dict[str, Workflow] = {}
        self._redis = None

    async def init_redis(self):
        if REDIS_HOST and not self._redis:
            try:
                import redis.asyncio as aioredis
                self._redis = await aioredis.from_url(
                    f"redis://{REDIS_HOST}:{REDIS_PORT}",
                    decode_responses=True,
                )
                logger.info("Redis connected for workflow store")
            except Exception as e:
                logger.warning("Redis unavailable, using in-memory store: %s", e)

    async def save(self, wf: Workflow) -> None:
        self._workflows[wf.workflow_id] = wf
        if self._redis:
            await self._redis.set(
                f"workflow:{wf.workflow_id}",
                json.dumps(wf.to_dict()),
                ex=86400,
            )

    async def get(self, workflow_id: str) -> Optional[Workflow]:
        wf = self._workflows.get(workflow_id)
        if wf:
            return wf
        if self._redis:
            data = await self._redis.get(f"workflow:{workflow_id}")
            if data:
                return Workflow(**json.loads(data))
        return None

    def list_active(self) -> List[Workflow]:
        return [w for w in self._workflows.values()
                if w.status in (WorkflowStatus.RUNNING, WorkflowStatus.PENDING)]


store = WorkflowStore()
