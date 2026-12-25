# Handover: Hugin

## Formål og afgrænsning

Hugin er et local-first, operator-in-the-loop framework til uddannelsesmæssig sikkerhedstræning. Repositoryet indeholder hovedsageligt den defensive kontrolplan: scope-håndhævelse, godkendelse, audit, findings/evidence, coverage, lokal LLM-orchestration og en operator-GUI.

Kernframeworket implementerer ikke offensive værktøjer, exploitation-teknikker eller payloads. Tredjeparts-skills kan uploades som referencemateriale, men de er ikke automatisk godkendt eller udført. Alle skills skal igennem review-gaten, og task-udførelse kræver desuden en registreret worker og ScopeSentry.

Der er ikke udført scanning eller test mod eksterne kundedomæner som en del af udviklingen.

## Status på `main`

Ved denne opdatering var `origin/main` på merge-commit `be81180` (PR #12). PR #9 er stadig åben og har merge-konflikter.

- [PR #1](https://github.com/Ulreg/hugin/pull/1): initielt framework med database, proxy, orchestrator, skills, tests og dokumentation. Merged.
- [PR #2](https://github.com/Ulreg/hugin/pull/2): Tier 3 prefilter integreret i error classification. Merged.
- [PR #3](https://github.com/Ulreg/hugin/pull/3): projekt-handover. Merged.
- [PR #4](https://github.com/Ulreg/hugin/pull/4): valideret skill-framework. Merged.
- [PR #5](https://github.com/Ulreg/hugin/pull/5): skill-referencer sendt med orchestration tasks. Merged.
- [PR #6](https://github.com/Ulreg/hugin/pull/6): lokal operator-web-GUI. Merged.
- [PR #7](https://github.com/Ulreg/hugin/pull/7): skill-upload i GUI'en. Merged.
- [PR #8](https://github.com/Ulreg/hugin/pull/8): ugyldige skill-filer håndteres som synlige fejl. Merged.
- [PR #9](https://github.com/Ulreg/hugin/pull/9): indlæs kun `SKILL.md`-filer. Åben med merge-konflikter.
- [PR #10](https://github.com/Ulreg/hugin/pull/10): LLM-testside i GUI'en. Merged.
- [PR #11](https://github.com/Ulreg/hugin/pull/11): review- og godkendelsesgate for skills. Merged.
- [PR #12](https://github.com/Ulreg/hugin/pull/12): customer-workflow, planning agent og sikker rapportskabelon. Merged.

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
- `coverage_items`

Viewet `engagement_coverage` beregner coverage pr. engagement og kategori. Deferred constraint triggers forhindrer, at en finding bliver `confirmed` uden verificeret evidens bundet til samme scope.

`db/migrations/001_customers.sql` tilføjer `customers`-tabellen til en eksisterende database.

Vigtig begrænsning: `customers` er ikke kædet til `engagements` med en foreign key endnu. Customer-oprettelse er derfor metadata og opretter ikke automatisk et engagement eller et aktivt scope.

### `proxy/`

Go-baseret ScopeSentry forward proxy med:

- mTLS med CA-verificerede klientcertifikater
- scope-URI SANs i worker-certifikater
- DNS-resolution i proxyen
- domæne- og IP/CIDR-kontrol
- HTTP- og CONNECT-håndtering
- JSONL-audit af tilladte og afviste forbindelser
- Standard lytteadresse: `127.0.0.1:8443`

Proxyen er fail-closed ved ukendte, inactive eller revoked scopes, manglende certifikater og scopes fra forskellige engagements.

Proxyen kontrollerer i øjeblikket host/IP, men ikke destinationport. `scope_registry` har heller ikke et port-felt. Et aktivt scope for hele `127.0.0.1` må derfor ikke bruges som erstatning for en præcis godkendelse af eksempelvis `127.0.0.1:3001`.

### `orchestrator/`

Python-pakke `hugin` med:

- `config.py`: tier-konfiguration
- `llm.py`: Ollama-client og TierRouter
- `skills.py`: runtime skill-library og frontmatter-validering
- `ca.py`: intern CA og kortlivede worker-certifikater
- `approvals.py`: WebAuthn-challenges og nonce-store
- `reviews.py`: persistent skill-review-store
- `orchestration.py`: task planning, scope-krav og worker-dispatch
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
- Visning af engagements, findings og coverage
- Skill-upload, visning af valideringsfejl og review-beslutninger
- LLM-test mod lokal Ollama
- Task-planlægning manuelt eller med planning agent
- Rapportpreview for confirmed findings med manuelle afsnit til impact, remediation og company solutions

GUI'en udfører ikke selv netværksværktøjer. Der findes endnu ikke GUI-formularer til at oprette engagements, anmode om/godkende scopes eller starte worker-udførelse.

### `skills/`

Markdown-skills med YAML frontmatter loads runtime uden rebuild. Review-status gemmes som standard i `HUGIN_SKILLS_DIR/review.json`; ny-uploadede skills står som `review` indtil en operator godkender dem.

Kun approved skills må vælges af planning/task-flowet, og dispatch kontrollerer godkendelsen igen. Ugyldige filer vises som fejl og blokerer ikke hele biblioteket.

PR #9 ændrer filudvælgelsen til kun at indlæse `SKILL.md`. Konflikten skal løses uden at omgå review-gaten eller aktivere uploadede skills automatisk.

### `docs/` og `examples/`

- `docs/architecture.md`: arkitektur og approval flow
- `docs/network-policy.md`: netværksisoleringskrav
- `examples/router-config.json`: Ollama-tier-konfiguration
- `examples/scopes.json`: eksempel på scope-registry

## Verificeret status

På den nyeste `main` er følgende kontroller kørt:

- `cd orchestrator && PYTHONPATH=. pytest -q`: **50 passed**
- `cd proxy && go test ./...`: bestået
- `cd proxy && go vet ./...`: bestået

Tidligere lokale verifikationer:

- SQL-schema og migration er parsert med `pglast`.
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

Der er endnu ikke oprettet et tilsvarende engagement/scope for Juice Shop, og der er ikke udført en proxytest mod port 3001. `/tmp`-filer er midlertidige og skal ikke committes. Private keys og adgangskoder må ikke gemmes i repositoryet.

## Vigtige designbeslutninger

- Sikkerhedsgrænsen er netværket, ikke agentens prompt.
- Kun aktive, operator-godkendte scope entries accepteres af proxyen.
- En hostname kræver både godkendt domæne og godkendt IP/CIDR for alle resolverede IP-adresser.
- Worker-certifikater binder task til scope-SIDs via `scope://` URI SANs og er kortlivede.
- WebAuthn-challenges binder til canonicaliseret scope-request og er single-use.
- Skills kræver review; upload alene aktiverer ikke en skill.
- Findings kan kun blive `confirmed` med verificeret evidens i databasen.
- Core reasoning bruger lokal Ollama; der kaldes ikke cloud LLM API'er.
- GUI og proxy skal kun lytte på loopback eller private interfaces og må ikke eksponeres offentligt.

## Kendte begrænsninger og åbne punkter

1. **Portkontrol mangler.** Scope-modellen og proxyen understøtter ikke destinationport endnu. Dette er en blokering for en sikker, præcis Juice Shop-test på `127.0.0.1:3001`, især fordi Semaphore/Ansible bruger `127.0.0.1:3000`.
2. **GUI-workflow er ufuldstændigt.** Der mangler oprettelse af engagements, scope-anmodninger/godkendelse og styring af worker-udførelse. Customers er ikke kædet til engagements.
3. **PR #9 har merge-konflikter.** Filfilteret for skills skal afklares mod den nyeste `main` uden at svække review-gaten.
4. **Task-udførelse er ikke end-to-end.** Der er orchestration og planning, men ingen fuld deployment med registrerede workers, task-containere og ScopeSentry-routing.
5. **Netværksisolering er ikke implementeret.** Namespacing/iptables-kravene er dokumenteret, men ikke udrullet og testet som deployment.
6. **Findings/evidence er ikke integreret fuldt med worker flows.** Databasebeskyttelsen findes, men worker-indsamling og verifikation skal forbindes.
7. **`DuplicateTriage.matched_finding_id`:** en lokal model udelod feltet ved `duplicate` og udløste `ValidationError`. Håndteringen skal afklares, eksempelvis som `ambiguous` eller en kontrolleret fallback.
8. **WebAuthn med hardware security key er ikke testet.** Unit tests bruger fake server.
9. **Skill Markdown-viewer mangler.** GUI'en viser metadata og review, men ikke en læsevisning af skill-indholdet.
10. **Rapporten er en skabelon/preview.** Impact, remediation og company solutions udfyldes manuelt; der er ikke en fuld automatisk rapportpipeline.
11. **Der mangler samlet deployment og CI.** Der findes ikke docker-compose, ét startscript eller GitHub Actions-workflow endnu.
12. **Firefox kan ikke bruges direkte med mTLS-proxyen.** Brug `curl` med proxy- og certifikatflags til lokale tests.

## Næste skridt

1. Løs PR #9 sikkert mod den nyeste `main`, med review-gaten intakt.
2. Tilføj port-/socket-baseret scope og enforcement i database, proxy og tests, før Juice Shop-scope aktiveres.
3. Tilføj GUI-flow til engagement, scope-anmodning og operator-godkendelse, inklusive relation mellem customer og engagement.
4. Kør derefter én kontrolleret lokal HTTP-test af Juice Shop gennem ScopeSentry og verificér audit-loggen.
5. Implementér worker-udførelse og netværksisolering for task-containere.
6. Integrér findings/evidence med worker flows og afklar håndteringen af `DuplicateTriage`.
7. Tilføj skill Markdown-viewer, CI, docker-compose/startscript og hardware WebAuthn-test.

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
```

Ved en helt ny database kan quickstart-trinnene i `README.md` bruges.
