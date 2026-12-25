import uuid
from typing import Literal, Protocol

from pydantic import BaseModel, Field

from .skills import SkillLibrary


class ApprovalRequired(RuntimeError):
    pass


class ScopeEntry(BaseModel):
    sid: str
    engagement_id: str
    pattern: str
    scope_type: Literal["domain", "cidr", "ip"]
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
    def __init__(self, skills: SkillLibrary):
        self.skills = skills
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
        return Task(
            engagement_id=engagement_id,
            intent=intent,
            skill_name=skill.name,
            skill_version=skill.version,
            skill_content=skill.content,
            scope_sids=[scope.sid for scope in scopes],
            status="ready",
        )

    def dispatch(self, task: Task) -> dict:
        worker = self.workers.get(task.skill_name)
        if worker is None:
            raise KeyError(f"no worker registered for skill: {task.skill_name}")
        if task.status != "ready":
            raise RuntimeError(f"task is not ready: {task.status}")
        task.status = "running"
        try:
            result = worker.execute(task)
        except Exception:
            task.status = "failed"
            raise
        task.status = "completed"
        return result
