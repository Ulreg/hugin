---
name: continue-extension
description: Not applicable inside ARTEX — documents a different Windows workstation's VSCode Continue-extension setup (local Ollama models, a separate Foundry deployment, .continue/ workspace config). ARTEX has no VSCode/GUI and no Continue install; its own browser automation is the baked-in playwright-cli, and its own LLM backend is the Foundry proxy documented in this repo's CLAUDE.md.
trigger: continue extension, continue.dev, vscode continue
---

# Continue Extension — Not Applicable to ARTEX

## Environment correction

This file was copied wholesale from a different Windows security workstation (the "Engineer"
workspace referenced in this repo's own `CLAUDE.md`) and documents configuring the **Continue**
VSCode extension as a red-team coding agent: local Ollama-served Qwen2.5-Coder models, a second
Azure AI Foundry deployment (`the operator-m7gmv9dj-eastus2` / `RedTeam`, Qwen3-32B CyberLLMInstruct),
workspace `.continue/rules/*.md` and `.continue/mcpServers/*.yaml` config files, and a Playwright
MCP server pointed at a Chrome instance launched with `--remote-debugging-port=9222`.

**None of this exists inside ARTEX's container.** ARTEX is a headless Debian Linux container
(`python:3.12-slim-bookworm`) with no GUI, no VSCode, no Windows, no Ollama, and no
`.continue/` workspace directory. There is no "switch to a different, more capable coding agent
for multi-file work" handoff inside ARTEX the way there is on that other workstation — the
planner/worker loop here *is* the agent, running directly on one of ARTEX's two Foundry-hosted
model profiles (Claude Sonnet 5.5 or Kimi-K3.1-Pro; see this repo's `CLAUDE.md` and the
[local-llm-routing](../local-llm-routing/SKILL.md) correction note for the real backend).

Browser automation **is** available inside ARTEX, just not through this route: Playwright is
baked into the image directly (CLI + MCP + Chromium) and driven via the `playwright-cli` command,
not through a Continue MCP server or an external Chrome debug-port connection — see
**[playwright-cli](../playwright-cli/SKILL.md)** for the real, working reference.

No part of the original file's substance (VSCode config.yaml schema, Ollama model roles, DPAPI
credential sharing between Claude Code and Continue) survives the environment-fit cut — all of it
is specific to that other workstation's setup. Kept only as a pointer in case a future session
needs to cross-reference that other workstation's configuration; do not follow any of its
PowerShell/Windows-path instructions from inside this container.

## Related Skills

- **[playwright-cli](../playwright-cli/SKILL.md)** — ARTEX's actual browser-automation surface
- **[local-llm-routing](../local-llm-routing/SKILL.md)** — ARTEX's actual LLM-backend reality
