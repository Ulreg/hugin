import pytest
from fastapi.testclient import TestClient

from hugin import gui
from hugin.orchestration import Task
from hugin.reviews import SkillReviewStore
from hugin.telemetry import InMemoryTelemetryStore


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("HUGIN_GUI_PASSWORD", "test-password")
    monkeypatch.setenv("HUGIN_GUI_USERNAME", "operator")
    monkeypatch.setenv("HUGIN_SKILLS_DIR", str(tmp_path))
    telemetry = InMemoryTelemetryStore()
    monkeypatch.setattr(gui, "telemetry_store", lambda: telemetry)
    skill_dir = tmp_path / "log-review"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(
        """---
name: log-review
description: Review structured tool output
version: "1.0.0"
triggers: [log, review]
---
Review reference.
""",
        encoding="utf-8",
    )
    SkillReviewStore(tmp_path / "review.json").set_status(
        "log-review", "approved", approved_by="test"
    )

    def fake_fetch_all(query, params=()):
        if query == gui.ACTIVITY_TASKS_QUERY:
            return [
                {
                    "task_id": "task-1",
                    "engagement_id": "engagement-1",
                    "intent": "log review",
                    "skill_name": "log-review",
                    "skill_version": "1.0.0",
                    "scope_sids": ["scope-1"],
                    "event_type": "task_status",
                    "status": "running",
                    "worker_id": "worker-1",
                    "detail": None,
                    "created_at": "2026-01-01T00:00:00Z",
                }
            ]
        if query == gui.ACTIVITY_EVENTS_QUERY:
            return [
                {
                    "id": 1,
                    "task_id": "task-1",
                    "engagement_id": "engagement-1",
                    "intent": "log review",
                    "skill_name": "log-review",
                    "skill_version": "1.0.0",
                    "scope_sids": ["scope-1"],
                    "event_type": "task_status",
                    "status": "running",
                    "worker_id": "worker-1",
                    "detail": None,
                    "created_at": "2026-01-01T00:00:00Z",
                },
                {
                    "id": 2,
                    "task_id": "task-1",
                    "engagement_id": None,
                    "intent": None,
                    "skill_name": "log-review",
                    "skill_version": None,
                    "scope_sids": None,
                    "event_type": "worker_heartbeat",
                    "status": "running",
                    "worker_id": "worker-1",
                    "detail": None,
                    "created_at": "2026-01-01T00:00:01Z",
                },
            ]
        if query == gui.WORKER_HEARTBEATS_QUERY:
            return [
                {
                    "worker_id": "worker-1",
                    "skill_name": "log-review",
                    "status": "running",
                    "task_id": "task-1",
                    "detail": None,
                    "last_seen_at": "2026-01-01T00:00:01Z",
                    "is_stale": False,
                }
            ]
        if query == gui.CUSTOMERS_QUERY:
            return [
                {
                    "id": "customer-1",
                    "name": "Acme",
                    "description": "Test customer",
                    "scope_summary": "example.com",
                    "created_at": "2026-01-01",
                }
            ]
        if query == gui.DASHBOARD_QUERY:
            return [
                {
                    "engagements": 1,
                    "active_scopes": 1,
                    "open_findings": 1,
                    "confirmed_findings": 0,
                }
            ]
        if query == gui.ENGAGEMENTS_QUERY:
            return [
                {
                    "id": "engagement-1",
                    "name": "Test engagement",
                    "status": "active",
                    "created_at": "2026-01-01",
                    "scope_count": 1,
                }
            ]
        if query == gui.SCOPES_QUERY:
            return [
                {
                    "sid": "scope-1",
                    "engagement_id": "engagement-1",
                    "engagement_name": "Test engagement",
                    "pattern": "127.0.0.1",
                    "scope_type": "ip",
                    "port": 3001,
                    "status": "pending_approval",
                    "requested_by": "operator",
                    "approved_by": None,
                    "approved_at": None,
                    "reason": "Local Juice Shop test",
                    "created_at": "2026-01-01",
                }
            ]
        if query == gui.FINDINGS_QUERY:
            return [
                {
                    "id": "finding-1",
                    "engagement_id": "engagement-1",
                    "severity": "medium",
                    "status": "open",
                    "description": "Test finding",
                    "sid": "scope-1",
                    "created_at": "2026-01-01",
                }
            ]
        if query == gui.REPORT_QUERY:
            return [
                {
                    "id": "finding-1",
                    "severity": "medium",
                    "description": "Test finding",
                    "sid": "scope-1",
                    "verification_ref": "ref-1",
                    "asset_value": "127.0.0.1",
                }
            ]
        if query == gui.COVERAGE_QUERY:
            return [
                {
                    "engagement_id": "engagement-1",
                    "category": "ip",
                    "total_items": 2,
                    "tested_items": 1,
                    "untested_items": 1,
                    "blocked_items": 0,
                    "coverage_pct": 50.0,
                }
            ]
        if query == gui.ACTIVE_SCOPES_QUERY:
            if params and params[0] == "engagement-1":
                return [
                    {
                        "sid": "scope-1",
                        "pattern": "example.com",
                        "scope_type": "domain",
                        "port": 443,
                        "status": "active",
                    }
                ]
            return []
        return []

    monkeypatch.setattr(gui, "fetch_all", fake_fetch_all)
    monkeypatch.setattr(gui, "ollama_models", lambda: ["gemma4:latest", "tinyllama:latest"])
    monkeypatch.setattr(gui, "run_llm_test", lambda model, prompt: f"OK from {model}")
    with TestClient(gui.app) as test_client:
        yield test_client


def test_dashboard(client):
    response = client.get("/", auth=("operator", "test-password"))
    assert response.status_code == 200
    assert "Active scopes" in response.text


def test_engagements(client):
    response = client.get("/engagements", auth=("operator", "test-password"))
    assert response.status_code == 200
    assert "Test engagement" in response.text
    assert "Create engagement" in response.text


def test_task_page_has_create_engagement_form(client):
    response = client.get("/tasks", auth=("operator", "test-password"))
    assert response.status_code == 200
    assert 'action="/engagements"' in response.text
    assert 'value="/tasks"' in response.text


def test_scopes_page(client):
    response = client.get("/scopes", auth=("operator", "test-password"))
    assert response.status_code == 200
    assert "Request scope" in response.text
    assert "127.0.0.1" in response.text
    assert "Approve" in response.text
    assert "Deny" in response.text


def test_findings(client):
    response = client.get("/findings", auth=("operator", "test-password"))
    assert response.status_code == 200
    assert "Test finding" in response.text


def test_coverage(client):
    response = client.get("/coverage", auth=("operator", "test-password"))
    assert response.status_code == 200
    assert "50.0%" in response.text


def test_task_plan(client):
    response = client.get(
        "/tasks/plan",
        params={
            "engagement_id": "engagement-1",
            "intent": "log review",
            "skill_name": "log-review",
        },
        auth=("operator", "test-password"),
    )
    assert response.status_code == 200
    assert "Planned task" in response.text
    assert "skill_name" in response.text
    assert "log-review" in response.text
    assert "Review reference." in response.text


def test_task_plan_requires_active_scope(client):
    response = client.get(
        "/tasks/plan",
        params={"engagement_id": "unknown", "intent": "log review"},
        auth=("operator", "test-password"),
    )
    assert response.status_code == 200
    assert "No active approved scope" in response.text


def test_authentication_required(client):
    response = client.get("/")
    assert response.status_code == 401


def test_worker_heartbeat(client, monkeypatch):
    monkeypatch.setenv("HUGIN_WORKER_TOKEN", "worker-secret")
    store = InMemoryTelemetryStore()
    monkeypatch.setattr(gui, "telemetry_store", lambda: store)
    response = client.post(
        "/worker-api/heartbeats",
        headers={"X-Hugin-Worker-Token": "worker-secret"},
        json={
            "worker_id": "worker-1",
            "skill_name": "log-review",
            "status": "running",
            "detail": "processing",
        },
    )
    assert response.status_code == 204
    assert store.heartbeats["worker-1"]["status"] == "running"
    assert store.heartbeats["worker-1"]["detail"] == "processing"


def test_worker_heartbeat_requires_token(client):
    response = client.post(
        "/worker-api/heartbeats",
        json={"worker_id": "worker-1", "skill_name": "log-review"},
    )
    assert response.status_code == 401


def test_skills_page(client):
    response = client.get("/skills", auth=("operator", "test-password"))
    assert response.status_code == 200
    assert "log-review" in response.text
    assert "Upload skill" in response.text
    assert "View Markdown" in response.text
    assert "Review reference." in response.text
    assert "name: log-review" in response.text
    assert "data-skill-review-form" in response.text
    assert "data-review-confirmation" in response.text
    assert "markdown-viewer" in response.text


def test_skills_page_shows_invalid_skill_errors(client, tmp_path):
    bad_dir = tmp_path / "bad"
    bad_dir.mkdir()
    (bad_dir / "SKILL.md").write_text("not frontmatter", encoding="utf-8")
    response = client.get("/skills", auth=("operator", "test-password"))
    assert response.status_code == 200
    assert "skill errors" in response.text
    assert "bad/SKILL.md" in response.text


def test_upload_skill(client, tmp_path):
    content = """---
name: new-skill
description: New test skill
version: "1.0.0"
triggers: [new]
---
New skill reference.
"""
    response = client.post(
        "/skills/upload",
        files={"file": ("new-skill.md", content, "text/markdown")},
        auth=("operator", "test-password"),
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "new-skill" in response.text
    assert (tmp_path / "new-skill" / "SKILL.md").exists()


def test_upload_invalid_skill(client, tmp_path):
    response = client.post(
        "/skills/upload",
        files={"file": ("bad.md", "not frontmatter", "text/markdown")},
        auth=("operator", "test-password"),
    )
    assert response.status_code == 400
    assert "frontmatter" in response.text
    assert not (tmp_path / "bad" / "SKILL.md").exists()


def test_review_skill(client, tmp_path):
    response = client.post(
        "/skills/log-review/review",
        data={"status": "rejected"},
        auth=("operator", "test-password"),
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == (
        "/skills?reviewed=log-review#skill-log-review"
    )
    assert SkillReviewStore(tmp_path / "review.json").status("log-review") == "rejected"


def test_review_skill_json_updates_without_redirect(client, tmp_path):
    response = client.post(
        "/skills/log-review/review",
        data={"status": "approved"},
        headers={"Accept": "application/json"},
        auth=("operator", "test-password"),
    )
    assert response.status_code == 200
    assert response.json() == {
        "skill": "log-review",
        "status": "approved",
        "reviewed_by": "operator",
    }
    assert SkillReviewStore(tmp_path / "review.json").status("log-review") == "approved"


def test_activity_page(client):
    response = client.get("/activity", auth=("operator", "test-password"))
    assert response.status_code == 200
    assert "Workers" in response.text
    assert "Tasks" in response.text
    assert "Recent events" in response.text
    assert "worker-1" in response.text
    assert "running" in response.text


def test_activity_api(client):
    response = client.get("/api/activity", auth=("operator", "test-password"))
    assert response.status_code == 200
    payload = response.json()
    assert payload["tasks"][0]["skill_name"] == "log-review"
    assert payload["tasks"][0]["status"] == "running"
    assert payload["workers"][0]["worker_id"] == "worker-1"


def test_customers_page(client):
    response = client.get("/customers", auth=("operator", "test-password"))
    assert response.status_code == 200
    assert "Acme" in response.text


def test_create_customer(client, monkeypatch):
    calls = []
    monkeypatch.setattr(gui, "execute", lambda query, params=(): calls.append((query, params)))
    response = client.post(
        "/customers",
        data={"name": "Acme", "description": "Customer", "scope_summary": "example.com"},
        auth=("operator", "test-password"),
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert calls
    assert calls[0][1] == ("Acme", "Customer", "example.com")


def test_create_engagement(client, monkeypatch):
    calls = []
    monkeypatch.setattr(gui, "execute", lambda query, params=(): calls.append((query, params)))
    response = client.post(
        "/engagements",
        data={
            "name": "JuiceShop",
            "description": "Local test",
            "status": "planned",
            "return_to": "/tasks",
        },
        auth=("operator", "test-password"),
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/tasks"
    assert calls == [
        (gui.INSERT_ENGAGEMENT_QUERY, ("JuiceShop", "Local test", "planned"))
    ]


def test_create_engagement_rejects_invalid_status(client, monkeypatch):
    calls = []
    monkeypatch.setattr(gui, "execute", lambda query, params=(): calls.append((query, params)))
    response = client.post(
        "/engagements",
        data={"name": "JuiceShop", "status": "invalid"},
        auth=("operator", "test-password"),
    )
    assert response.status_code == 400
    assert not calls


def test_create_scope(client, monkeypatch):
    calls = []

    def fake_execute(query, params=()):
        calls.append((query, params))
        return 1

    monkeypatch.setattr(gui, "execute", fake_execute)
    response = client.post(
        "/scopes",
        data={
            "engagement_id": "engagement-1",
            "pattern": "127.0.0.1",
            "scope_type": "ip",
            "port": 3001,
            "reason": "Local Juice Shop test",
        },
        auth=("operator", "test-password"),
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/scopes"
    assert calls == [
        (
            gui.INSERT_SCOPE_QUERY,
            (
                "127.0.0.1",
                "ip",
                3001,
                "operator",
                "Local Juice Shop test",
                "engagement-1",
            ),
        )
    ]


@pytest.mark.parametrize(
    "scope_data",
    [
        {"pattern": "not-an-ip", "scope_type": "ip", "port": 3001},
        {"pattern": "127.0.0.1", "scope_type": "ip", "port": 0},
        {"pattern": "127.0.0.1/24", "scope_type": "cidr", "port": 3001},
        {"pattern": "example.com", "scope_type": "invalid", "port": 443},
    ],
)
def test_create_scope_rejects_invalid_input(client, monkeypatch, scope_data):
    calls = []
    monkeypatch.setattr(gui, "execute", lambda query, params=(): calls.append((query, params)))
    response = client.post(
        "/scopes",
        data={
            "engagement_id": "engagement-1",
            "reason": "Local Juice Shop test",
            **scope_data,
        },
        auth=("operator", "test-password"),
    )
    assert response.status_code == 400
    assert not calls


def test_decide_scope(client, monkeypatch):
    calls = []

    def fake_execute(query, params=()):
        calls.append((query, params))
        return 1

    monkeypatch.setattr(gui, "execute", fake_execute)
    response = client.post(
        "/scopes/scope-1/decision",
        data={
            "decision": "approve",
            "expected_pattern": "127.0.0.1",
            "expected_scope_type": "ip",
            "expected_port": 3001,
            "expected_reason": "Local Juice Shop test",
        },
        auth=("operator", "test-password"),
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/scopes"
    assert calls == [
        (
            gui.UPDATE_SCOPE_DECISION_QUERY,
            (
                "active",
                "operator",
                "scope-1",
                "127.0.0.1",
                "ip",
                3001,
                "Local Juice Shop test",
            ),
        )
    ]


def test_deny_scope(client, monkeypatch):
    calls = []

    def fake_execute(query, params=()):
        calls.append((query, params))
        return 1

    monkeypatch.setattr(gui, "execute", fake_execute)
    response = client.post(
        "/scopes/scope-1/decision",
        data={
            "decision": "deny",
            "expected_pattern": "127.0.0.1",
            "expected_scope_type": "ip",
            "expected_port": 3001,
            "expected_reason": "Local Juice Shop test",
        },
        auth=("operator", "test-password"),
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert calls[0][1][0] == "denied"
    assert calls[0][1][1] == "operator"


def test_decide_scope_rejects_stale_request(client, monkeypatch):
    monkeypatch.setattr(gui, "execute", lambda query, params=(): 0)
    response = client.post(
        "/scopes/scope-1/decision",
        data={
            "decision": "deny",
            "expected_pattern": "127.0.0.1",
            "expected_scope_type": "ip",
            "expected_port": 3001,
            "expected_reason": "Local Juice Shop test",
        },
        auth=("operator", "test-password"),
    )
    assert response.status_code == 409


def test_reports_page(client):
    response = client.get("/reports", auth=("operator", "test-password"))
    assert response.status_code == 200
    assert "Pentest Report" in response.text
    assert "Test finding" in response.text


def test_plan_tasks_with_agent(client, monkeypatch):
    class FakePlanningAgent:
        def __init__(self, *args, **kwargs):
            pass

        def plan(self, intent, engagement_id, active_scopes, max_workers):
            return [
                Task(
                    engagement_id=engagement_id,
                    intent=intent,
                    skill_name="log-review",
                    skill_version="1.0.0",
                    skill_content="Review reference.",
                    scope_sids=["scope-1"],
                    status="ready",
                )
            ]

    monkeypatch.setattr(gui, "PlanningAgent", FakePlanningAgent)
    response = client.get(
        "/tasks/plan-multi",
        params={"engagement_id": "engagement-1", "intent": "log review", "max_workers": 3},
        auth=("operator", "test-password"),
    )
    assert response.status_code == 200
    assert "Planned tasks" in response.text
    assert "log-review" in response.text


def test_llm_page(client):
    response = client.get("/llm", auth=("operator", "test-password"))
    assert response.status_code == 200
    assert "gemma4:latest" in response.text


def test_llm_test(client):
    response = client.post(
        "/llm/test",
        data={"model": "gemma4:latest", "prompt": "Hello"},
        auth=("operator", "test-password"),
    )
    assert response.status_code == 200
    assert "OK from gemma4:latest" in response.text


def test_llm_test_rejects_unknown_model(client):
    response = client.post(
        "/llm/test",
        data={"model": "unknown-model", "prompt": "Hello"},
        auth=("operator", "test-password"),
    )
    assert response.status_code == 200
    assert "not installed" in response.text
