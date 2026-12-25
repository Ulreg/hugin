---
name: youmaypasser-operations
description: Reference note on YouMayPasser — a public x64 proof-of-concept implementing the "Gargoyle" technique for evading EDR memory scanners, not a privilege-escalation or authentication-bypass tool.
trigger: youmaypasser, gargoyle technique, edr memory scan evasion
---

# YouMayPasser

## What YouMayPasser actually is

YouMayPasser is a published proof-of-concept implementing the Gargoyle technique (Forrest Orr, 2017) for
evading EDR/AV memory scanners: it keeps injected code's memory pages non-executable at rest and only
flips them executable for brief, scheduled execution windows, so a point-in-time memory scan is less
likely to observe executable attacker-controlled memory. This is a defense-evasion technique, not
privilege escalation or authentication bypass.

This file previously described a fabricated generic OAuth/OIDC-testing tool, inferred purely from the
name. That description was wrong and has been removed rather than expanded on.

## Safety & Authorization

Use requires written engagement authorization. This is EDR-evasion tradecraft with real detection and
incident-response implications for the target environment — confirm it is in scope and coordinated with
whoever owns detection response before use, per this repo's standing policy on purple-team-style exercises
(see `CLAUDE.md`'s Notification rule).
