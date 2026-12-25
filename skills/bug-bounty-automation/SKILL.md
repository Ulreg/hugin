---
name: bug-bounty-automation
description: Invoke this skill when running a full bounty-style engagement end-to-end inside ARTEX — scoping a company/target, staging the recon-to-exploitation skill handoff across single-host intents, recording findings, and (for an actual public bounty program) submitting a report via the platform's own API.
trigger: bug bounty automation, bug bounty workflow, bug bounty pipeline, find bug bounty programs, bug bounty scan, bug bounty report, submit bug bounty, automated pentesting, bug bounty recon automation, h1 submit, intigriti submit, bug bounty scoring
---

# Bug Bounty / Full-Engagement Automation (ARTEX-native)

**Corrected from an earlier version of this file**: it previously described a different, Windows-based security
workstation's PowerShell pipeline — `Get-BugBountyPrograms.ps1` → `Invoke-BugBountyRecon.ps1` →
`Invoke-BugBountyScan.ps1` → `Write-BugBountyReport.ps1` → `Submit-BugBountyReport.ps1`, orchestrated by
`Invoke-BugBountyWorkflow.ps1`, routing to a local Ollama server (`reason`/`redteam`/`fast`/`pentest` model
aliases) at `http://localhost:11434`. **None of that exists in ARTEX.** This container has no PowerShell/.NET, no
`agenttools/*.ps1` directory, and no local Ollama server — ARTEX's own LLM access is the Foundry proxy described in
this repo's own CLAUDE.md (profile 1 = Claude Sonnet 5 via the Anthropic-format route on :8799, profile 2 =
Kimi-K3.1-Pro via the OpenAI-compatible route on :8800), reached by the planner/worker loop itself, not by a
standalone script an agent calls mid-task. This rewrite keeps the underlying recon→triage→report→submit
*methodology* (which is sound) and reframes it around ARTEX's actual company/task/target-gate/skill model and its
own `report_finding` tool, instead of a script pipeline.

**Mission context**: ARTEX's current default engagement is Acme Foods' own internal/external testing under direct
authorization (see this repo's CLAUDE.md "Engagement History" — the Coupang HackerOne pilot is paused, not active).
Stage 1 below (program discovery/scoring) only applies if a public bounty-program engagement resumes; for a
Acme-owned target, scope comes directly from the operator/CLAUDE.md's known-asset list instead.

---

## Stage 1 — Scope Setup

**If scoping a public bounty program** (HackerOne/Intigriti/HackenProof): pull the program's scope and bounty
structure using the dedicated **hackerone-api** / **intigriti-api** / **hackenproof-api** skills (each has its own
live auth detail — Basic Auth with a handle for HackerOne, Bearer PAT for Intigriti, Bearer JWT for HackenProof,
which per that skill is Cloudflare-blocked for API clients entirely — manual only). Use the scoring factors below to
decide which of a program's many in-scope assets to attach and attack first:

| Factor | Points |
|--------|--------|
| maxBounty ≥ $10k | +8 |
| maxBounty ≥ $5k | +6 |
| maxBounty ≥ $1k | +4 |
| Paid bounty (not VDP) | +4 |
| Status = Open | +2 |
| Each web/URL scope | +1 |
| Specific (non-wildcard) target | +1 |

**If scoping Acme's own engagement**: scope is the operator-provided asset list (see this repo's CLAUDE.md
"Target Environment" section) — there's no discovery/scoring step, just confirm what's actually in authorized scope
before attaching it.

Either way, per this repo's own Operational Playbook: create the ARTEX company, attach the **exact** asset list via
`POST /api/companies/{id}/scope` (`kind:"domain"` entries, no wildcards for a closed-scope engagement), set
`target_gate: true`, and pre-populate `PUT /api/target-gate/exemptions` with every in-scope asset before starting
any task.

---

## Stage 2 — Recon

There is no separate standalone "recon planning" LLM call in ARTEX — the planner dispatches recon work directly
through this repo's own recon skills, one host per intent (per the Operational Playbook's single-host-per-intent
rule). Use whichever of these fits the surface:

- **external-recon** / **dns-recon** — subdomain, ASN, and DNS-level asset discovery
- **google-dorking** / **osint-pentest-tools** — dork-based and person/org OSINT
- **shodan-operations** — passive internet-wide exposure lookup for known IPs/ranges
- **api-recon** — API/frontend surface mapping for a specific web app (recon-only, hands off to `api-security`)
- **bbot-recon** — orchestrated multi-source recon via the pre-installed `bbot`

Goal text for each intent must name the explicit target host (ARTEX's `goalGateCheck` rejects a goal with no
host/URL/IP/path named, even with a company scope attached).

---

## Stage 3 — Active Scanning / Exploitation

Keep the light/medium/deep framing as a rough noise-and-time budget, not a literal script flag:

| Profile | Rough scope | Noise |
|---------|-------------|-------|
| `light` | `nmap` top ports + `nuclei` default templates | quick, low-noise pass |
| `medium` | `nmap` top-1000 + `nuclei` full + `ffuf`/`katana` content discovery + `sqlmap` where a param looks injectable | standard engagement depth |
| `deep` | full `nmap`, `nuclei` all severities, `subfinder`/`httpx`/`katana` re-run, broader `ffuf` wordlists | slow, reserve for high-value in-scope hosts |

ARTEX's actually pre-installed tools for this stage: `nmap`, `httpx`, `katana`, `ffuf`, `dalfox`, `sqlmap`, `nuclei`
(with templates), `subfinder`. **`nikto`, `gobuster`, `dirb`, and `amass` are confirmed not pre-installed** —
despite what an earlier version of this file claimed ("WSL tools available: nmap/nikto/gobuster/ffuf/sqlmap/
amass/nuclei/subfinder/httpx installed"), none of those four are actually present in ARTEX's container; use `ffuf`
in place of `gobuster`/`dirb`, and `subfinder`+`httpx` in place of `amass`.

Per the Operational Playbook's recon→exploitation handoff lesson from the Coupang post-mortem: don't let recon
intents accumulate without ever actually invoking the matching exploitation skill. Map discovered surfaces to:

- **api-security** — once `api-recon` has mapped an API surface
- **network-services-pentesting** — for a non-HTTP service found by `nmap`/`nuclei`
- **active-directory-attacks** — for an exposed AD-related service
- **brute-force** — for credential-testing against a discovered login surface
- **http-request-smuggling** / **ssrf-url-bypass** — for the matching specialist bug classes

---

## Stage 4 — Findings & Reporting

ARTEX records findings through its own `report_finding` tool call during task execution — there is no offline
"write the report afterward" script step, and no separate triage-then-write two-model routing (`reason` then
`redteam` via Ollama, as the original file described). Each finding needs a replayable artifact (exact request,
exact response, authorization context) per this repo's own `vulnerability-traffic-evidence` design.

Final write-up for an engagement: a structured markdown report under `reports/` in this repo, per the Reporting
section of this repo's CLAUDE.md. Whether findings also route into FreshService is an explicitly open question
there — don't assume it does.

---

## Stage 5 — Submission (bounty programs only)

This stage has no equivalent for a Acme-owned internal engagement — there is no external platform to submit to;
the finding lives in this repo's `reports/` output and nowhere else unless the operator says otherwise.

For an actual public bounty program:

- **Intigriti** has a real Researcher API that supports creating a new submission to a program (confirmed via its
  own documented Researcher API surface — see **intigriti-api** for live auth/endpoint detail).
- **HackerOne's** `/v1/reports` endpoint is documented as a *Customer*-side API for importing existing findings
  into a program's own dedup pipeline — it is **not confirmed** to be a general hacker-submits-a-new-report-to-
  any-program path the way an earlier version of this file assumed ("fully automated" submission). Treat automated
  HackerOne submission as unverified; check **hackerone-api**'s own notes before relying on it, and default to the
  normal web-UI report-writeup flow if the API path isn't confirmed to work for the specific program.
- **HackenProof** has no usable submission API at all — the entire `hackenproof.com/api/v1/` surface is
  Cloudflare-blocked for API clients (confirmed in **hackenproof-api**) — manual web submission only.

Whatever the platform, keep a dry-run-first discipline: fully draft and review the submission payload before the
real create-call against a live program, mirroring the original file's `-DryRun` default even though the literal
flag doesn't exist here.

---

## Known Platform Quirks

These are real, previously-confirmed facts about each platform's API behavior — kept as-is, with live
auth/endpoint detail living in the dedicated per-platform skills.

| Platform | Gotcha |
|----------|--------|
| HackerOne | `/v1/hackers/me` doesn't exist — use `/v1/hackers/programs` to test auth |
| HackerOne | `/v1/hackers/reports` returns 401 if the account has zero submissions (not an auth failure) |
| HackerOne | Basic list endpoint doesn't include bounty amounts — needs a per-program detail call |
| Intigriti | Researcher API access may need Intigriti support to enable it on the account; see **intigriti-api** for current PAT rotation status |
| HackenProof | `api.hackenproof.com` DNS fails; the entire `hackenproof.com/api/v1/` surface is behind Cloudflare — Playwright or manual only |

---

## Related Skills

- **hackerone-api** / **intigriti-api** / **hackenproof-api** — live per-platform auth and endpoint detail
- **api-recon** / **api-security** — the recon→exploitation pair this pipeline hands off to for API/web surfaces
- **external-recon** / **dns-recon** / **shodan-operations** / **osint-pentest-tools** / **google-dorking** — the
  companion recon skills for Stage 2
- **bug-bounty-hunting** — the general technique/methodology reference this file's Stage 3 draws on
