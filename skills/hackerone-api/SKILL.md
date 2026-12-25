---
name: hackerone-api
description: Invoke this skill when calling the HackerOne REST API v1 — Hacker API (reports, programs, bounties, earnings) and Customer/Program API endpoints, auth format, pagination, rate limits, and error codes. Currently out-of-scope for ARTEX's active mission (Acme internal/external testing, not bug bounty) but kept in case the paused Coupang/HackerOne engagement resumes — see this repo's CLAUDE.md Engagement History.
trigger: hackerone api, h1 api, hackerone reports api, hackerone token, hackerone credential, hackerone endpoint, api.hackerone.com, hackerone bounty api, hackerone program api, hackerone hacker api
---

# HackerOne API

**Mission status:** this repo's `CLAUDE.md` has moved ARTEX's mission from the HackerOne/Coupang
bug-bounty pilot to Acme Foods' own internal/external penetration testing. The API facts below
are still accurate (verified against HackerOne's own docs where checkable) and are kept for if
that engagement resumes — not deleted, per the operator's standing guidance not to discard
working reference material just because it's temporarily out of scope.

**Environment correction:** the credential commands below (`cd agenttools\SecureCredentialManager`,
`Get-HackerOneToken.ps1`) are PowerShell, invoking a Windows DPAPI-encrypted vault — that tooling
belongs to the separate Engineer workspace and does not exist inside ARTEX's Debian container.
If this engagement resumes, ARTEX would need its own credential path: this repo's own
`local-ops/` pattern (gitignored local files / env vars, not DPAPI) rather than assuming the
PowerShell vault script runs here. The underlying encrypted-file content (handle + token) is still
the right shape to store, just not retrievable via the script shown.

## Auth

```powershell
# Basic Auth headers from encrypted vault
cd agenttools\SecureCredentialManager
$h = .\Get-HackerOneToken.ps1

# Returns @{ Authorization = "Basic <b64>"; "Content-Type" = "application/json"; Accept = "application/json" }
# Test auth — use /programs, NOT /me (see endpoint notes below):
Invoke-RestMethod -Uri "https://api.hackerone.com/v1/hackers/programs" -Headers $h
```

**Encrypted creds at:**
`agenttools\SecureCredentialManager\hackerone_creds.json.encrypted`

### Auth Format — Username is your HackerOne handle

HackerOne Basic Auth format: `<handle>:<api_token>` (e.g. `the operator:TOKEN`)

- The **username is your HackerOne handle** — confirmed via live testing
- The docs mention "API Token Identifier" but the modal only shows the token value; the handle is correct
- Tokens contain special characters (`+`, `/`, `=`) — **do not use `Set-HackerOneCredentials.ps1` interactively**, it mangles these; use the direct write method below

### Saving credentials (special-char safe)

```powershell
$OutFile = '~/security-ops-workspace\agenttools\SecureCredentialManager\hackerone_creds.json.encrypted'
$payload = [ordered]@{
    Username = 'the operator'
    ApiToken = '<TOKEN_HERE>'
    BaseUrl  = 'https://api.hackerone.com/v1'
    Notes    = 'HackerOne API credentials — encrypted DPAPI CurrentUser'
} | ConvertTo-Json -Compress
$secure = ConvertTo-SecureString -String $payload -AsPlainText -Force
($secure | ConvertFrom-SecureString) | Set-Content -Path $OutFile -NoNewline -Force
```

### Regenerating the token

1. Go to hackerone.com/settings/api_token
2. Click "click here" to revoke → "Generate API token"
3. Copy the token from the modal (shown once only) — no separate identifier field exists
4. Save using the direct write method above

---

## Base URL & Versioning

```
https://api.hackerone.com/v1/
```

- HTTPS only; all responses are JSON
- Version in URL path (`/v1/`)
- JSON API specification compliant

---

## Hacker API Endpoints

Base path: `/v1/hackers/`

| Endpoint | Method | Description | Notes |
|----------|--------|-------------|-------|
| `/v1/hackers/programs` | GET | List programs (public + enrolled) | **Use this to test auth — confirmed working** |
| `/v1/hackers/reports` | GET | List submitted reports | Returns 401 if account has zero reports — not an auth failure |
| `/v1/hackers/reports/{id}` | GET | Get a specific report | |
| `/v1/hackers/payments` | GET | Bounty/payment history | |

> **NOTE:** `/v1/hackers/me` does NOT exist — returns 401 misleadingly. Always use `/v1/hackers/programs` to verify auth.

> **NOTE:** `/v1/hackers/reports` returns 401 (not 404) when the account has zero submitted reports — expected behavior.

```powershell
$h = .\Get-HackerOneToken.ps1

# Verify auth
Invoke-RestMethod -Uri "https://api.hackerone.com/v1/hackers/programs" -Headers $h

# List reports (only works if reports exist)
Invoke-RestMethod -Uri "https://api.hackerone.com/v1/hackers/reports?page[size]=25" -Headers $h
```

---

## Customer/Program API Endpoints (requires program membership)

| Resource | Key Endpoints |
|----------|--------------|
| Reports | `GET/POST /reports`, `GET /reports/{id}` |
| Activities | `GET /activities/{id}`, `GET /incremental/activities` |
| Programs | `GET /programs`, `GET /programs/{id}` |
| Users | `GET /users/{id}` |
| Analytics | `GET /analytics` |
| Assets | Full CRUD + tagging, ports, scope |
| Automations | Create/manage automated workflows |
| Credentials | Full CRUD + assign/revoke |
| Email | `POST /email` — send markdown emails |
| HAI (Preview) | `POST /hai/chat/completions` — AI completions with program context |

---

## Pagination

```powershell
$resp = Invoke-RestMethod -Uri "https://api.hackerone.com/v1/hackers/programs?page[size]=100" -Headers $h
$resp.data        # array of objects
$resp.links.next  # next page URL (null if last page)
$resp.meta        # metadata (max_updated_at etc.)
```

Default page size: 25 | Maximum: 100

---

## Rate Limits

| Operation | Limit |
|-----------|-------|
| Read (GET) | 600 req/min |
| Write (POST/PUT/PATCH) | 25 req/20 sec |
| Structured scopes | 50 req/min |

429 response when exceeded.

---

## Error Codes

| Code | Meaning |
|------|---------|
| 400 | Bad Request — malformed payload |
| 401 | Unauthorized — wrong handle/token, OR no submitted reports on /reports endpoint |
| 403 | Forbidden — insufficient permissions |
| 404 | Not Found |
| 406 | Not Acceptable |
| 422 | Unprocessable Entity — validation failure |
| 429 | Rate limit exceeded |
| 500 | Server error |
| 503 | Service unavailable |

---

## curl Examples

Runs directly in ARTEX's container shell — curl is installed, no WSL layer needed (there isn't
one). Substitute a real token however it ends up stored for this environment (see the
environment-correction note above).

```bash
# Test auth — programs endpoint (confirmed working)
curl -s -u "the operator:<TOKEN>" "https://api.hackerone.com/v1/hackers/programs?page[size]=1" | jq .

# List reports (requires submitted reports to exist)
curl -s -u "the operator:<TOKEN>" "https://api.hackerone.com/v1/hackers/reports?page[size]=10" | jq .

# Get specific report by ID
curl -s -u "the operator:<TOKEN>" https://api.hackerone.com/v1/hackers/reports/129329 | jq .
```
