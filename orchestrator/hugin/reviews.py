import json
import os
from datetime import datetime, timezone
from pathlib import Path


class SkillReviewStore:
    VALID_STATUSES = {"review", "approved", "rejected"}

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def _load(self) -> dict:
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"could not read review store {self.path}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError(f"review store {self.path} must contain a JSON object")
        return data

    def _write(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.path.with_suffix(self.path.suffix + ".tmp")
        temp_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(temp_path, self.path)

    def status(self, skill_name: str) -> str:
        record = self._load().get(skill_name, {})
        return record.get("status", "review")

    def is_approved(self, skill_name: str) -> bool:
        return self.status(skill_name) == "approved"

    def set_status(
        self,
        skill_name: str,
        status: str,
        approved_by: str | None = None,
        reason: str | None = None,
    ) -> None:
        if status not in self.VALID_STATUSES:
            raise ValueError(f"invalid review status: {status}")
        data = self._load()
        now = datetime.now(timezone.utc).isoformat()
        record = data.get(skill_name, {})
        record.update(
            {
                "status": status,
                "approved_by": approved_by if status == "approved" else None,
                "approved_at": now if status == "approved" else None,
                "reason": reason,
                "updated_at": now,
            }
        )
        data[skill_name] = record
        self._write(data)
