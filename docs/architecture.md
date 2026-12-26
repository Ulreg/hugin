# Hugin architecture

Hugin is a local-first orchestration and safety framework. The repository currently implements the defensive control plane; it does not include offensive tool implementations.

## Components

- `db/schema.sql`: PostgreSQL persistence for engagements, scope approvals, nonces, audit events, agent activity, worker heartbeats, findings, evidence, and coverage.
- `proxy/`: Go mTLS forward proxy with DNS resolution and scope enforcement at the proxy.
- `orchestrator/`: Python package for Ollama tier routing, internal CA issuance, WebAuthn approvals, skill loading, and task orchestration.
- `skills/`: instructor-maintained Markdown references loaded at runtime.

## Approval flow

A scope starts as `requested` or `pending_approval`. An operator decision moves it to `active` or `denied`. Revocation moves an active scope to `revoked`. The GUI scope workflow uses the authenticated operator's Basic Auth identity and an explicit Approve/Deny confirmation bound to the pending row's exact pattern, type, port, and reason. The separate WebAuthn helpers remain available for hardware-key approval flows. The proxy only accepts `active` entries with an explicit destination port and fails closed on unknown or inactive scopes, malformed certificates, portless scopes, and mixed-engagement certificates. The port is included in the canonical WebAuthn scope request so approval cannot be transferred to a different socket.

## Agent telemetry

When `HUGIN_TELEMETRY_ENABLED=1`, the orchestrator appends task lifecycle events (`ready`, `running`, `completed`, and `failed`) to `activity_events`. GUI planning and the worker heartbeat API use the configured PostgreSQL telemetry store and require migration `003_agent_telemetry.sql`. Workers can periodically report `idle`, `running`, `error`, or `stopped` heartbeats through the token-protected `/worker-api/heartbeats` endpoint. The current heartbeat is upserted in `worker_heartbeats`, while every heartbeat remains in the activity log. The Activity page derives each task's current status from its newest task event and marks heartbeats older than 30 seconds as `stale`.

## Network enforcement

Task containers must not have a direct route to external networks. All egress must pass through the ScopeSentry proxy. The proxy resolves DNS itself, requires an active domain match for hostnames, requires every resolved IP to match an active IP or CIDR entry before dialing, and requires the destination port to match the approved scope entry. Audit events include the requested `target_port`.

## Findings and evidence

A finding can only become `confirmed` when the database finds verified evidence bound to the same scope. The constraint is deferred so a transaction can insert a finding, add evidence, and confirm it before commit.

## Coverage

`coverage_items` records tested and untested assets by category. The `engagement_coverage` view reports totals, tested counts, gaps, and coverage percentage per engagement and category.
