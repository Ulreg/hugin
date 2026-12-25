---
name: shodan-operations
description: Invoke this skill when querying Shodan's internet-wide scan index for a target's external attack surface — host lookups by IP, org/CIDR/SSL-cert/title search, passive DNS resolution, CVE-linked exploit search, or standing monitoring alerts on a known public IP range.
trigger: shodan, shodan search, shodan lookup, shodan scan, shodan host, shodan monitor, shodan alert, shodan exploit, internet scan, internet exposure, asset exposure, exposed services, open ports internet, shodan api, internet-facing assets, attack surface internet
---

# Shodan Operations

**Boundary**: this is passive-index recon — Shodan returns what it has already scanned and indexed, it doesn't
touch the target itself (except the on-demand scan-submission call, which queues a fresh Shodan-side scan, not an
ARTEX-side one). A reachable port or a matched CVE here is a lead, not a finding: hand a live, exposed service off
to **network-services-pentesting** for service-specific attack technique, **active-directory-attacks** if it's an
AD-related service (LDAP/Kerberos/SMB), or **external-recon**/**dns-recon** to keep mapping the surrounding asset
graph. A `vuln:CVE-xxxx` hit is Shodan's banner-matching, not a confirmed vulnerability — verify before reporting it
as one.

**Environment-fit correction**: this file originally documented a different, Windows-based security workstation's
PowerShell wrapper (`Invoke-RestMethod`, a `Get-ShodanToken.ps1` DPAPI vault). **None of that exists inside ARTEX's
container** — there is no PowerShell/.NET here, and no DPAPI vault. ARTEX's container does have `curl` and `jq`
(both confirmed pre-installed), which is all the Shodan REST API actually needs — it's plain HTTPS with the API key
as a `?key=` query parameter, no special auth header. The endpoints, query filters, and credit-cost facts below are
accurate Shodan API behavior; only the invoking client changes.

**Credential-source gap**: how ARTEX would supply a live Shodan API key to a task is unconfirmed — there is no
DPAPI vault inside this container, and ARTEX's own secret-injection mechanism for a third-party API key like this
one isn't documented. The pattern below assumes the key is available as an environment variable,
`$SHODAN_API_KEY` — confirm with the operator how it's actually meant to get there (task config, company-scoped
secret, etc.) before assuming that variable is simply pre-set. Never hardcode a real key into this file or commit
one.

---

## Authentication

Shodan uses the API key as a plain query parameter — no Authorization header, no signing.

```bash
# Confirm $SHODAN_API_KEY is set, then test auth / account info
curl -s "https://api.shodan.io/account/profile?key=$SHODAN_API_KEY" | jq '{display_name, member, credits, created}'
```

Every other endpoint below follows the identical shape: `curl -s "https://api.shodan.io/<path>?key=$SHODAN_API_KEY&<params>" | jq '<filter>'`
(POST endpoints add `-X POST -d '<body>' -H "Content-Type: application/json"` or
`-H "Content-Type: application/x-www-form-urlencoded"` as shown per-section). Pipe through `jq` to pull out fields
instead of PowerShell's `Select-Object`/`ForEach-Object`.

---

## Host Lookup

Get everything Shodan knows about an IP: open ports, banners, CVEs, hostnames, org, ASN.

```bash
get_shodan_host() {
    local ip="$1"
    local r
    r=$(curl -s "https://api.shodan.io/shodan/host/$ip?key=$SHODAN_API_KEY")
    echo "$r" | jq -r '"IP: \(.ip_str) | Org: \(.org) | ASN: \(.asn) | Country: \(.country_name)"'
    echo "$r" | jq -r '"Hostnames: \(.hostnames | join(", "))"'
    echo "$r" | jq -r '"Open ports: \(.ports | join(", "))"'
    echo "$r" | jq -r '"Last updated: \(.last_update)"'
    echo "$r" | jq -r '.data[] | "  Port \(.port)/\(.transport) - \(.product // "") \(.version // "")" + (if .vulns then " CVEs: " + (.vulns | keys | join(",")) else "" end)'
}

get_shodan_host "192.0.2.10"   # Azure Firewall Hub
get_shodan_host "198.51.100.10"   # Azure App Gateway
get_shodan_host "203.0.113.10"   # SonicWall QFWMS
```

---

## Search

Search Shodan's index with filters. Returns host summaries (not full banner data).

```bash
search_shodan() {
    local query="$1"
    local page="${2:-1}"
    local r
    r=$(curl -s -G "https://api.shodan.io/shodan/host/search" \
        --data-urlencode "query=$query" --data-urlencode "page=$page" --data-urlencode "key=$SHODAN_API_KEY")
    echo "$r" | jq -r '"Total results: \(.total)"'
    echo "$r" | jq -r '.matches[] | "\(.ip_str):\(.port) | \(.org) | \(.product // "")"'
}

# Find hosts by org name
search_shodan 'org:"Acme Foods"'

# Find exposed RDP
search_shodan 'org:"Acme Foods" port:3389'

# Find hosts with specific software
search_shodan 'org:"Acme Foods" product:"SonicWall"'

# Find by SSL cert CN (catches assets even behind CDN)
search_shodan 'ssl.cert.subject.cn:"acmefoods.example"'

# Find by CIDR (if you know your public ranges)
search_shodan 'net:203.0.113.0/24'

# Count only (no credits consumed)
curl -s -G "https://api.shodan.io/shodan/host/count" \
    --data-urlencode 'query=org:"Acme Foods"' --data-urlencode "key=$SHODAN_API_KEY" | jq -r '"Total: \(.total)"'
```

---

## DNS Lookup

Resolve hostnames to IPs and vice versa using Shodan's passive DNS data.

```bash
# Forward DNS: hostname -> IP
curl -s "https://api.shodan.io/dns/resolve?hostnames=acmefoods.example,mail.acmefoods.example,vpn.acmefoods.example&key=$SHODAN_API_KEY" | jq .

# Reverse DNS: IP -> hostname
curl -s "https://api.shodan.io/dns/reverse?ips=192.0.2.10,198.51.100.10,203.0.113.10&key=$SHODAN_API_KEY" | jq .

# Domain info: subdomains, DNS records, historical data
curl -s "https://api.shodan.io/dns/domain/acmefoods.example?key=$SHODAN_API_KEY" > /tmp/shodan_domain.json
jq -r '"Subdomains: \(.subdomains | join(", "))"' /tmp/shodan_domain.json
jq -r '.data[] | select(.type == "A" or .type == "MX" or .type == "TXT" or .type == "NS") | "\(.subdomain).\(.domain) [\(.type)] -> \(.value)"' /tmp/shodan_domain.json
```

---

## Exploit Search

Search Shodan's exploit database (CVEs, Exploit-DB, Metasploit, PacketStorm).

```bash
search_shodan_exploits() {
    local r
    r=$(curl -s -G "https://exploits.shodan.io/api/search" --data-urlencode "query=$1" --data-urlencode "key=$SHODAN_API_KEY")
    echo "$r" | jq -r '"Total: \(.total)"'
    echo "$r" | jq -r '.matches[] | "[\(.source)] \(.id) - \(.description)" + (if .cve then " CVEs: " + (.cve | join(",")) else "" end)'
}

# Search for exploits affecting a specific CVE
search_shodan_exploits "CVE-2024-21413"

# Search by platform/type
search_shodan "type:remote platform:windows"
```

---

## Monitoring / Alerts (Lifetime perks)

Create persistent monitors that alert when new hosts appear in your defined network ranges.

```bash
# List existing monitors
curl -s "https://api.shodan.io/shodan/alert?key=$SHODAN_API_KEY" | jq -r '.[] | "\(.id) | \(.name) | \(.filters.ip | join(", "))"'

# Create a monitor for Acme public IP ranges
body='{"name":"Acme Foods Public IPs","filters":{"ip":["203.0.113.0/24","198.51.100.0/24","192.0.2.0/24"]}}'
new=$(curl -s -X POST "https://api.shodan.io/shodan/alert?key=$SHODAN_API_KEY" -H "Content-Type: application/json" -d "$body")
new_id=$(echo "$new" | jq -r '.id')
echo "Created monitor: $new_id"

# Get details of a specific monitor
curl -s "https://api.shodan.io/shodan/alert/$new_id/info?key=$SHODAN_API_KEY" | jq .

# Delete a monitor
curl -s -X DELETE "https://api.shodan.io/shodan/alert/$new_id?key=$SHODAN_API_KEY"
```

---

## Scan-on-Demand (Lifetime)

Trigger a fresh Shodan scan of specific IPs (consumes scan credits — lifetime accounts get recurring credits).
This queues a scan on Shodan's own infrastructure, not a scan launched from ARTEX — it still only touches hosts
within the engagement's authorized scope.

```bash
# Check available scan credits first
curl -s "https://api.shodan.io/account/profile?key=$SHODAN_API_KEY" | jq -r '"Scan credits: \(.scan_credits)"'

# Submit a scan
scan=$(curl -s -X POST "https://api.shodan.io/shodan/scan?key=$SHODAN_API_KEY" \
    -H "Content-Type: application/x-www-form-urlencoded" \
    --data-urlencode "ips=192.0.2.10,198.51.100.10,203.0.113.10")
scan_id=$(echo "$scan" | jq -r '.id')
echo "Scan ID: $scan_id"

# Check scan status
curl -s "https://api.shodan.io/shodan/scan/$scan_id?key=$SHODAN_API_KEY" | jq -r '"Status: \(.status)"'  # SUBMITTING, QUEUE, PROCESSING, DONE
```

---

## Acme Foods Attack Surface Queries

Useful saved searches for our environment — these three IPs are the confirmed external-facing assets named in this
repo's CLAUDE.md (SonicWall QFWMS, Azure Firewall Hub, Azure App Gateway); treat any Shodan hit outside that known
set as worth a closer look, not an assumed-intentional exposure.

```bash
# Full exposure snapshot across our known public IPs
for ip in 192.0.2.10 198.51.100.10 203.0.113.10; do
    r=$(curl -s "https://api.shodan.io/shodan/host/$ip?key=$SHODAN_API_KEY")
    ports=$(echo "$r" | jq -r '.ports | join(",")')
    cves=$(echo "$r" | jq -r '[.data[] | select(.vulns) | .vulns | keys[]] | unique | join(",")')
    echo "$ip | Ports: $ports | CVEs: $cves"
done

# Find anything on our SSL cert
curl -s -G "https://api.shodan.io/shodan/host/search" \
    --data-urlencode 'query=ssl.cert.subject.cn:"acmefoods.example"' --data-urlencode "key=$SHODAN_API_KEY" \
    | jq -r '.matches[] | "\(.ip_str):\(.port) | \(.org)"'

# Check for exposed admin panels
curl -s -G "https://api.shodan.io/shodan/host/search" \
    --data-urlencode 'query=org:"Acme Foods" http.title:"admin" OR http.title:"login" OR http.title:"dashboard"' \
    --data-urlencode "key=$SHODAN_API_KEY" \
    | jq -r '.matches[] | "\(.ip_str):\(.port) | \(.http.title // "")"'
```

---

## Common Shodan Search Filters

| Filter | Example | Purpose |
|--------|---------|---------|
| `org:` | `org:"Acme Foods"` | By organization name |
| `net:` | `net:203.0.113.0/24` | By CIDR range |
| `port:` | `port:3389` | By port number |
| `product:` | `product:"Apache httpd"` | By software product |
| `version:` | `version:"2.4.49"` | By software version |
| `ssl.cert.subject.cn:` | `ssl.cert.subject.cn:"acmefoods.example"` | By SSL cert CN |
| `ssl.cert.issuer.cn:` | `ssl.cert.issuer.cn:"Let's Encrypt"` | By cert issuer |
| `http.title:` | `http.title:"Sign In"` | By HTTP page title |
| `http.html:` | `http.html:"acmefoods"` | By page content |
| `country:` | `country:US` | By country code |
| `city:` | `city:"Medley"` | By city |
| `asn:` | `asn:AS14618` | By ASN |
| `hostname:` | `hostname:"acmefoods.example"` | By hostname |
| `vuln:` | `vuln:CVE-2021-44228` | Hosts vulnerable to CVE (banner-matched, not confirmed — verify) |
| `os:` | `os:"Windows Server 2019"` | By operating system |
| `before:/after:` | `before:01/01/2025` | By scan date |

---

## API Rate Limits and Credits

| Operation | Credit Cost |
|-----------|-------------|
| Host lookup `/shodan/host/{ip}` | 1 query credit |
| Search `/shodan/host/search` | 1 query credit per page |
| Count `/shodan/host/count` | Free (no credits) |
| DNS resolve/reverse | Free |
| On-demand scan | 1 scan credit per IP |
| Exploit search | Free |
| Monitor/alert management | Free |

Lifetime account credits refresh monthly. Check balance: `GET /account/profile` → `scan_credits` + `query_credits`.

---

## Integration with Recon

Pair with **external-recon**/**dns-recon** for full attack surface mapping: resolve subdomains discovered by
`subfinder`/`httpx` and check each resolved IP against Shodan in one pass.

```bash
while read -r sub; do
    ip=$(dig +short "$sub" | head -n1)
    [ -z "$ip" ] && continue
    r=$(curl -s "https://api.shodan.io/shodan/host/$ip?key=$SHODAN_API_KEY")
    ports=$(echo "$r" | jq -r '.ports | join(",")')
    org=$(echo "$r" | jq -r '.org // ""')
    cves=$(echo "$r" | jq -r '[.data[]? | select(.vulns) | .vulns | keys[]] | unique | join(",")')
    echo "$sub,$ip,$ports,$org,$cves"
done < /tmp/recon/subdomains.txt > /tmp/recon/shodan_results.csv
```
