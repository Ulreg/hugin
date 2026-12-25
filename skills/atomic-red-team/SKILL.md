---
name: atomic-red-team
description: Red Canary's Invoke-AtomicRedTeam PowerShell module + the atomic-red-team atomics test corpus, for MITRE ATT&CK technique-level detection validation — reference notes from a separate Windows security workstation; NOT installed inside ARTEX's own Debian container.
trigger: atomic red team, invoke-atomicredteam, invoke-atomictest, atomic test, mitre attack technique test, detection validation, purple team test, getprereqs, execute atomic test
---

# Atomic Red Team — Reference Only, Not Installed in ARTEX

Red Canary's small, single-technique attack simulation framework, used to validate that detections
actually fire for a given MITRE ATT&CK technique.

**Correction**: everything below (the `Documents\PowerShell\Modules\...` path, `Install-Module`,
`Invoke-AtomicTest`) describes a PowerShell module on a *different*, Windows-based security workstation —
it cannot run inside ARTEX's own Debian container, which has no PowerShell. The "sigma-detection-pipeline"/
"defender-incident-response"/"alert-tuning" skills this file cross-references also don't exist in ARTEX's
skill library; those links are dead here. Treat the rest of this file as general background on what
Atomic Red Team is and how it's normally used, not as a description of an ARTEX-usable capability.

## Location

```
Module: Documents\PowerShell\Modules\Invoke-AtomicRedTeam\2.3.0  (installed via Install-Module, PSGallery)
Atomics: tools\BlueTeamTools\atomic-red-team\atomics\             (redcanaryco/atomic-red-team, shallow clone)
```

## Why installed this way, not via the official bootstrap script

Red Canary's own install docs recommend piping their bootstrap script through `IEX (IWR ...)` — that both installs the module *and* fetches the atomics content pack in one step. Deliberately avoided here in favor of separate, inspectable steps (`Install-Module` from PSGallery directly, then a plain `git clone` of the atomics repo) — blindly `IEX`-ing a remote script isn't something to do reflexively even for trusted upstream tooling.

## Confirmed working (dry-run only)

```powershell
Import-Module invoke-atomicredteam
$PathToAtomicsFolder = "~/security-ops-workspace\tools\BlueTeamTools\atomic-red-team\atomics"
Invoke-AtomicTest T1059.001 -GetPrereqs -PathToAtomicsFolder $PathToAtomicsFolder
```

This walks every atomic test under a technique and reports whether its prerequisites are met (e.g. "SharpHound.ps1 must be located at ExternalPayloads\SharpHound.ps1", "PSRemoting must be enabled", "Homedrive must be an NTFS drive") — some prereqs get auto-satisfied (downloading a required payload), others just report failed (e.g. `Enable-PSRemoting` needs an elevated session; the `AtomicTestHarnesses` module isn't installed). None of this executes attack technique code.

## Running an actual test (the deliberate next step, not done yet)

```powershell
# Still just staging, still safe:
Invoke-AtomicTest T1059.001 -GetPrereqs -PathToAtomicsFolder $PathToAtomicsFolder

# This actually runs the technique — think about the target first:
Invoke-AtomicTest T1059.001 -PathToAtomicsFolder $PathToAtomicsFolder
```

**Before ever adding `-ExecuteTest`/dropping `-GetPrereqs`:** decide the target deliberately. This was explicitly scoped out of the initial setup — running attack-technique simulations against production Acme infrastructure without a specific, chosen, isolated target is exactly the kind of thing **pentest-lab-environments** already establishes the convention against (host-only/NAT-only networks, never bridged to production). Point `Invoke-AtomicTest` (which just runs locally on whatever machine invokes it — there's no separate "target" parameter, it always executes on the local host) at a dedicated test VM, not a random production endpoint, by literally running the command *from* that VM.

## Cleanup after a real run

Every atomic technique folder has a matching `-Cleanup` switch:

```powershell
Invoke-AtomicTest T1059.001 -Cleanup -PathToAtomicsFolder $PathToAtomicsFolder
```

Always run cleanup after a real (non-dry-run) execution — atomics create real artifacts (files, registry keys, processes) that Cleanup is specifically designed to remove.

## Detection-Mapping Index (upstream feature, confirmed present 2026-08-23)

The `atomics/` repo ships an `atomics/Indexes/` directory not previously called out in this skill: CSV and Markdown indexes mapping every ATT&CK technique to its available atomic tests by platform (Windows/Linux/macOS/cloud/container), plus ready-made **Attack-Navigator-Layers** JSON files for the MITRE ATT&CK Navigator. Useful for this workspace specifically because it gives a direct technique → atomic-test lookup when deciding which test would validate a given **sigma-detection-pipeline** rule, and the Navigator layers give a visual coverage map (which techniques have a corresponding Sigma rule vs. an available atomic test) without hand-building one.

## Related Skills

- **[sigma-detection-pipeline](../sigma-detection-pipeline/SKILL.md)** — the detections this tool is meant to validate once actually run
- **[caldera-adversary-emulation](../caldera-adversary-emulation/SKILL.md)** — the orchestrated/multi-technique counterpart to this single-technique tool
- **[defender-incident-response](../defender-incident-response/SKILL.md)** / **[alert-tuning](../alert-tuning/SKILL.md)** — where the resulting detection signal (or lack of it) gets triaged/tuned
- **[pentest-lab-environments](../pentest-lab-environments/SKILL.md)** — the isolated-network convention that should govern any real execution target
