---
name: penetration-testing-wsl
description: Invoke this skill for command patterns when running nmap, sqlmap, nuclei, ffuf, or httpx directly inside ARTEX's own Debian container against an authorized web/network target. There is no WSL in this environment — these are plain Linux shell commands, not `wsl <command>` invocations.
trigger: penetration testing, pentesting, pentest, security tools, nikto, sqlmap, gobuster, nmap, nuclei, ffuf, web vulnerability scanning, directory enumeration, sql injection testing, vulnerability assessment, security testing
---

# Penetration Testing Command Reference (ARTEX Container)

## Environment correction (read first)

This file was copied wholesale from a different Windows security workstation's setup, where
these tools ran inside a WSL (Windows Subsystem for Linux) Kali/Ubuntu distro, invoked as
`wsl <command>` from PowerShell, with an auto-`apt install` fallback and WSL↔Windows path
translation (`/mnt/c/...`).

**None of that applies here.** ARTEX is a single Debian Linux container
(`python:3.12-slim-bookworm`) — there is no Windows host, no PowerShell, no WSL layer, and no
`/mnt/c/` translation. Every command below runs directly in the container's own shell, with no
`wsl` prefix. There is also no Sentinel/Defender integration reachable from inside this
container — the original "Integration with Windows Security Tools" section (piping results into
a Log Analytics workspace / Graph Security API) described the separate Engineer workspace's
stack, not anything ARTEX can reach, and has been dropped rather than kept as dead instructions.

## Tool availability in this container

Confirmed installed and usable directly: **nmap, sqlmap (full checkout), nuclei (+10k templates
baked in), ffuf, httpx, subfinder, katana, dalfox**.

**Not installed, and not confirmed fetchable without verification:** nikto, gobuster, dirb,
feroxbuster, wapiti — the four directory/content-brute-force tools and the general-purpose web
scanner the original file built around. Don't assume `apt install` works (no confirmed
root/sudo or outbound package-mirror access from this container) or that a `go install`
toolchain exists here (Go is not in the confirmed tool list). If one of these four is genuinely
needed, treat it as "fetch via git clone and build from source, unverified" rather than treating
the apt-based auto-install pattern below as something to blindly run.

**ffuf already installed here covers the directory/content-discovery use case** the original
file assigned to gobuster/dirb/feroxbuster — use it instead of reaching for tools that aren't
present.

## No bundled wordlists

Unlike the original Kali/Ubuntu setup, `/usr/share/wordlists/` is **not populated** in this
image — no `dirb`/`dirbuster`/`rockyou`/SecLists paths are confirmed present. Bring a wordlist in
(mounted volume) or fetch one at runtime, e.g.:

```bash
git clone --depth 1 https://github.com/danielmiessler/SecLists /tmp/seclists
```

## Command Patterns

### Web vulnerability scanning

```bash
# Nuclei — template-based vulnerability scanner (10k+ templates baked into this image)
nuclei -u https://target.com -severity critical,high,medium -silent
```

### Content / directory discovery (ffuf — replaces gobuster/dirb/feroxbuster)

```bash
ffuf -u https://target.com/FUZZ -w /tmp/seclists/Discovery/Web-Content/common.txt \
  -mc 200,301,302,403 -t 20
```

### SQL injection testing

```bash
# SQLMap automated SQL injection testing
sqlmap --batch --random-agent -u "https://target.com/api/endpoint?id=1" --level=1 --risk=1

# Advanced SQLMap with tamper scripts
sqlmap --batch -u "https://target.com/search?q=test" --level=3 --risk=2 --tamper=space2comment
```

### Network scanning

```bash
# Nmap port scanning
nmap -Pn -T4 --top-ports 1000 target.com

# Service version detection
nmap -Pn -sV -sC -p 80,443 target.com
```

### Live host / tech probing

```bash
httpx -u https://target.com -status-code -title -tech-detect
```

## Penetration Testing Best Practices

1. **Authorization Required**: confirm the target is in the engagement's attached company scope
   before touching it — see `target-gate` in this repo's `CLAUDE.md`.
2. **Rate Limiting**: use `-t`/`--threads`/noise-profile settings to control scan speed and avoid
   WAF blocks; default to `quiet` (2 req/s/host) against production per the standing noise
   profile.
3. **Stealth Options**: `--random-agent` (sqlmap), `-silent` (nuclei), appropriate delays.
4. **Output Management**: save results to files for documentation and the per-engagement report.
5. **Error Handling**: expect WAF/IPS protection on production systems (403, 302 redirects) — log
   and move on rather than retrying the same block repeatedly (see `api-recon`'s WAF guidance).
6. **Scope Management**: stay inside the attached company scope; don't wildcard past it.

## Related Skills

- **[nmap-scanning](../nmap-scanning/SKILL.md)** — deeper nmap reference
- **[web-pentesting](../web-pentesting/SKILL.md)** — broader web app testing methodology this
  plugs into
- **[bbot-recon](../bbot-recon/SKILL.md)** — subdomain/attack-surface recon, already a trusted
  skill — don't duplicate its scope here
- **[payloads-all-the-things](../payloads-all-the-things/SKILL.md)** — local payload/technique
  reference to feed the tools invoked here
- **[api-recon](../api-recon/SKILL.md)** / **[api-security](../api-security/SKILL.md)** — the
  recon→exploitation pattern this file's tools support but don't themselves constitute
