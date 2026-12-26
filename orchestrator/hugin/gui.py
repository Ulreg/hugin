import ipaddress
import json
import os
import secrets
from pathlib import Path

import httpx
import psycopg
from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from jinja2 import DictLoader, Environment
from psycopg.rows import dict_row

from .config import TierConfig
from .llm import OllamaClient
from .orchestration import ApprovalRequired, Orchestrator, ScopeEntry
from .planning import PlanningAgent
from .reviews import SkillReviewStore
from .skills import SkillLibrary, parse_skill
from .telemetry import HeartbeatRequest, PostgresTelemetryStore, TelemetryStore

DASHBOARD_QUERY = """
SELECT
    (SELECT COUNT(*) FROM engagements) AS engagements,
    (SELECT COUNT(*) FROM scope_registry WHERE status = 'active') AS active_scopes,
    (SELECT COUNT(*) FROM findings WHERE status = 'open') AS open_findings,
    (SELECT COUNT(*) FROM findings WHERE status = 'confirmed') AS confirmed_findings
"""

ENGAGEMENTS_QUERY = """
SELECT e.id, e.name, e.status, e.created_at, COUNT(s.sid) AS scope_count
FROM engagements e
LEFT JOIN scope_registry s ON s.engagement_id = e.id
GROUP BY e.id
ORDER BY e.created_at DESC
"""

FINDINGS_QUERY = """
SELECT id, engagement_id, severity, status, description, sid, created_at
FROM findings
ORDER BY created_at DESC
LIMIT 100
"""

COVERAGE_QUERY = """
SELECT engagement_id, category, total_items, tested_items, untested_items,
       blocked_items, coverage_pct
FROM engagement_coverage
ORDER BY engagement_id, category
"""

REPORT_QUERY = """
SELECT f.id, f.severity, f.description, f.sid, e.verification_ref, e.asset_value
FROM findings f
LEFT JOIN evidence e ON e.finding_id = f.id
WHERE f.status = 'confirmed'
ORDER BY f.created_at
"""

ACTIVE_SCOPES_QUERY = """
SELECT sid, pattern, scope_type, port, status
FROM scope_registry
WHERE engagement_id = %s AND status = 'active'
ORDER BY pattern
"""

SCOPES_QUERY = """
SELECT s.sid, s.engagement_id, e.name AS engagement_name,
       s.pattern, s.scope_type, s.port, s.status, s.requested_by,
       s.approved_by, s.approved_at, s.reason, s.created_at
FROM scope_registry s
JOIN engagements e ON e.id = s.engagement_id
ORDER BY s.created_at DESC
"""

ACTIVITY_EVENTS_QUERY = """
SELECT id, task_id, engagement_id, intent, skill_name, skill_version,
       scope_sids, event_type, status, worker_id, detail, created_at
FROM activity_events
ORDER BY created_at DESC
LIMIT 200
"""

ACTIVITY_TASKS_QUERY = """
SELECT task_id, engagement_id, intent, skill_name, skill_version,
       scope_sids, event_type, status, worker_id, detail, created_at
FROM (
    SELECT DISTINCT ON (task_id)
           task_id, engagement_id, intent, skill_name, skill_version,
           scope_sids, event_type, status, worker_id, detail, created_at
    FROM activity_events
    WHERE event_type = 'task_status' AND task_id IS NOT NULL
    ORDER BY task_id, created_at DESC
) latest_tasks
ORDER BY created_at DESC
LIMIT 100
"""

WORKER_HEARTBEATS_QUERY = """
SELECT worker_id, skill_name, status, task_id, detail, last_seen_at,
       (last_seen_at < NOW() - INTERVAL '30 seconds') AS is_stale
FROM worker_heartbeats
ORDER BY last_seen_at DESC
"""

CUSTOMERS_QUERY = """
SELECT id, name, description, scope_summary, created_at
FROM customers
ORDER BY created_at DESC
"""

INSERT_CUSTOMER_QUERY = """
INSERT INTO customers (name, description, scope_summary)
VALUES (%s, %s, %s)
"""

INSERT_ENGAGEMENT_QUERY = """
INSERT INTO engagements (name, description, status)
VALUES (%s, %s, %s)
"""

ENGAGEMENT_STATUSES = {"planned", "active", "completed", "archived"}
SCOPE_TYPES = {"domain", "cidr", "ip"}

INSERT_SCOPE_QUERY = """
INSERT INTO scope_registry (
    engagement_id, pattern, scope_type, port, status, requested_by, reason, source
)
SELECT e.id, %s, %s, %s, 'pending_approval', %s, %s, 'gui'
FROM engagements e
WHERE e.id = %s
"""

UPDATE_SCOPE_DECISION_QUERY = """
UPDATE scope_registry
SET status = %s, approved_by = %s, approved_at = NOW(), updated_at = NOW()
WHERE sid = %s
  AND status = 'pending_approval'
  AND pattern = %s
  AND scope_type = %s
  AND port = %s
  AND reason = %s
"""

MAX_SKILL_BYTES = 1_000_000

TEMPLATES = {
    "base.html": """<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>{{ title }} · Hugin</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 2rem; max-width: 1100px; }
    nav a { margin-right: 1rem; }
    table { border-collapse: collapse; width: 100%; }
    th, td { border: 1px solid #ccc; padding: .4rem; text-align: left; }
    .cards { display: flex; gap: 1rem; flex-wrap: wrap; }
    .card { border: 1px solid #ccc; padding: 1rem; min-width: 120px; }
    .card strong { display: block; font-size: 1.8rem; }
    .error { color: #b00020; }
    .success { color: #006400; }
    pre { background: #f4f4f4; padding: 1rem; overflow: auto; }
    .markdown-viewer { max-height: 20rem; overflow: auto; white-space: pre-wrap; }
    label { display: block; margin: .7rem 0; }
    input, select, textarea { display: block; margin-top: .25rem; min-width: 280px; }
  </style>
</head>
<body>
  <nav>
    <a href="/">Dashboard</a>
    <a href="/customers">Customers</a>
    <a href="/engagements">Engagements</a>
    <a href="/scopes">Scopes</a>
    <a href="/activity">Activity</a>
    <a href="/findings">Findings</a>
    <a href="/coverage">Coverage</a>
    <a href="/reports">Reports</a>
    <a href="/tasks">Plan task</a>
    <a href="/skills">Skills</a>
    <a href="/llm">Test LLM</a>
  </nav>
  <main>
    <h1>{{ title }}</h1>
    {% block content %}{% endblock %}
  </main>
</body>
</html>
""",
    "customers.html": """{% extends "base.html" %}
{% block content %}
<h2>Add customer</h2>
<form method="post" action="/customers">
  <label>Name <input name="name" required></label>
  <label>Description <textarea name="description" rows="3"></textarea></label>
  <label>Scope summary <textarea name="scope_summary" rows="4" required></textarea></label>
  <button type="submit">Add customer</button>
</form>
<h2>Customers</h2>
<table>
  <thead><tr><th>Name</th><th>Description</th><th>Scope summary</th><th>Created</th></tr></thead>
  <tbody>
  {% for row in rows %}
    <tr><td>{{ row.name }}</td><td>{{ row.description }}</td><td>{{ row.scope_summary }}</td><td>{{ row.created_at }}</td></tr>
  {% endfor %}
  </tbody>
</table>
{% endblock %}
""",
    "dashboard.html": """{% extends "base.html" %}
{% block content %}
<div class="cards">
  <div class="card"><strong>{{ counts.engagements }}</strong>Engagements</div>
  <div class="card"><strong>{{ counts.active_scopes }}</strong>Active scopes</div>
  <div class="card"><strong>{{ counts.open_findings }}</strong>Open findings</div>
  <div class="card"><strong>{{ counts.confirmed_findings }}</strong>Confirmed findings</div>
</div>
{% endblock %}
""",
    "engagement_form.html": """<h2>Create engagement</h2>
<form method="post" action="/engagements">
  {% if return_to %}<input type="hidden" name="return_to" value="{{ return_to }}">{% endif %}
  <label>Name <input name="name" required></label>
  <label>Description <textarea name="description" rows="3"></textarea></label>
  <label>Status
    <select name="status">
      <option value="planned" selected>Planned</option>
      <option value="active">Active</option>
      <option value="completed">Completed</option>
      <option value="archived">Archived</option>
    </select>
  </label>
  <button type="submit">Create engagement</button>
</form>
""",
    "engagements.html": """{% extends "base.html" %}
{% block content %}
{% include "engagement_form.html" %}
<h2>Existing engagements</h2>
<table>
  <thead><tr><th>Name</th><th>ID</th><th>Status</th><th>Scopes</th><th>Created</th></tr></thead>
  <tbody>
  {% for row in rows %}
    <tr><td>{{ row.name }}</td><td>{{ row.id }}</td><td>{{ row.status }}</td><td>{{ row.scope_count }}</td><td>{{ row.created_at }}</td></tr>
  {% endfor %}
  </tbody>
</table>
{% endblock %}
""",
    "scopes.html": """{% extends "base.html" %}
{% block content %}
<h2>Request scope</h2>
<form method="post" action="/scopes">
  <label>Engagement
    <select name="engagement_id" required>
    {% for row in engagements %}
      <option value="{{ row.id }}">{{ row.name }} ({{ row.id }})</option>
    {% endfor %}
    </select>
  </label>
  <label>Pattern <input name="pattern" required></label>
  <label>Type
    <select name="scope_type">
      <option value="ip">IP</option>
      <option value="cidr">CIDR</option>
      <option value="domain">Domain</option>
    </select>
  </label>
  <label>Port <input type="number" name="port" min="1" max="65535" required></label>
  <label>Reason <textarea name="reason" rows="3" required></textarea></label>
  <button type="submit">Request approval</button>
</form>
<h2>Scopes</h2>
<table>
  <thead><tr><th>Engagement</th><th>SID</th><th>Pattern</th><th>Type</th><th>Port</th><th>Status</th><th>Reason</th><th>Requested by</th><th>Decision</th><th>Actions</th></tr></thead>
  <tbody>
  {% for row in rows %}
    <tr>
      <td>{{ row.engagement_name }}</td>
      <td>{{ row.sid }}</td>
      <td>{{ row.pattern }}</td>
      <td>{{ row.scope_type }}</td>
      <td>{{ row.port if row.port is not none else "—" }}</td>
      <td>{{ row.status }}</td>
      <td>{{ row.reason }}</td>
      <td>{{ row.requested_by }}</td>
      <td>{{ row.approved_by or "—" }}{% if row.approved_at %} {{ row.approved_at }}{% endif %}</td>
      <td>
      {% if row.status == "pending_approval" and row.port is not none %}
        <form method="post" action="/scopes/{{ row.sid }}/decision">
          <input type="hidden" name="expected_pattern" value="{{ row.pattern }}">
          <input type="hidden" name="expected_scope_type" value="{{ row.scope_type }}">
          <input type="hidden" name="expected_port" value="{{ row.port }}">
          <input type="hidden" name="expected_reason" value="{{ row.reason }}">
          <button type="submit" name="decision" value="approve">Approve</button>
          <button type="submit" name="decision" value="deny">Deny</button>
        </form>
      {% else %}
        —
      {% endif %}
      </td>
    </tr>
  {% endfor %}
  </tbody>
</table>
{% endblock %}
""",
    "findings.html": """{% extends "base.html" %}
{% block content %}
<table>
  <thead><tr><th>Severity</th><th>Status</th><th>Description</th><th>Engagement</th><th>Created</th></tr></thead>
  <tbody>
  {% for row in rows %}
    <tr><td>{{ row.severity }}</td><td>{{ row.status }}</td><td>{{ row.description }}</td><td>{{ row.engagement_id }}</td><td>{{ row.created_at }}</td></tr>
  {% endfor %}
  </tbody>
</table>
{% endblock %}
""",
    "coverage.html": """{% extends "base.html" %}
{% block content %}
<table>
  <thead><tr><th>Engagement</th><th>Category</th><th>Total</th><th>Tested</th><th>Untested</th><th>Blocked</th><th>Coverage</th></tr></thead>
  <tbody>
  {% for row in rows %}
    <tr><td>{{ row.engagement_id }}</td><td>{{ row.category }}</td><td>{{ row.total_items }}</td><td>{{ row.tested_items }}</td><td>{{ row.untested_items }}</td><td>{{ row.blocked_items }}</td><td>{{ row.coverage_pct }}%</td></tr>
  {% endfor %}
  </tbody>
</table>
{% endblock %}
""",
    "task.html": """{% extends "base.html" %}
{% block content %}
{% set return_to = "/tasks" %}
{% include "engagement_form.html" %}
<h2>Plan task</h2>
<form method="get" action="/tasks/plan">
  <label>Engagement
    <select name="engagement_id" required>
    {% for row in engagements %}
      <option value="{{ row.id }}">{{ row.name }} ({{ row.id }})</option>
    {% endfor %}
    </select>
  </label>
  <label>Intent <input name="intent" required></label>
  <label>Skill
    <select name="skill_name">
      <option value="">Auto-detect</option>
      {% for skill in skills %}
        <option value="{{ skill.name }}">{{ skill.name }} ({{ skill.version }})</option>
      {% endfor %}
    </select>
  </label>
  <label>Max workers <input type="number" name="max_workers" value="3" min="1" max="3"></label>
  <button type="submit">Plan task</button>
  <button type="submit" formaction="/tasks/plan-multi">Plan with agent</button>
</form>
{% if error %}<p class="error">{{ error }}</p>{% endif %}
{% if task_json %}
  <h2>Planned tasks</h2>
  <pre>{{ task_json }}</pre>
  <p>Execution requires a registered worker and ScopeSentry.</p>
{% endif %}
{% endblock %}
""",
    "skills.html": """{% extends "base.html" %}
{% block content %}
{% if uploaded %}<p class="success">Uploaded skill: {{ uploaded }}</p>{% endif %}
{% if reviewed %}<p class="success">Review updated: {{ reviewed }}</p>{% endif %}
{% if error %}<p class="error">{{ error }}</p>{% endif %}
<h2>Upload skill</h2>
<form method="post" action="/skills/upload" enctype="multipart/form-data">
  <label>Markdown file <input type="file" name="file" accept=".md" required></label>
  <button type="submit">Upload</button>
</form>
{% if errors %}
<details class="error">
  <summary>{{ errors | length }} skill errors</summary>
  <ul>
  {% for error in errors %}
    <li>{{ error }}</li>
  {% endfor %}
  </ul>
</details>
{% endif %}
<h2>Skills</h2>
<table>
  <thead><tr><th>Name</th><th>Version</th><th>Description</th><th>Triggers</th><th>Review</th><th>Markdown</th><th>Actions</th></tr></thead>
  <tbody>
  {% for skill in skills %}
    <tr id="skill-{{ skill.name }}">
      <td>{{ skill.name }}</td>
      <td>{{ skill.version }}</td>
      <td>{{ skill.description }}</td>
      <td>{{ skill.triggers | join(', ') }}</td>
      <td data-review-cell>{{ reviews.get(skill.name, 'review') }}</td>
      <td>
        <details>
          <summary>View Markdown</summary>
          <pre class="markdown-viewer">{{ skill_files.get(skill.name, skill.content) }}</pre>
        </details>
      </td>
      <td>
        <form method="post" action="/skills/{{ skill.name }}/review" data-skill-review-form>
          <select name="status">
            <option value="review">Review</option>
            <option value="approved">Approve</option>
            <option value="rejected">Reject</option>
          </select>
          <button type="submit">Save</button>
        </form>
        <span class="success" data-review-confirmation role="status" aria-live="polite"></span>
        <span class="error" data-review-error role="alert"></span>
      </td>
    </tr>
  {% endfor %}
  </tbody>
</table>
<p>Skills are references. Execution requires a registered worker and ScopeSentry.</p>
<script>
document.querySelectorAll("[data-skill-review-form]").forEach((form) => {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const row = form.closest("tr");
    const confirmation = row.querySelector("[data-review-confirmation]");
    const errorBox = row.querySelector("[data-review-error]");
    const button = form.querySelector("button[type='submit']");
    confirmation.textContent = "";
    errorBox.textContent = "";
    button.disabled = true;
    try {
      const response = await fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        headers: {"Accept": "application/json"},
        credentials: "same-origin"
      });
      const payload = await response.json();
      if (!response.ok) {
        errorBox.textContent = payload.error || "Review update failed.";
        return;
      }
      row.querySelector("[data-review-cell]").textContent = payload.status;
      form.querySelector("select[name='status']").value = payload.status;
      confirmation.textContent = `Review updated: ${payload.skill} (${payload.status})`;
    } catch (error) {
      errorBox.textContent = "Review update failed.";
    } finally {
      button.disabled = false;
    }
  });
});
</script>
{% endblock %}
""",
    "activity.html": """{% extends "base.html" %}
{% block content %}
<h2>Workers</h2>
<table>
  <thead><tr><th>Worker</th><th>Skill</th><th>Status</th><th>Task</th><th>Last heartbeat</th><th>Detail</th></tr></thead>
  <tbody>
  {% for row in workers %}
    <tr>
      <td>{{ row.worker_id }}</td>
      <td>{{ row.skill_name }}</td>
      <td>{% if row.is_stale %}stale{% else %}{{ row.status }}{% endif %}</td>
      <td>{{ row.task_id or "—" }}</td>
      <td>{{ row.last_seen_at }}</td>
      <td>{{ row.detail or "—" }}</td>
    </tr>
  {% else %}
    <tr><td colspan="6">No worker heartbeats.</td></tr>
  {% endfor %}
  </tbody>
</table>
<h2>Tasks</h2>
<table>
  <thead><tr><th>Task</th><th>Engagement</th><th>Intent</th><th>Skill</th><th>Status</th><th>Worker</th><th>Updated</th></tr></thead>
  <tbody>
  {% for row in tasks %}
    <tr>
      <td>{{ row.task_id }}</td>
      <td>{{ row.engagement_id }}</td>
      <td>{{ row.intent }}</td>
      <td>{{ row.skill_name }}</td>
      <td>{{ row.status }}</td>
      <td>{{ row.worker_id or "—" }}</td>
      <td>{{ row.created_at }}</td>
    </tr>
  {% else %}
    <tr><td colspan="7">No tasks recorded.</td></tr>
  {% endfor %}
  </tbody>
</table>
<h2>Recent events</h2>
<table>
  <thead><tr><th>Time</th><th>Event</th><th>Task</th><th>Worker</th><th>Skill</th><th>Status</th><th>Detail</th></tr></thead>
  <tbody>
  {% for row in events %}
    <tr>
      <td>{{ row.created_at }}</td>
      <td>{{ row.event_type }}</td>
      <td>{{ row.task_id or "—" }}</td>
      <td>{{ row.worker_id or "—" }}</td>
      <td>{{ row.skill_name or "—" }}</td>
      <td>{{ row.status }}</td>
      <td>{{ row.detail or "—" }}</td>
    </tr>
  {% else %}
    <tr><td colspan="7">No activity events.</td></tr>
  {% endfor %}
  </tbody>
</table>
<p>Persistent statuses are loaded from PostgreSQL. Worker heartbeats older than 30 seconds are marked stale. <a href="/activity">Refresh</a>.</p>
{% endblock %}
""",
    "report.html": """{% extends "base.html" %}
{% block content %}
<h2>Report preview</h2>
<pre>{{ report_md }}</pre>
{% endblock %}
""",
    "llm.html": """{% extends "base.html" %}
{% block content %}
{% if error %}<p class="error">{{ error }}</p>{% endif %}
<form method="post" action="/llm/test">
  <label>Model
    <select name="model" required>
    {% for model in models %}
      <option value="{{ model }}" {% if model == selected_model %}selected{% endif %}>{{ model }}</option>
    {% endfor %}
    </select>
  </label>
  <label>Prompt <textarea name="prompt" rows="6" required>{{ prompt }}</textarea></label>
  <button type="submit">Run test</button>
</form>
{% if response %}<h2>Response</h2><pre>{{ response }}</pre>{% endif %}
<p>Calls local Ollama only.</p>
{% endblock %}
""",
}

env = Environment(loader=DictLoader(TEMPLATES), autoescape=True)
security = HTTPBasic()


def render(template_name: str, status_code: int = 200, **context) -> HTMLResponse:
    return HTMLResponse(
        env.get_template(template_name).render(**context),
        status_code=status_code,
    )


def fetch_all(query: str, params: tuple = ()) -> list[dict]:
    database_url = os.environ.get("DATABASE_URL", "postgresql:///hugin")
    with psycopg.connect(database_url) as conn:
        conn.row_factory = dict_row
        return conn.execute(query, params).fetchall()


def execute(query: str, params: tuple = ()) -> int:
    database_url = os.environ.get("DATABASE_URL", "postgresql:///hugin")
    with psycopg.connect(database_url) as conn:
        rowcount = conn.execute(query, params).rowcount
        conn.commit()
        return rowcount


def normalize_scope_pattern(pattern: str, scope_type: str) -> str:
    pattern = pattern.strip()
    if not pattern:
        raise ValueError("Scope pattern is required")
    if scope_type == "ip":
        try:
            return str(ipaddress.ip_address(pattern))
        except ValueError as exc:
            raise ValueError("Invalid IP address") from exc
    if scope_type == "cidr":
        try:
            return str(ipaddress.ip_network(pattern, strict=True))
        except ValueError as exc:
            raise ValueError("Invalid CIDR network") from exc
    if scope_type == "domain":
        if any(char.isspace() for char in pattern) or "/" in pattern:
            raise ValueError("Invalid domain pattern")
        return pattern
    raise ValueError("Invalid scope type")


def skills_directory() -> Path:
    return Path(os.environ.get("HUGIN_SKILLS_DIR", "skills"))


def review_store() -> SkillReviewStore:
    return SkillReviewStore(skills_directory() / "review.json")


def approved_skills(library: SkillLibrary) -> list:
    store = review_store()
    return [skill for skill in library.all() if store.is_approved(skill.name)]


def ollama_base_url() -> str:
    return os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")


def ollama_models() -> list[str]:
    try:
        response = httpx.get(f"{ollama_base_url()}/api/tags", timeout=5)
        response.raise_for_status()
        return [model["name"] for model in response.json().get("models", [])]
    except (httpx.HTTPError, ValueError, KeyError):
        return []


def run_llm_test(model: str, prompt: str) -> str:
    config = TierConfig(
        base_url=f"{ollama_base_url()}/v1",
        model=model,
        role="GUI_Test",
        timeout_ms=120000,
        temperature=0.2,
    )
    client = OllamaClient()
    try:
        return client.chat_completion(config, [{"role": "user", "content": prompt}])
    finally:
        client.close()


def planner_config() -> TierConfig:
    return TierConfig(
        base_url=f"{ollama_base_url()}/v1",
        model=os.environ.get("HUGIN_PLANNER_MODEL", "gemma4:latest"),
        role="Planning_Agent",
        timeout_ms=120000,
        temperature=0.2,
    )


def build_report(rows: list[dict]) -> str:
    lines = ["# Pentest Report", "", "## Findings", ""]
    if not rows:
        lines.append("No confirmed findings.")
    for row in rows:
        lines.extend(
            [
                f"### {row['description']}",
                "",
                f"- Severity: {row['severity']}",
                f"- Evidence: {row['verification_ref'] or 'N/A'}",
                f"- Asset: {row['asset_value'] or 'N/A'}",
                "",
            ]
        )
    lines.extend(
        [
            "## Impact",
            "",
            "[Operator to complete]",
            "",
            "## Remediation",
            "",
            "[Operator to complete]",
            "",
            "## Company solutions",
            "",
            "[Operator to complete]",
            "",
        ]
    )
    return "\n".join(lines)


def render_skills(status_code: int = 200, **context) -> HTMLResponse:
    library = SkillLibrary(skills_directory())
    store = review_store()
    skills = library.all()
    skill_files = {}
    for skill in skills:
        try:
            skill_files[skill.name] = skill.path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            skill_files[skill.name] = skill.content
    return render(
        "skills.html",
        title="Skills",
        skills=skills,
        skill_files=skill_files,
        reviews={skill.name: store.status(skill.name) for skill in skills},
        errors=library.errors,
        status_code=status_code,
        **context,
    )


def authenticate(credentials: HTTPBasicCredentials = Depends(security)) -> str:
    expected_username = os.environ.get("HUGIN_GUI_USERNAME", "operator")
    expected_password = os.environ.get("HUGIN_GUI_PASSWORD")
    if not expected_password:
        raise HTTPException(status_code=500, detail="HUGIN_GUI_PASSWORD is not set")
    valid_username = secrets.compare_digest(credentials.username, expected_username)
    valid_password = secrets.compare_digest(credentials.password, expected_password)
    if not (valid_username and valid_password):
        raise HTTPException(
            status_code=401,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username


def telemetry_store() -> TelemetryStore:
    return PostgresTelemetryStore()


app = FastAPI(title="Hugin Operator GUI", dependencies=[Depends(authenticate)])
worker_app = FastAPI(title="Hugin Worker Telemetry")


@worker_app.post("/heartbeats", status_code=204)
def worker_heartbeat(payload: HeartbeatRequest, request: Request) -> Response:
    expected_token = os.environ.get("HUGIN_WORKER_TOKEN")
    supplied_token = request.headers.get("x-hugin-worker-token", "")
    if not expected_token or not secrets.compare_digest(supplied_token, expected_token):
        raise HTTPException(status_code=401, detail="Invalid worker token")
    telemetry_store().record_heartbeat(
        payload.worker_id,
        payload.skill_name,
        payload.status,
        str(payload.task_id) if payload.task_id else None,
        payload.detail,
    )
    return Response(status_code=204)


app.mount("/worker-api", worker_app)


@app.get("/", response_class=HTMLResponse)
def dashboard() -> HTMLResponse:
    counts = fetch_all(DASHBOARD_QUERY)[0]
    return render("dashboard.html", title="Dashboard", counts=counts)


def activity_data() -> dict:
    return {
        "tasks": fetch_all(ACTIVITY_TASKS_QUERY),
        "workers": fetch_all(WORKER_HEARTBEATS_QUERY),
        "events": fetch_all(ACTIVITY_EVENTS_QUERY),
    }


@app.get("/activity", response_class=HTMLResponse)
def activity_page() -> HTMLResponse:
    return render("activity.html", title="Activity", **activity_data())


@app.get("/api/activity")
def activity_api() -> dict:
    return activity_data()


@app.get("/customers", response_class=HTMLResponse)
def customers_page() -> HTMLResponse:
    return render("customers.html", title="Customers", rows=fetch_all(CUSTOMERS_QUERY))


@app.post("/customers", response_class=HTMLResponse)
def create_customer(
    name: str = Form(...),
    description: str = Form(""),
    scope_summary: str = Form(...),
) -> HTMLResponse:
    execute(INSERT_CUSTOMER_QUERY, (name, description, scope_summary))
    return RedirectResponse(url="/customers", status_code=303)


@app.get("/engagements", response_class=HTMLResponse)
def engagements() -> HTMLResponse:
    return render("engagements.html", title="Engagements", rows=fetch_all(ENGAGEMENTS_QUERY))


@app.post("/engagements", response_class=HTMLResponse)
def create_engagement(
    name: str = Form(...),
    description: str = Form(""),
    status: str = Form("planned"),
    return_to: str = Form(""),
) -> HTMLResponse:
    name = name.strip()
    description = description.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Engagement name is required")
    if status not in ENGAGEMENT_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid engagement status")
    execute(INSERT_ENGAGEMENT_QUERY, (name, description, status))
    destination = "/tasks" if return_to == "/tasks" else "/engagements"
    return RedirectResponse(url=destination, status_code=303)


@app.get("/scopes", response_class=HTMLResponse)
def scopes_page() -> HTMLResponse:
    return render(
        "scopes.html",
        title="Scopes",
        engagements=fetch_all(ENGAGEMENTS_QUERY),
        rows=fetch_all(SCOPES_QUERY),
    )


@app.post("/scopes", response_class=HTMLResponse)
def create_scope(
    engagement_id: str = Form(...),
    pattern: str = Form(...),
    scope_type: str = Form(...),
    port: int = Form(...),
    reason: str = Form(...),
    user: str = Depends(authenticate),
) -> HTMLResponse:
    if scope_type not in SCOPE_TYPES:
        raise HTTPException(status_code=400, detail="Invalid scope type")
    reason = reason.strip()
    if not reason:
        raise HTTPException(status_code=400, detail="Scope reason is required")
    if not 1 <= port <= 65535:
        raise HTTPException(status_code=400, detail="Port must be between 1 and 65535")
    try:
        pattern = normalize_scope_pattern(pattern, scope_type)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    inserted = execute(
        INSERT_SCOPE_QUERY,
        (pattern, scope_type, port, user, reason, engagement_id),
    )
    if inserted != 1:
        raise HTTPException(status_code=400, detail="Unknown engagement")
    return RedirectResponse(url="/scopes", status_code=303)


@app.post("/scopes/{sid}/decision", response_class=HTMLResponse)
def decide_scope(
    sid: str,
    decision: str = Form(...),
    expected_pattern: str = Form(...),
    expected_scope_type: str = Form(...),
    expected_port: int = Form(...),
    expected_reason: str = Form(...),
    user: str = Depends(authenticate),
) -> HTMLResponse:
    if decision not in {"approve", "deny"}:
        raise HTTPException(status_code=400, detail="Invalid scope decision")
    if not 1 <= expected_port <= 65535:
        raise HTTPException(status_code=400, detail="Invalid scope port")
    status = "active" if decision == "approve" else "denied"
    updated = execute(
        UPDATE_SCOPE_DECISION_QUERY,
        (
            status,
            user,
            sid,
            expected_pattern,
            expected_scope_type,
            expected_port,
            expected_reason,
        ),
    )
    if updated != 1:
        raise HTTPException(
            status_code=409,
            detail="Scope is no longer pending or the request changed",
        )
    return RedirectResponse(url="/scopes", status_code=303)


@app.get("/findings", response_class=HTMLResponse)
def findings() -> HTMLResponse:
    return render("findings.html", title="Findings", rows=fetch_all(FINDINGS_QUERY))


@app.get("/coverage", response_class=HTMLResponse)
def coverage() -> HTMLResponse:
    return render("coverage.html", title="Coverage", rows=fetch_all(COVERAGE_QUERY))


@app.get("/reports", response_class=HTMLResponse)
def reports_page() -> HTMLResponse:
    return render(
        "report.html",
        title="Reports",
        report_md=build_report(fetch_all(REPORT_QUERY)),
    )


@app.get("/skills", response_class=HTMLResponse)
def skills_page(uploaded: str | None = None, reviewed: str | None = None) -> HTMLResponse:
    return render_skills(uploaded=uploaded, reviewed=reviewed)


@app.post("/skills/upload", response_class=HTMLResponse)
async def upload_skill(file: UploadFile = File(...)):
    filename = Path(file.filename or "").name
    if not filename.endswith(".md"):
        return render_skills(error="Only .md files are allowed.", status_code=400)

    content = await file.read()
    if len(content) > MAX_SKILL_BYTES:
        return render_skills(error="Skill file is too large.", status_code=400)
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        return render_skills(error="Skill file must be UTF-8 text.", status_code=400)

    try:
        skill = parse_skill(text, filename)
    except ValueError as exc:
        return render_skills(error=str(exc), status_code=400)

    directory = skills_directory()
    library = SkillLibrary(directory)
    if library.get(skill.name) is not None:
        return render_skills(error=f"Skill '{skill.name}' already exists.", status_code=400)

    target_dir = directory / skill.name
    target = target_dir / "SKILL.md"
    if target.exists():
        return render_skills(error=f"Skill file for '{skill.name}' already exists.", status_code=400)

    target_dir.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return RedirectResponse(url=f"/skills?uploaded={skill.name}", status_code=303)


@app.get("/llm", response_class=HTMLResponse)
def llm_page() -> HTMLResponse:
    models = ollama_models()
    error = None if models else "No Ollama models found. Is Ollama running?"
    return render(
        "llm.html",
        title="Test LLM",
        models=models,
        prompt="Reply with OK",
        selected_model=models[0] if models else "",
        error=error,
    )


@app.post("/llm/test", response_class=HTMLResponse)
def llm_test(model: str = Form(...), prompt: str = Form(...)) -> HTMLResponse:
    models = ollama_models()
    if model not in models:
        return render(
            "llm.html",
            title="Test LLM",
            models=models,
            prompt=prompt,
            selected_model=model,
            error="Selected model is not installed.",
        )
    try:
        response_text = run_llm_test(model, prompt)
    except Exception as exc:
        return render(
            "llm.html",
            title="Test LLM",
            models=models,
            prompt=prompt,
            selected_model=model,
            error=str(exc),
        )
    return render(
        "llm.html",
        title="Test LLM",
        models=models,
        prompt=prompt,
        selected_model=model,
        response=response_text,
    )


@app.post("/skills/{skill_name}/review", response_class=HTMLResponse)
def review_skill(
    skill_name: str,
    request: Request,
    status: str = Form(...),
    user: str = Depends(authenticate),
) -> Response:
    wants_json = "application/json" in request.headers.get("accept", "")
    if SkillLibrary(skills_directory()).get(skill_name) is None:
        if wants_json:
            return JSONResponse(
                {"error": f"Unknown skill '{skill_name}'."}, status_code=404
            )
        return render_skills(error=f"Unknown skill '{skill_name}'.", status_code=404)
    try:
        review_store().set_status(skill_name, status, approved_by=user)
    except ValueError as exc:
        if wants_json:
            return JSONResponse({"error": str(exc)}, status_code=400)
        return render_skills(error=str(exc), status_code=400)
    if wants_json:
        return JSONResponse(
            {"skill": skill_name, "status": status, "reviewed_by": user}
        )
    return RedirectResponse(
        url=f"/skills?reviewed={skill_name}#skill-{skill_name}", status_code=303
    )


@app.get("/tasks/plan-multi", response_class=HTMLResponse)
def plan_tasks_with_agent(
    engagement_id: str,
    intent: str,
    max_workers: int = 3,
) -> HTMLResponse:
    engagements = fetch_all(ENGAGEMENTS_QUERY)
    library = SkillLibrary(skills_directory())
    scope_rows = fetch_all(ACTIVE_SCOPES_QUERY, (engagement_id,))
    if not scope_rows:
        return render(
            "task.html",
            title="Plan task",
            engagements=engagements,
            skills=approved_skills(library),
            error="No active approved scope for this engagement.",
        )

    scopes = [
        ScopeEntry(
            sid=str(row["sid"]),
            engagement_id=engagement_id,
            pattern=row["pattern"],
            scope_type=row["scope_type"],
            port=row.get("port"),
            status=row["status"],
        )
        for row in scope_rows
    ]
    client = OllamaClient()
    try:
        agent = PlanningAgent(
            Orchestrator(library, telemetry=telemetry_store()),
            client,
            planner_config(),
        )
        tasks = agent.plan(intent, engagement_id, scopes, max_workers=max_workers)
    except (ApprovalRequired, ValueError, KeyError, httpx.HTTPError) as exc:
        return render(
            "task.html",
            title="Plan task",
            engagements=engagements,
            skills=approved_skills(library),
            error=str(exc),
        )
    finally:
        client.close()

    task_json = json.dumps(
        [task.model_dump() for task in tasks],
        indent=2,
        default=str,
    )
    return render(
        "task.html",
        title="Plan task",
        engagements=engagements,
        skills=approved_skills(library),
        task_json=task_json,
    )


@app.get("/tasks", response_class=HTMLResponse)
def task_form() -> HTMLResponse:
    return render(
        "task.html",
        title="Plan task",
        engagements=fetch_all(ENGAGEMENTS_QUERY),
        skills=approved_skills(SkillLibrary(skills_directory())),
    )


@app.get("/tasks/plan", response_class=HTMLResponse)
def plan_task(engagement_id: str, intent: str, skill_name: str = "") -> HTMLResponse:
    engagements = fetch_all(ENGAGEMENTS_QUERY)
    library = SkillLibrary(skills_directory())
    scope_rows = fetch_all(ACTIVE_SCOPES_QUERY, (engagement_id,))
    if not scope_rows:
        return render(
            "task.html",
            title="Plan task",
            engagements=engagements,
            skills=approved_skills(library),
            error="No active approved scope for this engagement.",
        )

    scopes = [
        ScopeEntry(
            sid=str(row["sid"]),
            engagement_id=engagement_id,
            pattern=row["pattern"],
            scope_type=row["scope_type"],
            port=row.get("port"),
            status=row["status"],
        )
        for row in scope_rows
    ]
    try:
        task = Orchestrator(library, telemetry=telemetry_store()).plan_task(
            intent=intent,
            engagement_id=engagement_id,
            active_scopes=scopes,
            skill_name=skill_name or None,
        )
    except (ApprovalRequired, ValueError, KeyError) as exc:
        return render(
            "task.html",
            title="Plan task",
            engagements=engagements,
            skills=approved_skills(library),
            error=str(exc),
        )

    return render(
        "task.html",
        title="Plan task",
        engagements=engagements,
        skills=approved_skills(library),
        task_json=task.model_dump_json(indent=2),
    )
