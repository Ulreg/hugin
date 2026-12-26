# Handover: Hugin

## Formål og afgrænsning

Hugin er et local-first, operator-in-the-loop framework til uddannelsesmæssig sikkerhedstræning. Repositoryet indeholder hovedsageligt den defensive kontrolplan: scope-håndhævelse, godkendelse, audit, findings/evidence, coverage, lokal LLM-orchestration og en operator-GUI.

Kernframeworket implementerer ikke offensive værktøjer, exploitation-teknikker eller payloads. Tredjeparts-skills kan uploades som referencemateriale, men de er ikke automatisk godkendt eller udført. Alle skills skal igennem review-gaten, og task-udførelse kræver desuden en registreret worker og ScopeSentry.

Der er ikke udført scanning eller test mod eksterne kundedomæner som en del af udviklingen.

## Status på `main`

Ved denne opdatering var `origin/main` på merge-commit `e470d7e` (PR #18 er merged). Persistent agent-aktivitet/worker-telemetri er implementeret; standard-Orchestrator kræver nu eksplicit `HUGIN_TELEMETRY_ENABLED=1`, så tests ikke utilsigtet kræver telemetritabeller. Den lokale proxytest og fuld worker-deployment afventer stadig.

- [PR #1](https://github.com/Ulreg/hugin/pull/1): initielt framework med database, proxy, orchestrator, skills, tests og dokumentation. Merged.
- [PR #2](https://github.com/Ulreg/hugin/pull/2): Tier 3 prefilter integreret i error classification. Merged.
- [PR #3](https://github.com/Ulreg/hugin/pull/3): projekt-handover. Merged.
- [PR #4](https://github.com/Ulreg/hugin/pull/4): valideret skill-framework. Merged.
- [PR #5](https://github.com/Ulreg/hugin/pull/5): skill-referencer sendt med orchestration tasks. Merged.
- [PR #6](https://github.com/Ulreg/hugin/pull/6): lokal operator-web-GUI. Merged.
- [PR #7](https://github.com/Ulreg/hugin/pull/7): skill-upload i GUI'en. Merged.
- [PR #8](https://github.com/Ulreg/hugin/pull/8): ugyldige skill-filer håndteres som synlige fejl. Merged.
- [PR #9](https://github.com/Ulreg/hugin/pull/9): indlæs kun `SKILL.md`-filer. Merged.
- [PR #10](https://github.com/Ulreg/hugin/pull/10): LLM-testside i GUI'en. Merged.
- [PR #11](https://github.com/Ulreg/hugin/pull/11): review- og godkendelsesgate for skills. Merged.
- [PR #12](https://github.com/Ulreg/hugin/pull/12): customer-workflow, planning agent og sikker rapportskabelon. Merged.
- [PR #13](https://github.com/Ulreg/hugin/pull/13): opdateret projekt-handover. Merged.
- [PR #14](https://github.com/Ulreg/hugin/pull/14): præcis port-/socket-kontrol for scopes. Merged.
- [PR #15](https://github.com/Ulreg/hugin/pull/15): oprettelse af engagements i GUI'en. Merged.
- [PR #16](https://github.com/Ulreg/hugin/pull/16): scope-anmodning og operator-godkendelse i GUI'en. Merged.
- [PR #17](https://github.com/Ulreg/hugin/pull/17): forbedret skill-review og Markdown-visning. Merged.
- [PR #18](https://github.com/Ulreg/hugin/pull/18): persistent agent-aktivitet og worker-telemetri. Merged.

## Arkitektur

### `db/`

`db/schema.sql` indeholder PostgreSQL-tabeller for:

- `customers`
- `engagements`
- `scope_registry` med scope-state machine: `requested`, `pending_approval`, `active`, `denied`, `revoked`
- `pending_nonces` til WebAuthn-approval-challenges
- `audit_logs`
- `findings`
- `evidence`
- `raw_logs`
- `activity_events` til append-only task-/worker-aktivitet
- `worker_heartbeats` til aktuelle worker-status og heartbeat-tidspunkt
- `coverage_items`

Viewet `engagement_coverage` beregner coverage pr. engagement og kategori. Deferred constraint triggers forhindrer, at en finding bliver `confirmed` uden verificeret evidens bundet til samme scope.

`db/migrations/001_customers.sql` tilføjer `customers`-tabellen til en eksisterende database. `db/migrations/002_scope_ports.sql` tilføjer `scope_registry.port` og `audit_logs.target_port`.

Vigtig begrænsning: `customers` er ikke kædet til `engagements` med en foreign key endnu. Customer-oprettelse er derfor metadata og opretter ikke automatisk et engagement eller et aktivt scope.

### `proxy/`

Go-baseret ScopeSentry forward proxy med:

- mTLS med CA-verificerede klientcertifikater
- scope-URI SANs i worker-certifikater
- DNS-resolution i proxyen
- domæne-, IP/CIDR- og destinationport-kontrol (socket)
- HTTP- og CONNECT-håndtering
- JSONL-audit af tilladte og afviste forbindelser med `target_port`
- Standard lytteadresse: `127.0.0.1:8443`

Proxyen er fail-closed ved ukendte, inactive eller revoked scopes, manglende certifikater og scopes fra forskellige engagements.

Proxyen kræver en eksplicit destinationport og afviser scopes uden port eller med en anden port. Derfor kan et scope for `127.0.0.1` kun bruges til den godkendte socket, eksempelvis `127.0.0.1:3001`. Ældre database-rækker uden port skal reviewed og tildeles en port, før de kan bruges.

### `orchestrator/`

Python-pakke `hugin` med:

- `config.py`: tier-konfiguration
- `llm.py`: Ollama-client og TierRouter
- `skills.py`: runtime skill-library og frontmatter-validering
- `ca.py`: intern CA og kortlivede worker-certifikater
- `approvals.py`: WebAuthn-challenges og nonce-store
- `reviews.py`: persistent skill-review-store
- `orchestration.py`: task planning, scope-krav og worker-dispatch
- `telemetry.py`: persistent task-events, worker-heartbeats og telemetri-stores
- `planning.py`: planning agent, som vælger højest tre approved skills
- `gui.py`: lokal FastAPI operator-GUI

LLM-tiers:

- Tier 1: hoved-reasoning-model
- Tier 2: triage/classification
- Tier 3: prefilter

Tier 2 og Tier 3 eskalerer ved fejl, ugyldige svar eller lav konfidens. `classify_error()` kan returnere `not_an_error`, når Tier 3 med høj konfidens afgør, at output ikke er en fejl.

### GUI

Den lokale GUI har Basic Auth og understøtter:

- Dashboard med tællinger
- Oprettelse og visning af customers
- Oprettelse og visning af engagements samt visning af findings og coverage
- Oprettelse af scope-anmodninger samt Approve/Deny bundet til den præcise pending-række
- Activity-side med persistent task-status, events og worker-heartbeats samt JSON-endpoint
- Skill-upload, visning af valideringsfejl og review-beslutninger
- In-place skill-review uden side-hop samt scrollbart SKILL.md-vindue pr. skill
- LLM-test mod lokal Ollama
- Task-planlægning manuelt eller med planning agent
- Rapportpreview for confirmed findings med manuelle afsnit til impact, remediation og company solutions

GUI'en udfører ikke selv netværksværktøjer. Oprettelse af et engagement eller en scope-anmodning aktiverer ikke automatisk netværksudførelse. Scope-beslutninger bruger Basic Auth og en eksplicit bekræftelse bundet til pending-rækkens præcise pattern, type, port og reason. Der findes endnu ikke GUI-styring af worker-udførelse.

### `skills/`

Markdown-skills med YAML frontmatter loads runtime uden rebuild. Review-status gemmes som standard i `HUGIN_SKILLS_DIR/review.json`; ny-uploadede skills står som `review` indtil en operator godkender dem.

Kun approved skills må vælges af planning/task-flowet, og dispatch kontrollerer godkendelsen igen. Ugyldige filer vises som fejl og blokerer ikke hele biblioteket.

PR #9 ændrer filudvælgelsen til kun at indlæse `SKILL.md` og er merged uden at omgå review-gaten eller aktivere uploadede skills automatisk.

### `docs/` og `examples/`

- `docs/architecture.md`: arkitektur og approval flow
- `docs/network-policy.md`: netværksisoleringskrav
- `examples/router-config.json`: Ollama-tier-konfiguration
- `examples/scopes.json`: eksempel på scope-registry

## Verificeret status

På telemetry-testfix-branchen er følgende kontroller kørt:

- `cd orchestrator && PYTHONPATH=. pytest -q`: **72 passed**
- `cd proxy && go test ./...`: bestået
- `cd proxy && go vet ./...`: bestået

Tidligere lokale verifikationer:

- `db/schema.sql` og `db/migrations/002_scope_ports.sql` er parsert med `pglast`.
- `confirmed` uden evidens afvises af databasen.
- `confirmed` med verificeret evidens bundet til samme scope accepteres.
- `engagement_coverage` beregner korrekte tal og procent.
- ScopeSentry returnerer `ALLOWED` og `DENIED` korrekt i lokale tests.
- mTLS virker med OpenSSL- og Python-udstedte testcertifikater.
- Ollama-modellerne `gemma4:latest` og `tinyllama:latest` kan kaldes lokalt.
- TierRouter classifier errors og eskalerer ved fejl/lav konfidens.
- Skill hot-reload og review-gate virker i tests.
- Orchestrator planlægger tasks og kræver aktivt scope og approved skill.

## Lokalt testmiljø

Følgende lokale ressourcer er brugt under udviklingen:

- PostgreSQL database: `hugin`
- Ollama: `127.0.0.1:11434`
- Installerede modeller: `gemma4:latest`, `tinyllama:latest`
- GUI: `127.0.0.1:8000`
- ScopeSentry proxy: `127.0.0.1:8443`
- Router-config: `/tmp/hugin-router-config.json`
- Scope-fil: `/tmp/hugin-scopes-local.json`
- Audit: `/tmp/hugin-audit.jsonl`
- OpenSSL-testcertifikater: `/tmp/hugin-certs`
- Python CA-testcertifikater: `/tmp/hugin-python-ca`
- Lokal webserver: `/tmp/hugin-webroot` på `127.0.0.1:8080`

Der er desuden startet en lokal Docker-forekomst af OWASP Juice Shop på `127.0.0.1:3001`. Den svarer med HTTP 200 på en direkte lokal HTTP-forespørgsel. Der er oprettet en customer med navn `JuiceShop` i den lokale GUI.

Scope-anmodning/godkendelse og worker-opsætning for Juice Shop afventer lokal gennemførelse. Der er ikke udført en proxytest mod port 3001. `/tmp`-filer er midlertidige og skal ikke committes. Private keys og adgangskoder må ikke gemmes i repositoryet.

## Vigtige designbeslutninger

- Sikkerhedsgrænsen er netværket, ikke agentens prompt.
- Kun aktive, operator-godkendte scope entries accepteres af proxyen.
- En hostname kræver både godkendt domæne og godkendt IP/CIDR for alle resolverede IP-adresser.
- Worker-certifikater binder task til scope-SIDs via `scope://` URI SANs og er kortlivede.
- Agent-aktivitet gemmes som append-only events; worker-heartbeats opdaterer aktuel status og markeres stale efter 30 sekunder.
- Standard-Orchestrator bruger no-op-telemetri medmindre `HUGIN_TELEMETRY_ENABLED=1`; GUI og worker-API bruger den konfigurerede PostgreSQL-store.
- GUI-scope-beslutninger bruger Basic Auth og eksplicit bekræftelse af den præcise pending-række.
- De separate WebAuthn-challenges binder til canonicaliseret scope-request og er single-use.
- Skills kræver review; upload alene aktiverer ikke en skill.
- Findings kan kun blive `confirmed` med verificeret evidens i databasen.
- Core reasoning bruger lokal Ollama; der kaldes ikke cloud LLM API'er.
- GUI og proxy skal kun lytte på loopback eller private interfaces og må ikke eksponeres offentligt.

## Kendte begrænsninger og åbne punkter

1. **GUI-workflow er ufuldstændigt.** Der mangler styring af worker-udførelse, og customers er ikke kædet til engagements.
2. **Task-udførelse er ikke end-to-end.** Der er orchestration og planning, men ingen fuld deployment med registrerede workers, task-containere og ScopeSentry-routing.
3. **Netværksisolering er ikke implementeret.** Namespacing/iptables-kravene er dokumenteret, men ikke udrullet og testet som deployment.
4. **Findings/evidence er ikke integreret fuldt med worker flows.** Databasebeskyttelsen findes, men worker-indsamling og verifikation skal forbindes.
5. **`DuplicateTriage.matched_finding_id`:** en lokal model udelod feltet ved `duplicate` og udløste `ValidationError`. Håndteringen skal afklares, eksempelvis som `ambiguous` eller en kontrolleret fallback.
6. **WebAuthn med hardware security key er ikke testet.** Unit tests bruger fake server.
7. **Activity opdateres ved refresh.** Persistent task-/worker-status findes, men der er ikke push/websocket eller automatisk polling i GUI'en endnu.
8. **Rapporten er en skabelon/preview.** Impact, remediation og company solutions udfyldes manuelt; der er ikke en fuld automatisk rapportpipeline.
9. **Der mangler samlet deployment og CI.** Der findes ikke docker-compose, ét startscript eller GitHub Actions-workflow endnu.
10. **Firefox kan ikke bruges direkte med mTLS-proxyen.** Brug `curl` med proxy- og certifikatflags til lokale tests.

## Næste skridt

1. Kør migration `002_scope_ports.sql` i det lokale database, opret Juice Shop-engagement og scope-anmodning for `127.0.0.1:3001` som `pending_approval` i GUI'en.
2. Godkend scope-posten i GUI'en som operator, opret worker-certifikat med scope-SID’et og start ScopeSentry med et scope-snapshot der inkluderer porten.
3. Kør én almindelig HTTP-request gennem proxyen og kontrollér både svaret og audit-loggens `target_host`, `target_ip` og `target_port`.
4. Tilføj relation mellem customer og engagement samt GUI-styring af worker-udførelse.
5. Implementér worker-udførelse og netværksisolering for task-containere.
6. Integrér findings/evidence med worker flows og afklar håndteringen af `DuplicateTriage`.
7. Tilføj auto-refresh/websocket for Activity, CI, docker-compose/startscript og hardware WebAuthn-test.

## Nyttige kommandoer

```bash
cd orchestrator
PYTHONPATH=. pytest -q

cd ../proxy
go test ./...
go vet ./...
```

Ved en eksisterende database skal `createdb` og hele `db/schema.sql` ikke køres igen. Anvend migrationer i stedet:

```bash
psql -d hugin -f db/migrations/001_customers.sql
psql -d hugin -f db/migrations/002_scope_ports.sql
psql -d hugin -f db/migrations/003_agent_telemetry.sql
```

Ved en helt ny database kan quickstart-trinnene i `README.md` bruges.
