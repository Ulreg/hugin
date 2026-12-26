# hugin

Local-first orchestration and safety controls for an educational, operator-in-the-loop security training framework.

## Contents

- PostgreSQL schema with scope approvals, audit logs, findings, verified evidence, and coverage reporting.
- Go ScopeSentry proxy with mTLS, DNS resolution, domain/IP/CIDR checks, and JSONL audit output.
- Python orchestrator with local Ollama tier routing, internal CA, WebAuthn approvals, skill loading, and task planning.
- Runtime skill library for instructor-maintained references.
- Local FastAPI operator GUI for engagements, findings, coverage, and task planning.

## Quick start

Requirements: Go 1.22+, Python 3.11+, PostgreSQL 14+, and Ollama.

```bash
createdb hugin
psql -d hugin -f db/schema.sql

cd orchestrator
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'
pytest -q

cd ../proxy
go test ./...
```

Example configuration is in `examples/`. The proxy defaults to `127.0.0.1:8443`; do not expose it publicly. Task containers must have no direct egress route and must use the proxy as described in `docs/network-policy.md`.

If the database already exists, skip `createdb` and `db/schema.sql`, and apply migrations instead:

```bash
psql -d hugin -f db/migrations/001_customers.sql
psql -d hugin -f db/migrations/002_scope_ports.sql
psql -d hugin -f db/migrations/003_agent_telemetry.sql
```

## Operator GUI (first version)

The GUI is a local management interface for customers, engagements, scopes, findings, coverage, task planning, skill management, and reports. The Engagements and Plan task pages include a form for creating engagements. The Scopes page can request a scope and record an authenticated operator's Approve/Deny decision bound to the exact pending scope. Creating an engagement or requesting a scope does not approve scope or start network execution. The GUI does not execute network tools directly. The Skills page can upload and validate Markdown skills, read each complete SKILL.md in a scrollable viewer, and update review status without reloading the page; approved skills then become available in Plan task. All skills require approval before use; review state is stored in `HUGIN_SKILLS_DIR/review.json`. The planning agent can create up to three tasks using approved skills. The Reports page provides a safe report template with findings, evidence, impact, remediation, and company solutions. The LLM test page calls local Ollama models directly.

```bash
cd orchestrator
. .venv/bin/activate
cd ..

export HUGIN_GUI_PASSWORD='choose-a-local-password'
export DATABASE_URL='postgresql:///hugin'
export HUGIN_SKILLS_DIR="$PWD/skills"

PYTHONPATH=orchestrator uvicorn hugin.gui:app --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) with username `operator` (or `HUGIN_GUI_USERNAME`) and the chosen password. Keep the GUI on loopback; do not expose it publicly. Uploaded skills are written to `HUGIN_SKILLS_DIR`; use a persistent mounted directory for production.

## Agent activity and worker telemetry

Apply `db/migrations/003_agent_telemetry.sql` to an existing database. The authenticated **Activity** page shows persistent task status events, recent events, and worker heartbeats; `/api/activity` provides the same data as JSON. Worker rows older than 30 seconds are marked `stale`.

Workers can report heartbeats to `POST /worker-api/heartbeats` with the `X-Hugin-Worker-Token` header matching `HUGIN_WORKER_TOKEN` and a JSON body containing `worker_id`, `skill_name`, `status` (`idle`, `running`, `error`, or `stopped`), and optional `task_id` and `detail`. The endpoint does not expose the token in logs or responses. Set `HUGIN_TELEMETRY_ENABLED=1` on worker hosts that construct `Orchestrator` directly to persist task lifecycle events through `DATABASE_URL`; without the opt-in, the default orchestrator uses a no-op store so tests and planning do not require telemetry tables. GUI planning and the worker heartbeat API use the configured PostgreSQL store and require migration `003_agent_telemetry.sql`.

## Safety model

- Only active, operator-approved scope entries with an explicit destination port are accepted.
- A hostname must match an approved domain and every resolved IP must match an approved IP/CIDR; the destination port must also match the approved socket.
- Scope entries without a port are denied until reviewed and assigned a port.
- Worker certificates are short-lived and signed by an internal CA.
- GUI scope decisions use the authenticated operator's Basic Auth identity and an explicit confirmation bound to the exact pending scope.
- Standalone WebAuthn approval challenges are bound to the exact scope request and are single-use.
- Findings cannot become `confirmed` without verified evidence in the database.
- LLM triage fails open to the main model on errors or low confidence.
