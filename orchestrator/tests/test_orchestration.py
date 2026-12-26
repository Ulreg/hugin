import pytest

from hugin.orchestration import ApprovalRequired, Orchestrator, ScopeEntry
from hugin.reviews import SkillReviewStore
from hugin.skills import SkillLibrary


def make_library(tmp_path, approved=True):
    skill_dir = tmp_path / "review"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(
        """---
name: review
description: Review output
version: "1.2.0"
triggers: [review]
---
Reference.
""",
        encoding="utf-8",
    )
    library = SkillLibrary(tmp_path)
    if approved:
        SkillReviewStore(tmp_path / "review.json").set_status(
            "review", "approved", approved_by="test"
        )
    return library


def active_scope():
    return ScopeEntry(
        sid="scope-1",
        engagement_id="engagement-1",
        pattern="example.com",
        scope_type="domain",
        port=443,
        status="active",
    )


def test_orchestrator_plans_and_dispatches_only_with_active_scope(tmp_path):
    orchestrator = Orchestrator(make_library(tmp_path))
    task = orchestrator.plan_task("review", "engagement-1", [active_scope()])
    assert task.status == "ready"
    assert task.skill_name == "review"
    assert task.skill_version == "1.2.0"
    assert task.skill_content == "Reference."

    class Worker:
        def execute(self, task):
            return {"ok": True}

    orchestrator.register_worker("review", Worker())
    assert orchestrator.dispatch(task) == {"ok": True}
    assert task.status == "completed"


def test_orchestrator_requires_approval_without_active_scope(tmp_path):
    orchestrator = Orchestrator(make_library(tmp_path))
    with pytest.raises(ApprovalRequired):
        orchestrator.plan_task("review", "engagement-1", [])


def test_orchestrator_requires_skill_approval(tmp_path):
    orchestrator = Orchestrator(make_library(tmp_path, approved=False))
    with pytest.raises(ApprovalRequired, match="requires approval"):
        orchestrator.plan_task("review", "engagement-1", [active_scope()])


def test_orchestrator_dispatch_rechecks_approval(tmp_path):
    orchestrator = Orchestrator(make_library(tmp_path))
    task = orchestrator.plan_task("review", "engagement-1", [active_scope()])
    SkillReviewStore(tmp_path / "review.json").set_status("review", "rejected")
    with pytest.raises(ApprovalRequired, match="requires approval"):
        orchestrator.dispatch(task)
