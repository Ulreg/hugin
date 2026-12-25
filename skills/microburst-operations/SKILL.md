---
name: microburst-operations
description: Invoke this skill when Azure/Entra ID security assessment is in scope and a Windows host with PowerShell and the Az/AzureAD modules has already been reached (e.g. a compromised AVD session host or jump box) — it documents NetSPI's real MicroBurst PowerShell toolkit for subscription/resource/storage/Key Vault/app-service enumeration and credential hunting. Do not invoke this for recon runnable from ARTEX's own Linux container; MicroBurst is PowerShell-only.
trigger: microburst, azure assessment, azure security, netspi
---

# MicroBurst — Azure Security Assessment (PowerShell, Windows-host-only)

[MicroBurst](https://github.com/NetSPI/MicroBurst) is a real, actively-referenced PowerShell
toolkit by NetSPI for assessing Microsoft Azure security. The original description of its purpose
was accurate on substance; what was missing was where it can actually run from in this
environment.

## Where this runs — not from ARTEX's container

ARTEX's own container is Debian Linux with no PowerShell, no .NET runtime, and no Az/AzureAD
PowerShell modules. MicroBurst cannot be invoked directly from ARTEX. The realistic path for an
internal/hybrid engagement against Acme's tenant is:

1. Reach a Windows host that already has (or can be given) PowerShell + the `Az`/`AzureAD`/
   `AzureRM`/`MSOnline` modules — in this environment that means something like a compromised AVD
   session host or an internal jump box, not ARTEX's own container.
2. Run the relevant MicroBurst module(s) from that host, authenticated as whatever identity was
   reached.
3. Pull the output files back for analysis.

**Alternative worth considering first**: Acme's own security team (the sibling Engineer
workspace) already runs equivalent Azure/Entra recon via direct Microsoft Graph/ARM REST calls
under its own app registration (`Security Agent Access`, scopes documented in that workspace's
`CLAUDE.md`). If the goal is read-only Azure posture data rather than simulating what an attacker
with a compromised endpoint could pull, that existing, already-authorized path is cleaner than
standing up MicroBurst from a freshly-compromised host. ARTEX does not have those credentials
itself — this is a note for the operator's judgment call, not something ARTEX can invoke on its
own.

## What MicroBurst actually contains

Organized by function, not by a single "Invoke-AzureEnum.ps1" entry point (no such unified script
exists — MicroBurst is a collection of ~30 standalone `.ps1` scripts, loaded from the repo's
`MicroBurst.psm1` module or run individually):

| Category | Representative functions |
|---|---|
| Subscription/resource enumeration | `Get-AzureDomainInfo` — dumps subscription info (resources, resource groups, role assignments) to CSV/txt via authenticated ARM calls |
| Storage | `Invoke-EnumerateAzureBlobs` — brute-forces `<name>.blob.core.windows.net` storage account names (optionally Bing-assisted) and lists public containers/blobs; `Get-AzureStorageKeysREST` / related storage-key dumping functions |
| Key Vault | `Get-AzureKeyVaults-Automation` — reads Key Vault keys/secrets reachable through an Automation Account's RunAs identity or stored credentials |
| App Services | functions for dumping App Service / Function App configuration (connection strings, app settings) where the assessing identity has read access |
| Credentials | Automation Account RunAs certificate/credential extraction, VM custom-script-extension credential hunting |

Verify the exact current function names against the live repo
(`https://github.com/NetSPI/MicroBurst`) before use — the toolkit has been refactored over time
(AzureRM-based functions deprecated in favor of `Az` module equivalents), so a cached list can go
stale.

## Usage (on the reached Windows host, not in ARTEX)

```powershell
Import-Module .\MicroBurst.psm1
Get-AzureDomainInfo -folder C:\temp\azure_recon -Verbose
Invoke-EnumerateAzureBlobs -Base acme -Permutations .\permutations.txt
```

## Output & Interpretation

Output is typically CSV/txt dumps of enumerated resources, role assignments, and any credentials
or secrets the assessing identity could reach. Review for overly permissive role assignments,
publicly-readable storage, and reachable secrets — then cross-reference against what the Engineer
workspace's own azure-security-operations tracking already knows about the same tenant, since
duplicate findings there aren't new.

## Safety & Authorization

Use requires written engagement authorization. Running MicroBurst against Acme's own tenant is
in scope only under the same engagement authorization that covers the rest of an ARTEX internal
test — see this repo's `CLAUDE.md` Authorization & Rules of Engagement section, including the hard
exclusion on any destructive or data-modifying action without explicit operator sign-off for that
specific action.
