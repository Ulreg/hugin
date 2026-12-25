---
name: hackenproof-api
description: Invoke this skill when calling the HackenProof bug bounty platform REST API — JWT Bearer auth, the Cloudflare Managed Challenge blocking all endpoints from plain HTTP clients (needs an authenticated browser session), known endpoints, and credential expiry. Currently out-of-scope for ARTEX's active mission (Acme internal/external testing, not bug bounty) but kept in case a bounty engagement resumes — see this repo's CLAUDE.md Engagement History.
trigger: hackenproof api, hackenproof token, hackenproof credential, hackenproof programs, hackenproof submissions, hackenproof.com api, hackenproof researcher
---

# HackenProof API

**Mission status:** same note as `hackerone-api`/`intigriti-api` — ARTEX's mission per
`CLAUDE.md` is now Acme Foods internal/external testing, not bug bounty. The Cloudflare-blocking
finding below reads as empirically tested (DNS failure on `api.hackenproof.com`, CF challenge
confirmed on the real domain) rather than guessed, so it's kept as-is for if a bounty engagement
resumes.

**Environment correction:** the credential commands below are PowerShell against a Windows DPAPI
vault (`agenttools\SecureCredentialManager`) belonging to the separate Engineer workspace, not
this container — if this engagement resumes, ARTEX needs its own credential path (this repo's
`local-ops/` gitignored-file pattern, not DPAPI). More importantly, **the Cloudflare-bypass
workflow below assumes "Playwright MCP" with an externally-launched Chrome on
`--remote-debugging-port=9222`** — that's the other workstation's Playwright setup. ARTEX's own
browser automation is the baked-in `playwright-cli` command (open/goto/eval/snapshot — see
**[playwright-cli](../playwright-cli/SKILL.md)**), which should work for the same purpose
(navigate to establish a Cloudflare `cf_clearance` cookie, then `playwright-cli eval` to fire the
authenticated `fetch()` call) but has not been tried against HackenProof's Cloudflare challenge
from inside this container — treat the exact commands below as needing a fresh pass with
`playwright-cli`'s real syntax, not copy-paste ready.

## Auth

```powershell
# Bearer auth headers from encrypted vault
cd agenttools\SecureCredentialManager
$h = .\Get-HackenProofToken.ps1

# Returns @{ Authorization = "Bearer <JWT>"; "Content-Type" = "application/json"; Accept = "application/json" }
```

**Encrypted creds at:**
`agenttools\SecureCredentialManager\hackenproof_creds.json.encrypted`

**Auth format:** Bearer JWT token (NOT Basic Auth, NOT PAT)

**Account user ID:** `6a46cfa040041c0011016249` (from JWT `sub` claim)

**Token expiry:** 2030-12-31 — no rotation required until then.

### JWT Details (decoded)

```json
{
  "sub": "6a46cfa040041c0011016249",
  "scp": "user",
  "exp": 1924923600,
  "iat": 1783025658,
  "jti": "a341f6eb-9049-4f27-a37c-d292604318a3"
}
```

### Saving credentials (direct write — avoids special char issues)

```powershell
$OutFile = '~/security-ops-workspace\agenttools\SecureCredentialManager\hackenproof_creds.json.encrypted'
$payload = [ordered]@{
    Username = 'H0aixd'
    ApiToken = '<JWT_HERE>'
    BaseUrl  = 'https://hackenproof.com/api/v1'
    Notes    = 'HackenProof JWT Bearer token — encrypted DPAPI CurrentUser — expires 2030-12-31'
} | ConvertTo-Json -Compress
$secure = ConvertTo-SecureString -String $payload -AsPlainText -Force
($secure | ConvertFrom-SecureString) | Set-Content -Path $OutFile -NoNewline -Force
```

---

## CRITICAL: Cloudflare Bot Protection

**HackenProof's entire API is behind Cloudflare Managed Challenge.** Standard HTTP clients (curl, PowerShell `Invoke-RestMethod`, WSL curl) are blocked — even with browser User-Agent headers.

- `api.hackenproof.com` — does not exist (DNS failure)
- `hackenproof.com/api/v1/*` — Cloudflare challenge on all endpoints

### Working approach: Playwright with active browser session

API calls must be made from a browser that has already solved the Cloudflare challenge and holds a valid `cf_clearance` cookie. Use Playwright MCP:

```
# Requires Chrome launched with --remote-debugging-port=9222
# and an active logged-in session at hackenproof.com
```

```javascript
// Via Playwright MCP — navigate first to establish CF session, then hit API
// browser_navigate: https://hackenproof.com
// browser_evaluate: fetch('/api/v1/programs', { headers: { Authorization: 'Bearer <TOKEN>' } })
```

### Alternative: extract cf_clearance from browser

1. Open hackenproof.com in Chrome, solve any CF challenge
2. Copy `cf_clearance` cookie value from DevTools → Application → Cookies
3. Include in requests:

```bash
curl -s "https://hackenproof.com/api/v1/programs" \
  -H "Authorization: Bearer <JWT>" \
  -H "Cookie: cf_clearance=<VALUE>" \
  -H "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
```

---

## Base URL

```
https://hackenproof.com/api/v1/
```

Note: `api.hackenproof.com` does NOT exist — the API lives on the main domain.

---

## Known Endpoints (from Cloudflare challenge responses)

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/programs` | GET | List programs (CF-protected) |
| `/api/v1/me` | GET | Current user profile |
| `/api/v1/researcher/profile` | GET | Researcher profile |

All return Cloudflare challenge or 403 without a valid browser session.
