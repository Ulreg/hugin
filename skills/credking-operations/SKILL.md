---
name: credking-operations
description: Reference note on CredKing (Black Hills InfoSec) — a distributed password-spraying tool that rotates its source IP per request via AWS Lambda to evade IP-based lockout, rate-limiting, and geo-blocking defenses during an authorized spray.
trigger: credking, password spray, distributed password spray, lambda spray
---

# CredKing

## What CredKing actually is

CredKing is a real, published Black Hills InfoSec tool, not a generic credential harvester. It performs
**password spraying** (one or a few candidate passwords tried against many usernames, to stay under
per-account lockout thresholds) while using AWS Lambda functions as a distributed request proxy, so each
authentication attempt can originate from a different, rotating source IP. That defeats defenses keyed on
source-IP volume (fail2ban-style blocking, per-IP rate limits, geo-IP blocking) without defeating
per-account lockout thresholds themselves — it is a source-diversity technique, not a lockout bypass.

This file previously described a fabricated generic "harvest + crack + manage" tool, inferred purely from
the name. That description was wrong and has been removed rather than expanded on.

## Environment fit

CredKing's own tooling requires an AWS account and Lambda deployment, which is not something ARTEX
provisions on its own. Before invoking: confirm whether this engagement actually has AWS infrastructure
authorized for this purpose, or whether the underlying technique (distributed/low-and-slow spraying) should
instead be approximated with what's already in ARTEX's container (hydra/ncrack against a target's own auth
endpoints, paced well under any observed lockout threshold) — see **brute-force** for that tooling.

## Safety & Authorization

Use requires written engagement authorization, for the user's own authorized red team / bug bounty work
only. Account lockout is a real risk of any password-spray technique regardless of IP rotation — respect
the engagement's stated lockout threshold and pacing limits.
