---
name: intigriti-api
description: Invoke this skill when calling the Intigriti bug bounty platform REST API — Bearer PAT auth, researcher endpoints (programs, submissions), pagination, and the separate Intigriti PWN CTF platform's BFF/OIDC architecture. Currently out-of-scope for ARTEX's active mission (Acme internal/external testing, not bug bounty) but kept in case a bounty engagement resumes — see this repo's CLAUDE.md Engagement History.
trigger: intigriti api, intigriti token, intigriti pat, intigriti credential, intigriti programs, intigriti submissions, api.intigriti.com, intigriti researcher api, intigriti pwn, pwn.intigriti.rocks, intigriti ctf, challengeoclock, flagproject
---

# Intigriti API

**Mission status:** same note as `hackerone-api` — ARTEX's mission per `CLAUDE.md` is now Acme
Foods internal/external testing, not bug bounty. The API facts below check out against Intigriti's
own API docs/Swagger (base URL, Bearer-PAT auth confirmed) and are kept for if a bounty engagement
resumes.

**Environment correction:** the credential commands below are PowerShell against a Windows DPAPI
vault (`agenttools\SecureCredentialManager`) that belongs to the separate Engineer workspace, not
this container. The PWN CTF section's Playwright instructions also assume that other
workstation's setup (an external Chrome debug session plus `page.request`/`page.evaluate`
Playwright-test-library calls) — ARTEX's own browser automation is the baked-in `playwright-cli`
command (see **[playwright-cli](../playwright-cli/SKILL.md)**), whose `eval`/`find`/`snapshot`
subcommands are the real equivalent here, not the `page.evaluate(...)` snippets below. The PWN
section's WireGuard VPN config path (`C:\Users\the operator\AppData\Local\Temp\pwn-ctf.conf`) is also a
Windows path with no ARTEX equivalent — a WireGuard client/config would need to be set up fresh
inside this container if that CTF work resumes from here.

## Auth

```powershell
# Bearer auth headers from encrypted vault
cd agenttools\SecureCredentialManager
$h = .\Get-IntigritiToken.ps1

# Returns @{ Authorization = "Bearer <PAT>"; "Content-Type" = "application/json"; Accept = "application/json" }
# Test auth — /programs confirmed working:
Invoke-RestMethod -Uri "https://api.intigriti.com/external/researcher/v1/programs" -Headers $h
```

**Encrypted creds at:**
`agenttools\SecureCredentialManager\intigriti_creds.json.encrypted`

**Auth format:** Bearer token (PAT), NOT Basic Auth. Unlike HackerOne.

**Account handle:** `H0aixd`

### Saving credentials (special-char safe — always use this method)

PAT tokens may contain special characters. Do NOT use `Set-IntigritiCredentials.ps1` interactively — use the direct write method:

```powershell
$OutFile = '~/security-ops-workspace\agenttools\SecureCredentialManager\intigriti_creds.json.encrypted'
$payload = [ordered]@{
    Username = 'H0aixd'
    ApiToken = '<PAT_HERE>'
    BaseUrl  = 'https://api.intigriti.com/external/researcher/v1'
    Notes    = 'Intigriti PAT — encrypted DPAPI CurrentUser — rotate 2027-01-02'
} | ConvertTo-Json -Compress
$secure = ConvertTo-SecureString -String $payload -AsPlainText -Force
($secure | ConvertFrom-SecureString) | Set-Content -Path $OutFile -NoNewline -Force
```

### PAT Rotation (6-month cycle)

- **Current PAT generated:** 2026-07-02
- **Next rotation due:** 2027-01-02
- **Windows Scheduled Task:** `Intigriti-PAT-Rotation-2027-01-02` (pops reminder at 09:00)
- **Generate new PAT at:** https://app.intigriti.com/profile/apikeys

---

## Base URL

```
https://api.intigriti.com/external/researcher/v1/
```

- HTTPS only; all responses are JSON

---

## Researcher API Endpoints

| Endpoint | Method | Description | Notes |
|----------|--------|-------------|-------|
| `/programs` | GET | List all programs (206+ returned) | **Use to test auth — confirmed working** |
| `/programs/{id}` | GET | Get specific program details | |
| `/submissions` | GET | List your submissions | |
| `/submissions/{id}` | GET | Get specific submission | |

> **NOTE:** `/me` does NOT exist — returns 404. Use `/programs` to verify auth.

```powershell
$h = .\Get-IntigritiToken.ps1

# Verify auth + list programs
Invoke-RestMethod -Uri "https://api.intigriti.com/external/researcher/v1/programs" -Headers $h

# Paginate
Invoke-RestMethod -Uri "https://api.intigriti.com/external/researcher/v1/programs?limit=25&offset=0" -Headers $h
```

---

## Program Object Fields

```json
{
  "id": "uuid",
  "handle": "program-handle",
  "name": "Program Name",
  "following": false,
  "minBounty": { "value": 0.0, "currency": "EUR" },
  "maxBounty": { "value": 5000.0, "currency": "EUR" },
  "confidentialityLevel": { "id": 4, "value": "Public" },
  "status": { "id": 3, "value": "Open" },
  "type": { "id": 1, "value": "Bug Bounty" },
  "webLinks": { "detail": "https://app.intigriti.com/..." },
  "industry": "Software"
}
```

---

## WSL curl Examples

```bash
PAT="C5673985C435F6B51AF1384482E1C39457FEFBF0215FD11DD9D19326B53C378A-1"

# Test auth
curl -s -H "Authorization: Bearer $PAT" \
  "https://api.intigriti.com/external/researcher/v1/programs?limit=1" | jq .

# List programs
curl -s -H "Authorization: Bearer $PAT" \
  "https://api.intigriti.com/external/researcher/v1/programs" | jq '.records | length'
```

---

## Intigriti PWN CTF Platform (app.pwn.intigriti.rocks)

**Separate** platform from the production API above. Different auth, different architecture.

### Architecture

- **Frontend:** Angular SPA, routes under `/researcher/...`
- **BFF:** Duende BFF proxies all `/api/` paths; client `bff-init` REQUIRES PAR
- **OIDC server:** `https://login.pwn.intigriti.rocks` (Duende Identity Server)
- **External API:** `https://app.pwn.intigriti.rocks/api/external/researcher/v1/` — HTTP/3 QUIC (aborts in Playwright `page.request`; use `page.evaluate(fetch())` or PowerShell)
- **VPN:** WireGuard required; conf saved at `C:\Users\the operator\AppData\Local\Temp\pwn-ctf.conf`

### Auth Notes

- Real Intigriti PAT (`C5673985C...`) **does NOT work** on the CTF external API (separate system)
- BFF session cookie authenticates to core API (`/api/core/`) but NOT external API (`/api/external/researcher/v1/`) — UNAUTH001
- CTF PATs created via `POST /api/external/researcher/tokens` also return UNAUTH001 — BFF session likely lacks `researcher_external_api` scope
- `bff-init` requires PAR for all `/connect/authorize` calls; no public OIDC client found that works without PAR

### CSRF Fix (critical)

```javascript
// The CSRF cookie value is URL-encoded — MUST decode before use as header:
const raw = document.cookie.split(';').find(c => c.trim().startsWith('__Host-Intigriti.CsrfToken.Researcher='))
  ?.split('=').slice(1).join('=') || '';
const csrf = decodeURIComponent(raw);
// Then: headers['X-CSRF-TOKEN'] = csrf
```

### Bundle Fetch (must use browser evaluate)

```javascript
// WORKS (browser has session + handles QUIC):
const js = await page.evaluate(async () => (await fetch('/researcher/main-CWLUJAWC.js')).text());

// FAILS (page.request has no session for static files):
await page.request.get('/researcher/main-CWLUJAWC.js');  // returns HTML shell
```

### Supported OIDC Scopes (from bundle analysis)

Cypress test client (password grant) uses:
```
user_api core_api company_api groups_api feature_api support_api
configuration_api communication_api external_integrations_api
researcher_profile_api researcher_external_api_platform invoice_api baselinescanner_api
```
Note: `researcher_external_api_platform` ≠ `researcher_external_api` (both exist in OIDC discovery).

### Core API Submission Endpoints (all 403 for others' submissions)

Base: `/api/core/researcher/submissions/{handle}`
- `GET /` — full submission
- `GET /routing` — researcher vs company routing (Angular calls first)
- `GET /flyout-info` — sidebar program info
- `PUT /view` — mark as read
- `PUT /collaborators` — add collaborator
- `DELETE /collaborators/{userId}` — remove collaborator  
- `POST /message` — post message
- `POST /cve` — request CVE publication
- `POST /requestsupport` — request support

### CTF Program Info

| Field | Value |
|-------|-------|
| Company handle | `flagproject` |
| Program handle | `challengeoclock` |
| Program UUID | `c0a9d33f-7857-4ba7-92c7-d9d32fd97063` |
| CTF account | the operator / the operator@outlook.com |
| My userId | `e05f67d4-8ee6-4183-9f0d-ecf7418558d0` |

**Full handoff doc:** `reports/intigriti-pwn-ctf-handoff.md`
