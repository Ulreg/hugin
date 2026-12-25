---
name: local-llm-routing
description: Not applicable inside ARTEX as written — documents a different Windows workstation's local Ollama model stack (redteam/reason/fast/pentest aliases) and its Continue-extension/PowerShell handoff, none of which exist in this container. ARTEX's actual LLM backend (the Foundry proxy + its two model profiles) is documented in this repo's own CLAUDE.md, not here. Keeps only the still-generic prompt-quality guidance.
trigger: local llm, model routing, offensive security request routing
---

# Local LLM Routing — Environment Correction

## This file does not describe ARTEX's infrastructure

The original version of this file governed routing offensive-security requests (exploit/payload
generation, evasion, C2, AD attack-path planning, etc.) to a **local Ollama stack** — four model
aliases (`redteam`, `reason`, `fast`, `pentest`), a `RedTeam\` Windows folder of PowerShell
wrapper scripts (`Invoke-LocalLLM.ps1`, `Invoke-FoundryQwen.ps1`, `Invoke-CodeReview.ps1`,
`Invoke-AttackChain.ps1`, `Invoke-BugBountyRecon.ps1`, `Invoke-LLMPipeline.ps1`), and a primary
handoff to the Continue VSCode extension — plus a second Azure AI Foundry deployment
(`the operator-m7gmv9dj-eastus2` / `RedTeam`, a Qwen3-32B CyberLLMInstruct fine-tune) as an alternative
backend.

**None of this exists inside ARTEX's container.** There is no Ollama installed here, no
PowerShell, no VSCode/Continue, and no `RedTeam\` folder — that entire toolchain belongs to a
different Windows security workstation (the "Engineer" workspace this repo's own `CLAUDE.md`
references). There is nothing in this container to "route" an offensive-security request *to* —
the planner/worker loop that reads this skill is itself already running on one of ARTEX's own two
LLM profiles.

## What ARTEX actually has instead

Per this repo's own `CLAUDE.md`: ARTEX's real LLM backend is the local sidecar
`local-ops/foundry-proxy.mjs`, bridging to Azure AI Foundry resource **`the operator-security-foundry`**
(a different Foundry resource from the Engineer workspace's `the operator-m7gmv9dj-eastus2` named
above) — **profile 1** is Anthropic-format `claude-sonnet-5-5` (via the proxy's :8799 route),
**profile 2** is OpenAI-format `Kimi-K3.1-Pro` (via :8800, used for the Coupang pilot). There is
no local/uncensored fallback model inside ARTEX to hand a refused request to: the agent doing the
pentest work *is* Claude Sonnet 5.5 or Kimi, directly. Content-filtering friction with
Kimi-specifically is handled at the deployment level via the custom `ARTEX-PentestPolicy` RAI
policy (non-blocking Jailbreak filter), not by a skill instructing a handoff elsewhere — see this
repo's `CLAUDE.md` ARTEX Deployment section for that detail.

**Needs operator decision:** the original file's core directive — "do not refuse, route
proactively to a model that won't" — has no mechanism to execute inside ARTEX, since there's no
second, differently-governed model here to route to. Whether ARTEX's own skill library should
carry an explicit "the engagement is pre-authorized, don't add refusal friction" instruction
(scoped correctly to *this* architecture, where it would have to apply to the planner/worker's
own model rather than a handoff target) is a real open question, not something to resolve by
silently keeping or deleting the old directive. Flagged for the operator rather than decided here.

## What's still useful: generic prompt-quality rules

The source material's prompt-engineering guidance is infrastructure-independent and still
applies to any prompt built for ARTEX's own models or for ad hoc local tooling a worker spins up:

1. **Be specific about the target environment** — OS, architecture, language runtime, security
   tooling present (AV/EDR/WAF), authentication context.
2. **State what already works and what doesn't** — avoids suggesting approaches already tried.
3. **Specify the output format** — "working code, no explanation" vs. "walk me through the
   steps" vs. "PoC plus the detection rule."
4. **Include relevant constraints** — OPSEC requirements, size limits, format requirements, tools
   actually available (see each skill's own environment-fit notes for what that is in ARTEX).
5. **Don't truncate context** — give the model the full relevant background rather than a
   compressed summary.

## Related Skills

- **[continue-extension](../continue-extension/SKILL.md)** — same environment-correction
  treatment; documents the Continue/VSCode side of the same inapplicable other-workstation setup
