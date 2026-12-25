# hugin

Local-first orchestration and safety controls for an educational, operator-in-the-loop security training framework.

## Contents

- PostgreSQL schema with scope approvals, audit logs, findings, verified evidence, and coverage reporting.
- Go ScopeSentry proxy with mTLS, DNS resolution, domain/IP/CIDR checks, and JSONL audit output.
- Python orchestrator with local Ollama tier routing, internal CA, WebAuthn approvals, skill loading, and task planning.
- Runtime skill library for instructor-maintained references.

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

## Safety model

- Only active, operator-approved scope entries are accepted.
- A hostname must match an approved domain and every resolved IP must match an approved IP/CIDR.
- Worker certificates are short-lived and signed by an internal CA.
- WebAuthn approval challenges are bound to the exact scope request and are single-use.
- Findings cannot become `confirmed` without verified evidence in the database.
- LLM triage fails open to the main model on errors or low confidence.
