# Handover: Hugin

## Formål og afgrænsning

Hugin er et local-first, operator-in-the-loop framework til uddannelsesmæssig sikkerhedstræning. Repositoryet indeholder den defensive kontrolplan: scope-håndhævelse, godkendelse, audit, findings/evidence, coverage og lokal LLM-orchestration.

Der er bevidst ikke implementeret offensive værktøjer, exploitation-teknikker eller payloads.

## Repository og leverancer

- [PR #1](https://github.com/Ulreg/hugin/pull/1): initielt framework med database, proxy, orchestrator, skills, tests og dokumentation. Merged.
- [PR #2](https://github.com/Ulreg/hugin/pull/2): Tier 3 prefilter integreret i error classification. Merged.
- Hovedbranch: `main`.

## Arkitektur

### `db/schema.sql`

PostgreSQL-schema med:

- `engagements`
- `scope_registry` med scope-state machine: `requested`, `pending_approval`, `active`, `denied`, `revoked`
- `pending_nonces` til WebAuthn-approval-challenges
- `audit_logs`
- `findings`
- `evidence`
- `raw_logs`
- `coverage_items`
- Viewet `engagement_coverage`

Deferred constraint triggers forhindrer, at en finding bliver `confirmed` uden verificeret evidens bundet til samme scope.

### `proxy/`

Go-baseret ScopeSentry forward proxy:

- mTLS med CA-verificerede klientcertifikater
- scope-URI SANs i worker-certifikater
- DNS-resolution i proxyen
- domæne- og IP/CIDR-kontrol
- HTTP- og CONNECT-håndtering
- JSONL-audit af tilladte og afviste forbindelser
- Standard lytteadresse: `127.0.0.1:8443`

Proxyen er fail-closed ved ukendte, inactive eller revoked scopes, manglende certifikater og scopes fra forskellige engagements.

### `orchestrator/`

Python-pakke `hugin` med:

- `config.py`: tier-konfiguration
- `llm.py`: Ollama-client og TierRouter
- `skills.py`: runtime skill-library
- `ca.py`: intern CA og worker-certifikater
- `approvals.py`: WebAuthn-challenges og nonce-store
- `orchestration.py`: task planning og worker-dispatch

LLM-tiers:

- Tier 1: hovedreasoning-model
- Tier 2: triage/classification
- Tier 3: prefilter

Tier 2 og Tier 3 fejler åbent tilbage til Tier 1 ved fejl, ugyldige svar eller lav konfidens. `classify_error()` kan returnere `not_an_error`, når Tier 3 med høj konfidens afgør, at output ikke er en fejl.

### `skills/`

Markdown-skills med YAML frontmatter loads runtime uden rebuild. Eksempler: `log-review` og `template-skill`.

### `docs/` og `examples/`

- `docs/architecture.md`: arkitektur
- `docs/network-policy.md`: netværksisoleringskrav
- `examples/router-config.json`: Ollama-tier-konfiguration
- `examples/scopes.json`: eksempel på scope-registry

## Verificeret status

- Go tests og `go vet`: bestået.
- Python tests efter PR #2: `16 passed`.
- SQL-schema: parsert med `pglast`.
- Manuelle PostgreSQL-tests:
  - `confirmed` uden evidens afvises.
  - `confirmed` med verificeret evidens accepteres.
  - `engagement_coverage` beregner korrekte tal og procent.
- Lokal end-to-end-test:
  - Proxy returnerer `ALLOWED` og `DENIED` korrekt.
  - mTLS virker med både OpenSSL- og Python-udstedte certifikater.
  - Ollama modeller `gemma4:latest` og `tinyllama:latest` virker.
  - TierRouter classifier errors og feiler åbent til Tier 1.
  - Skill hot-reload virker.
  - Orchestrator planlægger tasks og kræver aktivt scope.

## Referencemiljø til lokal test

Følgende blev brugt under udviklingen:

- PostgreSQL database: `hugin`
- Ollama: `127.0.0.1:11434`
- Installerede modeller: `gemma4:latest`, `tinyllama:latest`
- Router-config: `/tmp/hugin-router-config.json`
- Proxy: `127.0.0.1:8443`
- Scope-fil: `/tmp/hugin-scopes-local.json`
- Audit: `/tmp/hugin-audit.jsonl`
- OpenSSL-testcertifikater: `/tmp/hugin-certs`
- Python CA-testcertifikater: `/tmp/hugin-python-ca`
- Lokal webserver: `/tmp/hugin-webroot` på `127.0.0.1:8080`

`/tmp`-filer er midlertidige og skal ikke committes. Private keys og adgangskoder må ikke gemmes i repositoryet.

## Vigtige designbeslutninger

- En hostname kræver både godkendt domæne og godkendt IP/CIDR for alle resolverede IP-adresser.
- Worker-certifikater binder task til scope-SIDs via `scope://` URI SANs.
- WebAuthn-challenges binder til canonicaliseret scope-request og er single-use.
- Findings kan kun blive `confirmed` med verificeret evidens i databasen.
- Skills er instructor-maintained references og kræver ikke ændringer i agentkoden.

## Kendte begrænsninger og åbne punkter

- `DuplicateTriage` kræver `matched_finding_id` ved `duplicate`. En lokal model udelod feltet og udløste `ValidationError`. Der skal træffes beslutning om at relaxe validatoren eller håndtere det som `ambiguous`.
- Reel WebAuthn-verifikation med hardware security key er ikke testet lokalt; unit tests bruger fake server.
- Netværksnamespacing/iptables-isolering er dokumenteret, men ikke implementeret og testet som deployment.
- Der findes ikke én samlet startkommando, docker-compose eller CI-workflow endnu.
- Firefox kan ikke bruges direkte med mTLS-proxyen; brug `curl` med proxy- og certifikatflags.
- `evidence.verified_at` er `NOT NULL`, så evidensrækker er verificeret per definition.

## Næste skridt

1. Beslut håndtering af `DuplicateTriage.matched_finding_id`.
2. Test WebAuthn-godkendelse med hardware security key.
3. Tilføj docker-compose, startscript og CI.
4. Implementér netværksisolering for task-containere.
5. Integrér findings/evidence med orchestrator-worker flows.

## Nyttige kommandoer

```bash
cd orchestrator
PYTHONPATH=. pytest -q

cd ../proxy
go test ./...
go vet ./...
```

Databaseschema:

```bash
createdb hugin
psql -d hugin -f db/schema.sql
```
