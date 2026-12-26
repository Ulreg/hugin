import pytest

from hugin.config import TierConfig
from hugin.orchestration import ApprovalRequired, Orchestrator, ScopeEntry
from hugin.planning import PlanningAgent
from hugin.reviews import SkillReviewStore
from hugin.skills import SkillLibrary


class FakeClient:
    def __init__(self, payload):
        self.payload = payload

    def chat(self, config, messages, response_schema):
        return self.payload

    def close(self):
        pass


def write_skill(directory, name):
    directory.mkdir(parents=True)
    (directory / "SKILL.md").write_text(
        f"""---
name: {name}
description: {name}
triggers: [{name}]
---
Reference.
""",
        encoding="utf-8",
    )


def make_orchestrator(tmp_path, approved_names):
    for name in ["skill-a", "skill-b", "skill-c", "skill-d"]:
        write_skill(tmp_path / name, name)
    library = SkillLibrary(tmp_path)
    store = SkillReviewStore(tmp_path / "review.json")
    for name in approved_names:
        store.set_status(name, "approved", approved_by="test")
    return Orchestrator(library, review_store=store)


def active_scope():
    return ScopeEntry(
        sid="scope-1",
        engagement_id="engagement-1",
        pattern="example.com",
        scope_type="domain",
        port=443,
        status="active",
    )


def planner_config():
    return TierConfig(base_url="http://ollama/v1", model="planner", role="planner")


def test_planning_agent_limits_workers(tmp_path):
    orchestrator = make_orchestrator(tmp_path, ["skill-a", "skill-b", "skill-c"])
    client = FakeClient({"skill_names": ["skill-a", "skill-b", "skill-c"]})
    agent = PlanningAgent(orchestrator, client, planner_config())
    tasks = agent.plan("review", "engagement-1", [active_scope()], max_workers=2)
    assert len(tasks) == 2
    assert all(task.skill_name in {"skill-a", "skill-b", "skill-c"} for task in tasks)


def test_planning_agent_ignores_unapproved_skills(tmp_path):
    orchestrator = make_orchestrator(tmp_path, ["skill-a", "skill-b"])
    client = FakeClient({"skill_names": ["skill-a", "skill-b", "skill-d"]})
    agent = PlanningAgent(orchestrator, client, planner_config())
    tasks = agent.plan("review", "engagement-1", [active_scope()], max_workers=3)
    assert len(tasks) == 2
    assert {task.skill_name for task in tasks} == {"skill-a", "skill-b"}


def test_planning_agent_requires_approved_skills(tmp_path):
    orchestrator = make_orchestrator(tmp_path, [])
    client = FakeClient({"skill_names": ["skill-a"]})
    agent = PlanningAgent(orchestrator, client, planner_config())
    with pytest.raises(ApprovalRequired):
        agent.plan("review", "engagement-1", [active_scope()])
