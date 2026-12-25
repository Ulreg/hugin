---
name: sysinternals-toolkit
description: Reference for the Microsoft Sysinternals suite (Process Explorer, Process Monitor, Autoruns, Sigcheck, PsTools, Sysmon, Handle, TCPView, and related security/forensics utilities) — tool-by-tool capabilities, CLI syntax, and how each would actually get run against a Acme endpoint given the environment's real remote-access and EDR posture.
trigger: sysinternals, process explorer, procexp, procmon, process monitor, autoruns, autorunsc, sigcheck, psexec, pstools, sysmon, sysmon config, tcpview, tcpvcon, handle.exe, listdlls, psloglist, logonsessions, accesschk, accessenum, sdelete, disk2vhd, streams.exe, alternate data stream, ADS detection, mark russinovich tools, windows sysinternals, sysinternals live, autostart extensibility point, ASEP
---

# Sysinternals Toolkit

Reference for Microsoft's Sysinternals suite — the free, portable Windows diagnostic/security utilities created by Mark Russinovich (Sysinternals.com, acquired by Microsoft, now documented at `learn.microsoft.com/sysinternals`). Content below is drawn directly from the current Microsoft Learn tool pages plus the official field guide (*Troubleshooting with the Windows Sysinternals Tools*, 2nd ed., Russinovich & Margosis — see Reference section).

## Correction — this content describes a different environment

**The "deployment status" and "reaching a Acme endpoint" framing below was copied from a separate
workspace** (an internal IT/security operations repo with its own Defender for Endpoint tenant, Sentinel
workspace, and remote-exec tooling) — none of that exists inside ARTEX's own container, and `agenttools/`,
`tools/BlueTeamTools/`, `remote-exec-operations`, `defender-api`, and the Sigma rule names below are not
part of this repo. Read the technique reference further down (Process Explorer/Procmon/Autoruns/Sigcheck/
PsExec/Handle/ListDLLs/TCPView/Sysmon/etc. syntax) as accurate general Sysinternals knowledge — it is.

**How this would actually apply to an ARTEX engagement**: these are Windows-only portable EXEs. ARTEX's
own container can't run them directly (no Windows). The realistic path is staging one onto an
already-reached Windows target (via an existing shell/session on that host) and running it there — the
same pattern as `peass-ng-operations`'s winPEAS or `windows-privesc`'s target-side tooling — not invoking
them from inside ARTEX itself.

---

## Process & System Utilities (IR / malware triage)

### Process Explorer

GUI tool — "Task Manager on steroids." Two panes: top pane is a live process tree (parent→child hierarchy, so an unexpected child under `winword.exe` or `svchost.exe` jumps out visually); bottom pane switches between **handle mode** (open files/registry keys/synchronization objects/ports for the selected process) and **DLL mode** (loaded DLLs and memory-mapped files, with path/version/signature columns). Has a powerful reverse search — find which process holds a given handle or has a given DLL loaded, without walking every process by hand.

- **VirusTotal integration**: Options menu enables per-process hash submission/lookup against VirusTotal directly in the process list — flags processes with non-zero AV detections inline, no separate upload step.
- **Verify Image Signatures**: options-menu toggle that checks each process image's digital signature and surfaces unsigned/invalid-signature binaries as a column, same signing-verification concept as Sigcheck but live and per-process.
- Related command-line siblings: **Handle** (CLI handle viewer), **ListDLLs** (CLI DLL viewer), **PsList**/**PsKill** (CLI process list/kill, local or remote).
- Runs on Windows 11 / Server 2016+. No meaningful command-line automation mode — this is an interactive-only tool (path 1 above).

### Process Monitor (Procmon)

Combines the old *Filemon* + *Regmon* into one real-time file system / registry / process-thread / network activity monitor. v4.1 (Aug 2026) added an IPC event class for named pipes and mailslots. Non-destructive filtering — set/change filters without losing already-captured events — plus full thread stacks with symbol support per operation, making root-cause identification realistic even on noisy systems.

**Filter syntax**: right-click any column value in the event grid → "Include"/"Exclude" adds it to the filter stack instantly; the Filter dialog (Ctrl+L) builds arbitrary `Column / Relation / Value / Action` rules (e.g. `Process Name is malware.exe Include`, `Operation begins with RegSetValue Include`). Filters can reference any event property, not just visible columns.

**Boot logging**: Options → Enable Boot Logging captures all operations from very early boot (before Procmon itself would normally start) — the events accumulate in a kernel buffer and get written out the next time Procmon runs after reboot. This is the mechanism for catching what a persistence mechanism or rootkit does at boot, before user-mode tooling is up.

**Command-line switches** (for scripted capture, e.g. staged via Live Response or a logon script):

```
Procmon.exe /AcceptEula /Quiet /Minimized /BackingFile C:\capture.pml
Procmon.exe /AcceptEula /LoadConfig filter.pmc /BackingFile C:\capture.pml /Terminate
```

- `/AcceptEula` — suppress EULA prompt
- `/Quiet` — no splash/dialogs
- `/Minimized` — start minimized to tray
- `/BackingFile <path>` — write directly to a `.pml` file instead of RAM (needed for long unattended captures)
- `/LoadConfig <path.pmc>` — apply a saved filter/column configuration on launch
- `/SaveAs <path>` — export the current or a loaded trace (`.pml` native, or `.csv`/`.xml`)
- `/Runtime <seconds>` — auto-stop capture after N seconds (useful for a bounded malware-detonation window)

**Capturing malware behavior**: standard pattern is boot logging (if persistence is suspected) or a time-boxed live capture around detonating/re-triggering the sample, filtered down to the suspect process tree (`Process Name is <sample>.exe` or `PID is <n>`, include child processes), then read the resulting file/registry/process/network event stream chronologically to reconstruct exactly what the sample touched — this is the workflow the field guide's Chapter 20 ("Malware") and Chapter 5 (Procmon) build out in detail.

### Autoruns / autorunsc.exe

**The most comprehensive Auto-Start Extensibility Point (ASEP) enumerator available** — broader coverage than Task Manager's Startup tab or any single registry-key check. GUI tabs and the CLI's `-a` category letters map to the same set of ASEP categories:

| `-a` flag | Category | | `-a` flag | Category |
|---|---|---|---|---|
| `b` | Boot execute | | `l` | Logon startups (default) |
| `d` | AppInit DLLs | | `m` | WMI entries |
| `e` | Explorer add-ons (shell extensions, BHOs) | | `n` | Winsock protocol/network providers |
| `g` | Sidebar gadgets | | `o` | Codecs |
| `h` | Image hijacks | | `p` | Printer monitor DLLs |
| `i` | Internet Explorer add-ons | | `r` | LSA security providers |
| `k` | Known DLLs | | `s` | Autostart services + non-disabled drivers |
| | | | `t` | Scheduled tasks |
| | | | `w` | Winlogon notification DLLs |

Use `-a *` for everything. **Hide Signed Microsoft Entries** (GUI option, or `-m` on the CLI) is the single highest-value filter for triage — it collapses the list from hundreds of entries down to the handful of third-party/unsigned items worth actually reviewing.

**autorunsc.exe (CLI/scriptable form)** — this is the form to run across many machines for a persistence audit:

```
autorunsc -a * -c -h -s -m -accepteula > autoruns_%COMPUTERNAME%.csv
```

| Flag | Meaning |
|---|---|
| `-a <*|bdeghiklmnoprstw>` | Category selection (table above) |
| `-c` / `-ct` | CSV output (comma / tab-delimited) — the scriptable output format |
| `-x` | XML output |
| `-h` | Show file hashes |
| `-s` | Verify digital signatures |
| `-m` | Hide Microsoft-signed entries |
| `-t` | Normalized UTC timestamps (`YYYYMMDD-hhmmss`) |
| `-u` | With VirusTotal enabled: show only unknown/flagged files; without it: show only unsigned files |
| `-v[rs]` | Query VirusTotal by hash; `r` opens reports for non-zero detections, `s` uploads unknown files |
| `-vt` | Accept VirusTotal ToS non-interactively |
| `-z <offline path>` | Scan an **offline** Windows image (mounted VHD/dead disk) instead of the live system — directly useful for forensic imaging workflows (pairs with Disk2vhd below) |
| `user` (positional) | Scan a specific user's profile, or `*` for all profiles |

A fleet-wide scripted persistence audit is realistically `autorunsc -a * -c -h -s -m -accepteula` run per-host (via whatever remote channel is actually live — see the gap analysis above) with results aggregated centrally; this is the CLI-equivalent of what Autoruns' GUI shows interactively on one box at a time.

### Sigcheck

Command-line file-signature and version-info dumper; the tool for hunting **unsigned binaries** and (via the `-i` flag) distinguishing **catalog-signed** binaries (signed indirectly via a separate `.cat` file rather than an embedded Authenticode signature — common for in-box Windows components) from binaries with no valid signature chain at all.

```
sigcheck -u -e -s c:\windows\system32          Unsigned executables, recursive
sigcheck -i -s c:\windows\system32              Show catalog name + signing chain for everything
sigcheck -h -c -s c:\some\dir > hashes.csv       Hash-only CSV pass (for later offline VT lookup via -o)
sigcheck -vt -v -e -s c:\windows\system32        VirusTotal lookup by hash, executables only
```

Key flags: `-a` (extended version info incl. entropy), `-c`/`-ct` (CSV), `-e` (treat as executable regardless of extension — catches renamed payloads), `-h` (hashes), `-i` (catalog name + signing chain), `-m` (dump manifest), `-r` (skip revocation check — useful offline), `-s` (recurse), `-u` (VT-unknown/flagged, or unsigned-only without VT), `-v[rs]` (VirusTotal query, `r`=open report, `s`=upload unknown), `-vt` (accept VT ToS silently), `-o` (offline VT lookup against a CSV of hashes previously captured with `-h` — the intended workflow for scanning an air-gapped/offline system), `-accepteula`. Canonical unsigned-binary hunt: `sigcheck -u -e c:\windows\system32`.

### PsExec and the PsTools suite

**PsExec** — lightweight remote process execution without installing any client/agent on the target first; relies on the admin share (`\\host\ADMIN$`) plus a temporary service PsExec installs to broker execution, then removes. Core syntax:

```
psexec \\host -u DOMAIN\user -p pass -i cmd                 Interactive remote shell
psexec \\host -c -f test.exe                                 Copy + run an executable
psexec \\host -s -i regedit.exe                               Run as SYSTEM, interactive
psexec @targets.txt -accepteula ipconfig /all                Fan out to a list of hosts
```

Key flags: `-i [session]` (interactive with the target desktop — required for any console/GUI app), `-s` (run as SYSTEM), `-h` (use the elevated token if available, Vista+), `-l` (run as a stripped-down limited user), `-c [-f|-v]` (copy the binary over first, optionally forcing/version-checking overwrite), `-d` (don't wait for completion), `-w` (working directory), `-a n,n` (CPU affinity), `\\*` or `@file` (fan out to all domain computers or a list), `-accepteula`/`-nobanner`. Credentials and the command line are encrypted in transit; if no `-u` is given it runs impersonating the caller's own context with no network-resource access.

**PsTools suite** (all downloadable as one package, all support remote targets, none requires installing anything on the target beyond standard admin-share access):

| Tool | Purpose |
|---|---|
| PsExec | Execute processes remotely |
| PsFile | Show files opened remotely |
| PsGetSid | Display the SID of a computer or user |
| PsInfo | System information dump (also absorbed PsUptime's functionality) |
| PsPing | Network performance/latency measurement |
| PsKill | Kill processes by name or PID |
| PsList | Detailed process listing |
| PsLoggedOn | See who's logged on locally and via resource sharing |
| PsLogList | Dump event log records (see below) |
| PsPasswd | Change account passwords |
| PsService | View/control services |
| PsShutdown | Shut down or reboot a computer |
| PsSuspend | Suspend processes |

> **Overlap/conflict note — read before ever running PsExec here.** PsExec's own Microsoft Learn page states plainly: *"some anti-virus scanners report that one or more of the tools are infected with a 'remote admin' virus... they have been used by viruses, which is why they trigger virus notifications."* That's not incidental — PsExec is functionally in the same class of tool this workspace's **`software-management`** skill actively hunts as unauthorized remote-access/RMM tooling (AnyDesk, TeamViewer, ScreenConnect, etc.), and MDE/Sentinel commonly carry detections specifically for `PsExec.exe` / `PSEXESVC` service creation as a lateral-movement indicator (it's a documented technique in `tools/RedTeamTools/hacktricks/.../psexec-and-winexec.md`). Separately, this workspace already has a purpose-built, audited channel for the exact problem PsExec solves — **`remote-exec-operations`** (cert-based WinRM/PSRemoting + Azure Run-Command, with dedicated Sentinel logging as the compensating control), *if and when it's actually deployed* — see the gap analysis above. **Do not introduce PsExec as a parallel, unlogged remote-execution path in this environment.** If a legitimate need arises to run something remotely, prefer whatever remote-exec channel is actually live and audited; if PsExec activity is ever observed against a Acme host and wasn't initiated by IT, treat it with the same suspicion `software-management` gives an unexpected RMM agent.

### Handle

CLI handle viewer — same data as Process Explorer's handle-mode pane, but scriptable and searchable from the command line. Its most common IR use: finding what process has a specific file or path locked/open.

```
handle -a -u -p exp                 All handle types, owning user shown, processes starting with "exp"
handle windows\system32             Search mode: which process(es) reference this path fragment (case-insensitive)
handle -c <hex-handle> -p <pid> -y  Force-close a specific handle (WARNING: can destabilize the process/system)
```

Flags: `-a` (all handle types, not just files — ports, registry keys, sync objects, threads, processes), `-l` (pagefile-backed sections only), `-s` (summary count by handle type), `-u` (show owning user), `-v`/`-vt` (CSV output), `-p <name|pid>` (scope to matching processes), `-c`/`-y` (close a handle / skip confirmation — destructive, use with care), trailing `name` argument triggers search mode. Requires administrative privilege.

### ListDLLs

CLI DLL/loaded-module viewer — the command-line counterpart to Process Explorer's DLL-mode pane.

```
listdlls -v outlook                 DLLs loaded by Outlook, with version info
listdlls -u                         Unsigned DLLs loaded anywhere on the system
listdlls -d mso.dll                 Which processes have mso.dll loaded
listdlls -r                         Flag DLLs relocated because they didn't load at their preferred base address
```

`-r` flags relocated DLLs (a classic side-effect of DLL hijacking/base-address collisions worth investigating), `-u` restricts to unsigned only, `-v` adds version info, positional argument is a process name/PID or (with `-d`) a target DLL name to reverse-search across all processes.

### TCPView / Tcpvcon

TCPView is the GUI live view of every TCP/UDP endpoint on the box plus its owning process — effectively `netstat` with process attribution, auto-refresh, and color-coded state changes (new = green, changed = yellow, closed = red). **Tcpvcon** is the bundled CLI equivalent:

```
tcpvcon -a -n              All endpoints (not just ESTABLISHED), no reverse-DNS resolution
tcpvcon -c                 CSV output — the form to script/pipe into an IOC comparison
```

Flags: `-a` (show all endpoints; default is established TCP only), `-c` (CSV), `-n` (skip address resolution — faster, avoids DNS side effects during an active investigation). Use case: spot-check a host for connections to a suspect IP/port when you don't want to wait on MDE's `DeviceNetworkEvents` table to populate, or to correlate a live connection back to the exact owning process during an active-intrusion console session.

### PsLogList

CLI Event Log dumper, local or remote, notable for authenticating with different/elevated credentials than the caller's own session and for pulling correctly-rendered message strings from the remote host itself (not just raw IDs).

```
psloglist -s -i 4625 \\host System                          Comma-delimited failed-logon events, local channel
psloglist -a 08/01/26 -b 08/23/26 -o "Microsoft-Windows-Sysmon" Sysmon                Date-bounded, source-filtered (if Sysmon were deployed)
psloglist @targets.txt -u domain\user -p pass -n 200 Security                        Fan out across a host list with alternate creds
```

Flags mirror the general PsTools pattern: `-s`/`-t` (delimited, script-friendly output), `-a`/`-b` (after/before date bounds), `-m`/`-h`/`-d` (limit to last N minutes/hours/days), `-n` (last N records), `-i`/`-e` (include/exclude specific event IDs, up to 10 each), `-o`/`-q` (include/exclude by event source), `-f` (filter by type letter, e.g. `w` for warnings), `-w` (tail new events as they occur, local only), `-r` (oldest-first), `-x` (extended data), `-u`/`-p` (remote credentials), `@file` (host list fan-out).

---

## Security-Specific Tools

### Sysmon

*System Monitor* — installs as a resident boot-start driver + protected-process service that logs detailed system activity to `Applications and Services Logs\Microsoft\Windows\Sysmon\Operational`. **This is the one tool in the suite that, if deployed, would become a standing telemetry source** rather than an on-demand triage tool — which is exactly why it's flagged as not deployed here rather than silently assumed.

**Why it complements MDE rather than replacing it**: Sysmon's event schema captures granular, low-level artifacts (full command lines with parent/child correlation via `ProcessGuid`/session `GUID`, per-event file/registry/pipe/WMI detail, `CreateRemoteThread` and raw-disk-read detection, hash-on-create for every image/driver load) that MDE's own telemetry doesn't expose at the same granularity or retention. Sysmon explicitly does *not* do any analysis, blocking, or self-defense against an attacker — it is a logging-only complement to an actual EDR/AV stack, never a substitute for one. In this tenant, MDE remains the sole protection/response engine regardless of whether Sysmon is ever added purely as an additional log source.

**Install/config CLI**:
```
sysmon64 -accepteula -i config.xml       Install service+driver with a config file
sysmon64 -c config.xml                   Update the config of an already-installed instance
sysmon64 -c                              Dump current config
sysmon64 -c --                           Reset to default config
sysmon64 -s                              Print the full event schema
sysmon64 -u [force]                      Uninstall
```

**Config XML structure** — root `<Sysmon schemaversion="...">`, global options (`HashAlgorithms` — SHA1/MD5/SHA256/IMPHASH/`*` for all; `CheckRevocation`; `DnsLookup`; `ArchiveDirectory` for copy-on-delete captures), then an `<EventFiltering>` block containing one tag per event type (below), each with `onmatch="include"` (log only matches) or `onmatch="exclude"` (log everything except matches — exclude rules always win over include rules for the same event type). Field rules support `is`/`is any`/`is not`/`contains`/`contains any`/`excludes`/`begin with`/`end with`/`image` (path-or-name match) conditions; `<RuleGroup groupRelation="and|or">` overrides the default OR-between-rules-of-the-same-field/AND-between-different-fields behavior.

```xml
<Sysmon schemaversion="4.82">
  <HashAlgorithms>*</HashAlgorithms>
  <EventFiltering>
    <DriverLoad onmatch="exclude">
      <Signature condition="contains">microsoft</Signature>
    </DriverLoad>
    <NetworkConnect onmatch="include">
      <DestinationPort>443</DestinationPort>
      <DestinationPort>80</DestinationPort>
    </NetworkConnect>
  </EventFiltering>
</Sysmon>
```

**Event ID reference** (the schema most worth having on hand during any future Sysmon evaluation):

| ID | Event | ID | Event |
|---|---|---|---|
| 1 | Process creation (full command line + parent) | 16 | Sysmon configuration change |
| 2 | File creation time changed (anti-forensic tell) | 17 | Named pipe created |
| 3 | Network connection (disabled by default) | 18 | Named pipe connected |
| 4 | Sysmon service state change | 19–21 | WMI filter / consumer / consumer-to-filter binding (WMI persistence) |
| 5 | Process terminated | 22 | DNS query |
| 6 | Driver loaded | 23 | File delete (archived to `ArchiveDirectory`) |
| 7 | Image/DLL loaded (disabled by default — high volume) | 24 | Clipboard content changed |
| 8 | CreateRemoteThread (classic injection technique) | 25 | ProcessTampering (hollowing/herpaderping detection) |
| 9 | RawAccessRead (`\\.\` raw volume reads — exfil/AV-evasion tell) | 26 | File delete logged (not archived) |
| 10 | ProcessAccess (e.g. handle opened to LSASS — credential-theft tell) | 27 | FileBlockExecutable |
| 11 | FileCreate (autostart-location/drop-directory monitoring) | 28 | FileBlockShredding (blocks SDelete-style overwrite) |
| 12–14 | RegistryEvent (create/delete, value-set, rename) | 29 | FileExecutableDetected |
| 15 | FileCreateStreamHash (captures Mark-of-the-Web/Zone.Identifier ADS on download) | 255 | Error |

### LogonSessions

Lists every currently active logon session (there are almost always more than one), and with `-p` the processes running under each — surfaces sessions a user wouldn't expect (e.g. a stray RemoteInteractive session alongside their console one).

```
logonsessions -p        Show processes per session
logonsessions -c        CSV output
```

### AccessChk / AccessEnum

Both answer "who has what access to X," from different angles:

- **AccessChk** (CLI) — effective-permissions reporting against files, directories, registry keys, services, processes, kernel objects, shares, and Windows account rights, scoped to a specific user/group or dumped for everyone in the security descriptor. Notable flags: `-c` (service, `*` for all — pairs with `-w` to find services any given group can reconfigure, a privesc-relevant question), `-k` (registry key), `-o` (Object Manager namespace, e.g. `\basednamedobjects`), `-p` (process, with `-f` for full token/privilege dump), `-w`/`-r`/`-n` (filter to write/read/no-access only), `-e` (explicit integrity levels only). Canonical example: `accesschk -wuo everyone \basednamedobjects` — global objects Everyone can modify.
- **AccessEnum** (GUI) — recursive tree view of read/write/deny across a directory or registry hive, built specifically to make "where did we leave a security hole" visually obvious without constructing individual AccessChk queries first. Good first pass before drilling in with AccessChk on a specific finding.

### SDelete

DoD 5220.22-M-compliant secure file/free-space overwrite tool.

```
sdelete -p 3 -s -q C:\evidence\sample.exe    Overwrite (3 passes), recurse, quiet
sdelete -p 1 -z C:                            Zero all free space on C: (post-cleanup)
```

`-p <n>` passes (default 1), `-r` (strip read-only), `-s` (recurse), `-c`/`-z` (clean/zero free space on a whole volume — note this requires the target to be a bare drive letter/disk with no mounted volumes for `-c`/`-z` against a physical disk), `-f` (force ambiguous letter-only args to be treated as file/dir not disk), `-q` (quiet).

> **Dual-use / anti-forensic warning**: SDelete is exactly the kind of tool an attacker uses to destroy evidence after an intrusion (overwriting logs, tools, staged data before exfil cleanup) — Sysmon's Event ID 28 (`FileBlockShredding`) exists specifically to detect and block SDelete-style shredding. If SDelete usage is ever observed on a Acme host outside of an authorized IT/security action, treat it as an anti-forensics indicator, not routine disk hygiene. Conversely, for our own legitimate use (e.g., securely wiping a drive after decommissioning hardware, or scrubbing a sensitive export once archived), it is the correct DoD-standard tool.

---

## Disk / Boot Forensics Tools

### Disk2vhd

Converts live physical volumes into VHD/VHDX files using the same Volume Shadow Copy (VSS) mechanism Windows backup uses — meaning it can snapshot a system **while it's running**, no downtime required. This is directly usable as a forensic disk-imaging step: capture a consistent point-in-time image of a compromised or suspect machine's volumes without taking it offline first, then examine the resulting VHD read-only (mount it, or point Autoruns/Sigcheck's `-z`/offline-scan modes at it) without touching the live evidence further.

```
disk2vhd c: d:\evidence\host01_snapshot.vhd
disk2vhd * d:\evidence\host01_full.vhd
```

Caveats worth knowing before relying on it for evidence collection: Virtual PC-format VHDs cap at 127GB source disk size (VHDX / Hyper-V lifts this); BitLocker-enabled volumes are not supported (must be decrypted first, which itself is an evidentiary consideration); don't attempt to boot a VHD created this way on the same source machine (disk-signature collision).

### Streams

Reveals NTFS Alternate Data Streams (ADS) — Windows built-in tools show a file's unnamed primary stream only, so a payload hidden in `file.txt:evil.dll` is invisible to Explorer/`dir` but fully readable/executable via the `file:stream` syntax.

```
streams -s C:\Users\target\Downloads         Recurse a directory, list all named streams found
streams -d suspicious.exe                    Delete any alternate streams on a specific file
```

`-s` (recurse subdirectories), `-d` (delete streams found). Directly relevant to **Mark-of-the-Web / `Zone.Identifier` detection** — every file downloaded via a browser gets a `:Zone.Identifier` ADS recording its origin zone; its presence/absence is a standard "was this file actually downloaded from the internet" check during phishing/malware triage, and Sysmon Event ID 15 (`FileCreateStreamHash`) logs the same ADS-on-download behavior automatically if Sysmon is ever deployed.

**Evidence-collection fit**: both Disk2vhd and Streams belong earlier in an IR timeline than the process/registry tools above — Disk2vhd for capturing a preservable image before further live analysis risks altering the disk, Streams for a quick sweep of a directory (Downloads, temp, startup folders) for ADS-hidden payloads once you're already looking at a specific host.

---

## Reference

**Troubleshooting with the Windows Sysinternals Tools** (2nd ed., Mark Russinovich & Aaron Margosis, Microsoft Press) — the official field guide, covers all 65+ tools with full chapters on Process Explorer (Ch. 3), Autoruns (Ch. 4), Process Monitor (Ch. 5), ProcDump (Ch. 6), PsTools (Ch. 7), plus dedicated chapters on process/diagnostic, security, Active Directory, desktop, file, disk, network, system-information, and miscellaneous utilities (Ch. 8–16), and a "Case of the Unexplained…" Part III (Ch. 17–22: error messages, crashes, hangs/sluggishness, malware, system behavior, developer troubleshooting) built from 45 real-world cases. Available via Microsoft Press Store, Amazon, O'Reilly online. This is the canonical "field guide" referenced elsewhere — confirmed accurate characterization, it is explicitly billed as *the* official guide on `learn.microsoft.com/en-us/sysinternals/`.

**Sysinternals Live** — every tool is runnable directly from the web without downloading first: browse `https://live.sysinternals.com/`, or reference `\\live.sysinternals.com\tools\<toolname>` from Explorer/a command prompt/Run dialog. Useful for on-demand interactive use (path 1 in the gap analysis above) without needing to stage files first.

## Related Skills

- **[malware-analysis](../malware-analysis/SKILL.md)** — static/dynamic analysis this toolkit's Process Monitor/Sigcheck/Autoruns triage naturally feeds into on a reached target.
- **[windows-privesc](../windows-privesc/SKILL.md)** / **[peass-ng-operations](../peass-ng-operations/SKILL.md)** — the privilege-escalation enumeration these tools would supplement once staged on a reached Windows host.
