import os
import secrets
from pathlib import Path

import psycopg
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from jinja2 import DictLoader, Environment
from psycopg.rows import dict_row

from .orchestration import ApprovalRequired, Orchestrator, ScopeEntry
from .skills import SkillLibrary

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

ACTIVE_SCOPES_QUERY = """
SELECT sid, pattern, scope_type, status
FROM scope_registry
WHERE engagement_id = %s AND status = 'active'
ORDER BY pattern
"""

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
    pre { background: #f4f4f4; padding: 1rem; overflow: auto; }
    label { display: block; margin: .7rem 0; }
    input, select { display: block; margin-top: .25rem; min-width: 280px; }
  </style>
</head>
<body>
  <nav>
    <a href="/">Dashboard</a>
    <a href="/engagements">Engagements</a>
    <a href="/findings">Findings</a>
    <a href="/coverage">Coverage</a>
    <a href="/tasks">Plan task</a>
  </nav>
  <main>
    <h1>{{ title }}</h1>
    {% block content %}{% endblock %}
  </main>
</body>
</html>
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
    "engagements.html": """{% extends "base.html" %}
{% block content %}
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
<form method="get" action="/tasks/plan">
  <label>Engagement
    <select name="engagement_id" required>
    {% for row in engagements %}
      <option value="{{ row.id }}">{{ row.name }} ({{ row.id }})</option>
    {% endfor %}
    </select>
  </label>
  <label>Intent <input name="intent" required></label>
  <label>Skill name (optional) <input name="skill_name"></label>
  <button type="submit">Plan task</button>
</form>
{% if error %}<p class="error">{{ error }}</p>{% endif %}
{% if task_json %}
  <h2>Planned task</h2>
  <pre>{{ task_json }}</pre>
  <p>Execution requires a registered worker and ScopeSentry.</p>
{% endif %}
{% endblock %}
""",
}

env = Environment(loader=DictLoader(TEMPLATES), autoescape=True)
security = HTTPBasic()


def render(template_name: str, **context) -> HTMLResponse:
    return HTMLResponse(env.get_template(template_name).render(**context))


def fetch_all(query: str, params: tuple = ()) -> list[dict]:
    database_url = os.environ.get("DATABASE_URL", "postgresql:///hugin")
    with psycopg.connect(database_url) as conn:
        conn.row_factory = dict_row
        return conn.execute(query, params).fetchall()


def skills_directory() -> Path:
    return Path(os.environ.get("HUGIN_SKILLS_DIR", "skills"))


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


app = FastAPI(title="Hugin Operator GUI", dependencies=[Depends(authenticate)])


@app.get("/", response_class=HTMLResponse)
def dashboard() -> HTMLResponse:
    counts = fetch_all(DASHBOARD_QUERY)[0]
    return render("dashboard.html", title="Dashboard", counts=counts)


@app.get("/engagements", response_class=HTMLResponse)
def engagements() -> HTMLResponse:
    return render("engagements.html", title="Engagements", rows=fetch_all(ENGAGEMENTS_QUERY))


@app.get("/findings", response_class=HTMLResponse)
def findings() -> HTMLResponse:
    return render("findings.html", title="Findings", rows=fetch_all(FINDINGS_QUERY))


@app.get("/coverage", response_class=HTMLResponse)
def coverage() -> HTMLResponse:
    return render("coverage.html", title="Coverage", rows=fetch_all(COVERAGE_QUERY))


@app.get("/tasks", response_class=HTMLResponse)
def task_form() -> HTMLResponse:
    return render(
        "task.html",
        title="Plan task",
        engagements=fetch_all(ENGAGEMENTS_QUERY),
    )


@app.get("/tasks/plan", response_class=HTMLResponse)
def plan_task(engagement_id: str, intent: str, skill_name: str = "") -> HTMLResponse:
    engagements = fetch_all(ENGAGEMENTS_QUERY)
    scope_rows = fetch_all(ACTIVE_SCOPES_QUERY, (engagement_id,))
    if not scope_rows:
        return render(
            "task.html",
            title="Plan task",
            engagements=engagements,
            error="No active approved scope for this engagement.",
        )

    scopes = [
        ScopeEntry(
            sid=str(row["sid"]),
            engagement_id=engagement_id,
            pattern=row["pattern"],
            scope_type=row["scope_type"],
            status=row["status"],
        )
        for row in scope_rows
    ]
    try:
        task = Orchestrator(SkillLibrary(skills_directory())).plan_task(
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
            error=str(exc),
        )

    return render(
        "task.html",
        title="Plan task",
        engagements=engagements,
        task_json=task.model_dump_json(indent=2),
    )
