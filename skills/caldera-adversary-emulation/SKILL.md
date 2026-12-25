---
name: caldera-adversary-emulation
description: MITRE Caldera adversary emulation platform — reference notes from a separate Windows security workstation's local install; NOT installed or verified inside ARTEX's own container.
trigger: caldera, mitre caldera, adversary emulation, sandcat agent, caldera server, caldera operation, red team platform
---

# Caldera — Reference Only, Not Installed in ARTEX

MITRE's adversary emulation platform. **Correction**: the content below (paths, PowerShell startup
commands, Windows-hosting fixes) describes a *different* machine's local setup — a separate Windows
security workstation, not ARTEX's own Debian container. Nothing here has been verified against ARTEX's
own environment, and `tools/BlueTeamTools/caldera` does not exist in this repo. Treat the rest of this
file as background knowledge about Caldera generally, not as a description of something ARTEX can invoke
today; standing up a Caldera instance for use *by* ARTEX would be new work, not something already done.

## Location

```
tools/BlueTeamTools/caldera/          ← mitre/caldera, cloned --recursive (pulls all plugin submodules)
  venv/                               ← Python deps (pip install -r requirements.txt)
  plugins/magma/dist/                 ← built VueJS frontend (npm install && npm run build)
  conf/default.yml                   ← patched, see below
```

## Starting it

```powershell
cd tools/BlueTeamTools/caldera
$env:PYTHONUTF8 = 1; $env:PYTHONIOENCODING = 'utf-8'
venv\Scripts\python.exe server.py --insecure
```

`--insecure` uses the default admin/admin-style accounts from `conf/default.yml` — fine for local-only use, not something to expose beyond `127.0.0.1`. Confirmed via `curl http://127.0.0.1:8888/` → `200`. **Stop it when not actively using it** (`taskkill /F /PID <pid>` — check `netstat -ano | findstr :8888` for the real listening PID; the PID returned by the launching shell isn't always the one that ends up bound to the port under Windows' asyncio ProactorEventLoop).

## Windows-hosting issues fixed to get here (Caldera is developed/tested primarily on Linux/Mac)

1. **`host: 0.0.0.0` in `conf/default.yml` crashes the server on startup.** Caldera's own `event_svc.py` fires a "ready" event by opening a websocket connection *to itself* using the configured host as the connection target. `0.0.0.0` is valid for *binding* (listen on all interfaces) but Windows' socket stack rejects it as a *connection target* — `OSError: [WinError 1214] The format of the specified network name is invalid`, which is unhandled and kills the whole event loop. **Fix:** changed both `host: 0.0.0.0` → `127.0.0.1` and `app.contact.http`/`app.contact.websocket` from `0.0.0.0:port` → `127.0.0.1:port` in `conf/default.yml`. This also happens to match the intended scope (local-only, no external exposure) exactly.
2. **The decorative ASCII-art startup banner crashes on legacy Windows console codepages.** The `rich` library's Windows legacy-console renderer hits `UnicodeEncodeError: 'charmap' codec can't encode...` trying to print the banner, and — critically — this happens in `server.py` *after* `"All systems ready"` is logged but *before* `loop.run_forever()`, so the crash kills an already-fully-initialized server. **Fix:** wrapped `print_rich_banner()` in `server.py` in a `try/except UnicodeEncodeError`, falling back to a plain log line. Purely cosmetic — zero functional impact.
3. **Several optional contact-channel plugins fail to bind** (DNS on port 53/8853, SSH/manx on port 8022, port 2222) with `WinError 10013`/`10048` (permission denied / address already in use) — these are non-fatal; individual contact-channel failures don't crash the core HTTP server, they just mean those specific C2 channels (DNS-based, SSH-based) aren't available. The core HTTP contact (port 8888) is unaffected.
4. **`go does not meet the minimum version of 1.19`** and the `sandcat` plugin failing to build agent binaries — Go isn't installed (or is too old) in this environment, so pre-compiled Sandcat agent binaries for Windows/Linux/macOS aren't available. Irrelevant to this pass since no agent is being deployed anyway; install/upgrade Go first if actually building and deploying a Sandcat agent later.

## Starting an actual operation (the deliberate next step, not done yet)

Standing up the server is not the same as running an emulation. An actual operation requires:
1. Deploying a Sandcat agent to a target (requires the Go toolchain fix above, or a pre-built agent binary)
2. Choosing an adversary profile (Caldera ships several under `plugins/stockpile`)
3. Explicitly launching an operation against the agent-connected host

None of this has been done. As with **atomic-red-team**, don't point this at production Acme infrastructure without a specific, deliberately-chosen, isolated target — see **pentest-lab-environments** for the existing isolated-network convention.

## Related Skills

- **[atomic-red-team](../atomic-red-team/SKILL.md)** — the single-technique counterpart; Caldera is the orchestrated/multi-step/adversary-profile version
- **[pentest-lab-environments](../pentest-lab-environments/SKILL.md)** — isolated-network convention that should govern any real operation target
- **[sigma-detection-pipeline](../sigma-detection-pipeline/SKILL.md)** — the detections a real Caldera operation would be validating
