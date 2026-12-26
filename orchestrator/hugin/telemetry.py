import os
from datetime import datetime, timezone
from typing import Literal, Protocol
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

TaskStatus = Literal["planned", "ready", "waiting_approval", "running", "completed", "failed"]
HeartbeatStatus = Literal["idle", "running", "error", "stopped"]


class TaskLike(Protocol):
    id: str
    engagement_id: str
    intent: str
    skill_name: str
    skill_version: str
    scope_sids: list[str]


class HeartbeatRequest(BaseModel):
    worker_id: str = Field(min_length=1)
    skill_name: str = Field(min_length=1)
    status: HeartbeatStatus = "idle"
    task_id: UUID | None = None
    detail: str | None = None


class TelemetryStore(Protocol):
    def record_task(
        self,
        task: TaskLike,
        status: TaskStatus,
        worker_id: str | None = None,
        error: str | None = None,
    ) -> None: ...

    def record_heartbeat(
        self,
        worker_id: str,
        skill_name: str,
        status: HeartbeatStatus,
        task_id: str | None = None,
        detail: str | None = None,
    ) -> None: ...


class NullTelemetryStore:
    def record_task(self, task, status, worker_id=None, error=None) -> None:
        return None

    def record_heartbeat(self, worker_id, skill_name, status, task_id=None, detail=None) -> None:
        return None


class InMemoryTelemetryStore:
    def __init__(self):
        self.events: list[dict] = []
        self.heartbeats: dict[str, dict] = {}
        self._next_id = 1

    def _append_event(self, **event) -> None:
        event["id"] = self._next_id
        self._next_id += 1
        event["created_at"] = datetime.now(timezone.utc).isoformat()
        self.events.insert(0, event)

    def record_task(self, task, status, worker_id=None, error=None) -> None:
        self._append_event(
            task_id=task.id,
            engagement_id=task.engagement_id,
            intent=task.intent,
            skill_name=task.skill_name,
            skill_version=task.skill_version,
            scope_sids=task.scope_sids,
            event_type="task_status",
            status=status,
            worker_id=worker_id,
            detail=error,
        )

    def record_heartbeat(self, worker_id, skill_name, status, task_id=None, detail=None) -> None:
        self.heartbeats[worker_id] = {
            "worker_id": worker_id,
            "skill_name": skill_name,
            "status": status,
            "task_id": task_id,
            "detail": detail,
            "last_seen_at": datetime.now(timezone.utc).isoformat(),
            "is_stale": False,
        }
        self._append_event(
            task_id=task_id,
            engagement_id=None,
            intent=None,
            skill_name=skill_name,
            skill_version=None,
            scope_sids=None,
            event_type="worker_heartbeat",
            status=status,
            worker_id=worker_id,
            detail=detail,
        )


INSERT_TASK_EVENT_QUERY = """
INSERT INTO activity_events (
    task_id, engagement_id, intent, skill_name, skill_version, scope_sids,
    event_type, status, worker_id, detail
) VALUES (%s, %s, %s, %s, %s, %s, 'task_status', %s, %s, %s)
"""

UPSERT_HEARTBEAT_QUERY = """
INSERT INTO worker_heartbeats (
    worker_id, skill_name, status, task_id, detail, last_seen_at
) VALUES (%s, %s, %s, %s, %s, NOW())
ON CONFLICT (worker_id) DO UPDATE SET
    skill_name = EXCLUDED.skill_name,
    status = EXCLUDED.status,
    task_id = EXCLUDED.task_id,
    detail = EXCLUDED.detail,
    last_seen_at = NOW()
"""

INSERT_HEARTBEAT_EVENT_QUERY = """
INSERT INTO activity_events (
    task_id, engagement_id, intent, skill_name, skill_version, scope_sids,
    event_type, status, worker_id, detail
) VALUES (%s, NULL, NULL, %s, NULL, NULL, 'worker_heartbeat', %s, %s, %s)
"""


class PostgresTelemetryStore:
    def __init__(self, database_url: str | None = None):
        self.database_url = database_url or os.environ.get(
            "DATABASE_URL", "postgresql:///hugin"
        )

    def record_task(
        self,
        task: TaskLike,
        status: TaskStatus,
        worker_id: str | None = None,
        error: str | None = None,
    ) -> None:
        with psycopg.connect(self.database_url) as conn:
            conn.execute(
                INSERT_TASK_EVENT_QUERY,
                (
                    task.id,
                    task.engagement_id,
                    task.intent,
                    task.skill_name,
                    task.skill_version,
                    Jsonb(task.scope_sids),
                    status,
                    worker_id,
                    error,
                ),
            )
            conn.commit()

    def record_heartbeat(
        self,
        worker_id: str,
        skill_name: str,
        status: HeartbeatStatus,
        task_id: str | None = None,
        detail: str | None = None,
    ) -> None:
        with psycopg.connect(self.database_url) as conn:
            conn.execute(
                UPSERT_HEARTBEAT_QUERY,
                (worker_id, skill_name, status, task_id, detail),
            )
            conn.execute(
                INSERT_HEARTBEAT_EVENT_QUERY,
                (task_id, skill_name, status, worker_id, detail),
            )
            conn.commit()


def default_telemetry_store() -> TelemetryStore:
    if os.environ.get("HUGIN_TELEMETRY_ENABLED") == "1":
        return PostgresTelemetryStore()
    return NullTelemetryStore()
