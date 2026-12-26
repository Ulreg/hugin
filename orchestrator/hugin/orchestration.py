import uuid
from typing import Literal, Protocol

from pydantic import BaseModel, Field

from .reviews import SkillReviewStore
from .skills import SkillLibrary
from .telemetry import (
    HeartbeatStatus,
    TelemetryStore,
    default_telemetry_store,
)


class ApprovalRequired(RuntimeError):
    pass


class ScopeEntry(BaseModel):
    sid: str
    engagement_id: str
    pattern: str
    scope_type: Literal["domain", "cidr", "ip"]
    port: int | None = Field(default=None, ge=1, le=65535)
    status: Literal["requested", "pending_approval", "active", "denied", "revoked"]


class Task(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    engagement_id: str
    intent: str
    skill_name: str
    skill_version: str
    skill_content: str
    scope_sids: list[str]
    status: Literal["planned", "ready", "waiting_approval", "running", "completed", "failed"] = "planned"


class Worker(Protocol):
    def execute(self, task: Task) -> dict: ...


class Orchestrator:
    def __init__(
        self,
        skills: SkillLibrary,
        review_store: SkillReviewStore | None = None,
        telemetry: TelemetryStore | None = None,
    ):
        self.skills = skills
        self.review_store = review_store or SkillReviewStore(skills.directory / "review.json")
        self.telemetry = telemetry or default_telemetry_store()
        self.workers: dict[str, Worker] = {}

    def register_worker(self, skill_name: str, worker: Worker) -> None:
        self.skills.require(skill_name)
        self.workers[skill_name] = worker

    def plan_task(
        self,
        intent: str,
        engagement_id: str,
        active_scopes: list[ScopeEntry],
        skill_name: str | None = None,
    ) -> Task:
        if skill_name is None:
            matches = self.skills.find(intent)
            if len(matches) != 1:
                raise ValueError(f"intent must match exactly one skill, matched {len(matches)}")
            skill = matches[0]
        else:
            skill = self.skills.require(skill_name)

        scopes = [
            scope
            for scope in active_scopes
            if scope.engagement_id == engagement_id and scope.status == "active"
        ]
        if not scopes:
            raise ApprovalRequired("no active approved scope for this engagement")
        if not self.review_store.is_approved(skill.name):
            raise ApprovalRequired(f"skill '{skill.name}' requires approval")
        task = Task(
            engagement_id=engagement_id,
            intent=intent,
            skill_name=skill.name,
            skill_version=skill.version,
            skill_content=skill.content,
            scope_sids=[scope.sid for scope in scopes],
            status="ready",
        )
        self.telemetry.record_task(task, task.status)
        return task

    def heartbeat(
        self,
        worker_id: str,
        skill_name: str,
        status: HeartbeatStatus = "idle",
        task_id: str | None = None,
        detail: str | None = None,
    ) -> None:
        self.telemetry.record_heartbeat(worker_id, skill_name, status, task_id, detail)

    def dispatch(self, task: Task) -> dict:
        if not self.review_store.is_approved(task.skill_name):
            raise ApprovalRequired(f"skill '{task.skill_name}' requires approval")
        worker = self.workers.get(task.skill_name)
        if worker is None:
            raise KeyError(f"no worker registered for skill: {task.skill_name}")
        if task.status != "ready":
            raise RuntimeError(f"task is not ready: {task.status}")
        worker_id = getattr(worker, "worker_id", None) or task.skill_name
        task.status = "running"
        self.telemetry.record_task(task, task.status, worker_id=worker_id)
        self.telemetry.record_heartbeat(
            worker_id, task.skill_name, "running", task.id
        )
        try:
            result = worker.execute(task)
        except Exception as exc:
            task.status = "failed"
            self.telemetry.record_task(
                task, task.status, worker_id=worker_id, error=str(exc)
            )
            self.telemetry.record_heartbeat(
                worker_id, task.skill_name, "error", task.id, str(exc)
            )
            raise
        task.status = "completed"
        self.telemetry.record_task(task, task.status, worker_id=worker_id)
        self.telemetry.record_heartbeat(
            worker_id, task.skill_name, "idle", task.id
        )
        return result
