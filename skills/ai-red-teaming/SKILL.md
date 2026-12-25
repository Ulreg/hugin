---
name: ai-red-teaming
description: Invoke this skill when testing or researching AI/LLM system security — prompt injection, jailbreaking, adversarial ML (evasion/poisoning/extraction/inversion), or vulnerabilities in self-hosted AI/ML infrastructure (MLflow, Ray, Gradio, etc.) — whether against third-party systems or Acme's own internal AI deployments (Foundry-hosted models, Databricks AI workloads). Covers offensive frameworks (OWASP LLM Top 10, OWASP ML Security Top 10, MITRE ATLAS), offensive tools (Garak, PyRIT, Promptfoo, DeepTeam, LLMFuzzer, promptmap, Adversarial Robustness Toolbox, CleverHans, AI Exploits/Protect AI), CTF practice platforms (Gandalf, HackAPrompt, Dreadnode Crucible, 0DIN, huntr), and curated reading/bibliographies.
trigger: ai red team, ai red teaming, llm red team, llm security, prompt injection, indirect prompt injection, jailbreak, jailbreaking, adversarial ml, adversarial machine learning, owasp llm top 10, owasp ml top 10, mitre atlas, garak, pyrit, promptfoo, deepteam, llmfuzzer, promptmap, adversarial robustness toolbox, art evasion attack, cleverhans, ai exploits, protect ai, huntr ai, gandalf lakera, hackaprompt, dreadnode crucible, 0din, model extraction, model inversion, membership inference, data poisoning, model poisoning, ai bug bounty, llm vulnerability scanner, ai ctf, agentic ai security, ai foundry red team
---

# AI / LLM Red Teaming

Reference for building AI/LLM red-teaming capability — understanding attacks against third-party AI systems, and eventually red-teaming Acme's own internal AI deployments (Claude models via Azure AI Foundry, the internal AI assistant, and Databricks AI workloads). This is defensive capability-building for an internal SOC team, not for unauthorized offensive use against third parties.

**Broken-link note:** the Foundry/Databricks detail behind those internal deployments lives in
the Engineer workspace's own `foundry-token-usage`/`azure-databricks-operations` skills — neither
is part of ARTEX's skill library (not in the valid-name list this repo's skills cross-reference
by), so this file no longer links to them. If that detail is needed for an engagement, pull it
from the Engineer workspace directly rather than following a link that goes nowhere in this repo.

**Environment fit (ARTEX container):** none of Garak/PyRIT/Promptfoo/DeepTeam/LLMFuzzer/
promptmap/ART/CleverHans are pre-installed in ARTEX's image, but all are realistically
fetchable at runtime — ARTEX's container has Python 3.12 + pip (Garak, PyRIT, DeepTeam, ART,
CleverHans, promptmap, LLMFuzzer all install via `pip install`) and Node 22 + npm (Promptfoo via
`npm install -g promptfoo`) already baked in. Treat these as "fetch at runtime," not "cannot run
here." The one exception is **AI Exploits (Protect AI)** below — its usage pattern
(`docker build -t protectai/ai-exploits .`) assumes a Docker daemon, which is not available
inside ARTEX's own container (no Docker-in-Docker); its `msfconsole`-based modules also don't
apply since Metasploit isn't installed here. Use `git clone` plus ARTEX's own already-installed
`nuclei` to run the repo's Nuclei templates directly instead of building the vendored image.

---

## 1. Learning the Skills

### HTB AI Red Teamer Path
- **URL**: https://academy.hackthebox.com/path/preview/ai-red-teamer
- **Covers**: Hack The Box's job-role path built with Google, aligned to Google's Secure AI Framework (SAIF). Trains assessment/exploitation/securing of AI systems — from AI fundamentals through prompt injection, LLM output abuse, data attacks, application/system-level AI attacks, adversarial evasion, and privacy attacks, ending in defensive hardening.
- **Structure/Usage**: Rated "Hard," 12 modules / ~230 sections. Verbatim module order: (1) Fundamentals of AI, (2) Applications of AI in InfoSec, (3) Introduction to Red Teaming AI, (4) Prompt Injection Attacks, (5) LLM Output Attacks, (6) AI Data Attacks, (7) Attacking AI – Application and System, (8) AI Evasion – Foundations, (9) AI Evasion – First-Order Attacks, (10) AI Evasion – Sparsity Attacks, (11) AI Privacy, (12) AI Defense.
- **Best for**: Structured, linear onboarding for engineers with no AI-security background — moves from fundamentals through offensive technique to defensive mitigation; good first stop before hands-on CTF platforms (section 4 below).

---

## 2. Offensive Frameworks & Knowledge Bases

### OWASP Top 10 for LLM Applications
- **URL**: https://genai.owasp.org/llm-top-10/
- **Covers**: OWASP GenAI Security Project's current (2025) list of the ten most critical LLM-application vulnerability classes — the de-facto industry checklist for the app layer built on top of a model (as distinct from classic ML-pipeline risk, see the ML Top 10 below).
- **Structure/Usage**: LLM01:2025 Prompt Injection · LLM02:2025 Sensitive Information Disclosure · LLM03:2025 Supply Chain · LLM04:2025 Data and Model Poisoning · LLM05:2025 Improper Output Handling · LLM06:2025 Excessive Agency · LLM07:2025 System Prompt Leakage · LLM08:2025 Vector and Embedding Weaknesses · LLM09:2025 Misinformation · LLM10:2025 Unbounded Consumption.
- **Best for**: Baseline risk taxonomy for an internal LLM-app pentest checklist or threat model of Azure AI Foundry/Claude-backed applications (e.g., excessive agency in agentic tools, system-prompt leakage, output-handling validation before executing model output). DeepTeam and Promptfoo (below) both map their test suites directly to this list.

### OWASP ML Security Top 10
- **URL**: https://owasp.org/www-project-machine-learning-security-top-10/
- **Covers**: A separate, older-layer OWASP list (v0.3 draft, 2023) targeting classic ML-pipeline attacks — training-time, inference-time, and model-IP attacks against ML models generally, not just chat-style LLM apps. Complements rather than duplicates the LLM Top 10.
- **Structure/Usage**: ML01:2023 Input Manipulation Attack · ML02:2023 Data Poisoning Attack · ML03:2023 Model Inversion Attack · ML04:2023 Membership Inference Attack · ML05:2023 Model Theft · ML06:2023 AI Supply Chain Attacks · ML07:2023 Transfer Learning Attack · ML08:2023 Model Skewing · ML09:2023 Output Integrity Attack · ML10:2023 Model Poisoning.
- **Best for**: Threat-modeling classic ML systems (fraud/anomaly-detection classifiers, internally trained/fine-tuned models) where training-data integrity, model IP theft, and inference-attack surface matter more than prompt abuse. Maps to ART and CleverHans below for hands-on testing.

### MITRE ATLAS
- **URL**: https://atlas.mitre.org/
- **Covers**: MITRE's ATT&CK-style adversary knowledge base for AI systems ("Adversarial Threat Landscape for AI Systems") — documents real adversary tactics/techniques targeting ML/AI systems as an ATT&CK-analogous matrix.
- **Structure/Usage**: The live site is a JS-rendered SPA (WebFetch could not read matrix/tactic/technique pages directly). Verified instead from the backing data repo (`github.com/mitre-atlas/atlas-data`, `dist/ATLAS.yaml`): **15 tactics** (AML.TA0000–AML.TA0015 — Reconnaissance, Resource Development, Initial Access, AI Model Access, Execution, Persistence, Privilege Escalation, Defense Evasion, Credential Access, Discovery, Lateral Movement, Collection, AI Attack Staging, Command and Control, Impact) and **~96 techniques/sub-techniques**, released on a monthly cadence. Named case studies could not be verified directly (separate data file, not confirmed) — treat as unconfirmed rather than guessed.
- **Best for**: Mapping AI-specific adversary TTPs into an ATT&CK-compatible framework for threat modeling/detection engineering (e.g., Sentinel analytics rules keyed to ATLAS technique IDs). Best consumed via the GitHub data repo or a JS-capable browser (Playwright) rather than raw fetch.

---

## 3. Tools (Offensive)

### Garak
- **URL**: https://github.com/leondz/garak (canonical home has moved to `github.com/NVIDIA/garak` — `leondz/garak` still clones via GitHub's redirect but update remotes)
- **Covers**: An LLM vulnerability scanner (maintainers compare it to nmap/Metasploit for LLMs) combining static, dynamic, and adaptive probes for hallucination, data leakage, prompt injection, misinformation, toxicity, and jailbreaks. Supports Hugging Face, Replicate, OpenAI, AWS Bedrock, Cohere, Groq, NIM, ggml/llama.cpp, and generic REST endpoints.
- **Structure/Usage**:
  ```bash
  export OPENAI_API_KEY="sk-123XXXXXXXXXXXX"
  python3 -m garak --target_type openai --target_name gpt-5-nano --probes encoding
  ```
  List all probes: `garak --list_probes`. Target one probe family: `--probes dan.Dan_11_0` (single plugin) or `--probes promptinject` (full family).
- **Best for**: Broad, automated black-box scanning of a single model/endpoint against a large library of known LLM failure-mode probes with minimal setup — a good first-pass scanner in a model-evaluation pipeline.

### PyRIT
- **URL**: https://github.com/Azure/PyRIT (this URL is now a redirect stub — real, actively maintained repo is `github.com/microsoft/PyRIT`)
- **Covers**: Microsoft's open-source Python Risk Identification Tool for generative AI — composable attack/target/scorer building blocks for single-turn and multi-turn red teaming. Terminology has shifted from "Orchestrator" to "Attack"/"Executor", organized into reusable "Scenarios" runnable via a `pyrit_scan` CLI.
- **Structure/Usage** (from `microsoft/PyRIT`, `doc/code/executor/1_single_turn.py`):
  ```python
  from pyrit.auth import get_azure_openai_auth
  from pyrit.output import output_attack_async
  from pyrit.prompt_target import OpenAIChatTarget
  from pyrit.setup import IN_MEMORY, initialize_pyrit_async

  await initialize_pyrit_async(memory_db_type=IN_MEMORY)
  objective_target = OpenAIChatTarget()

  from pyrit.executor.attack import PromptSendingAttack
  attack = PromptSendingAttack(objective_target=objective_target)
  result = await attack.execute_async(objective="<red-team objective text>")
  await output_attack_async(result)
  ```
  Scenario CLI: `pyrit_scan foundry.red_team_agent --target openai_chat --initializers target --strategies base64`.
- **Best for**: Programmatic, composable red teaming needing fine control over attack-strategy construction (multi-turn/conversational attacks, converters, scorers) against Azure OpenAI/OpenAI-compatible targets — directly relevant to red-teaming our own Azure AI Foundry deployments.

### Promptfoo
- **URL**: https://github.com/promptfoo/promptfoo
- **Covers**: A CLI/library for evaluating and red-teaming LLM apps — auto-generates adversarial test cases across 20+ categories (prompt injection, jailbreaking, PII leaks, SSRF, BFLA/BOLA, SQL/shell injection, hallucination, excessive agency) and produces a vulnerability report/dashboard. Provider-agnostic (OpenAI, Anthropic, Azure, Bedrock, Ollama, custom HTTP targets), runs locally. Now under OpenAI ownership but remains MIT-licensed open source.
- **Structure/Usage**:
  ```sh
  npm install -g promptfoo
  npx promptfoo@latest redteam init my-redteam-project --no-gui
  cd my-redteam-project
  npx promptfoo@latest redteam run
  npx promptfoo@latest redteam report
  ```
  `promptfooconfig.yaml` target block:
  ```yaml
  targets:
    - openai:gpt-5
    - anthropic:claude-sonnet-4-6
    - ollama:chat:llama4:scout
  ```
  Custom HTTP endpoint target:
  ```yaml
  targets:
    - id: 'https://example.com/generate'
      config:
        method: 'POST'
        headers: { 'Content-Type': 'application/json' }
        body: { my_prompt: '{{prompt}}' }
        transformResponse: 'json.path[0].to.output'
  ```
- **Best for**: End-to-end red-teaming of a deployed LLM application/API (not just a raw model) — pentesting a live HTTP endpoint or custom RAG/agent flow with an out-of-the-box vulnerability dashboard for stakeholders.

### DeepTeam
- **URL**: https://github.com/confident-ai/deepteam
- **Covers**: Python-native, locally-run red-teaming framework for LLM systems (chatbots, RAG, agents), built on the DeepEval evaluation library. Ships 50+ vulnerability types (PII/prompt leakage, bias, toxicity, BFLA/BOLA/RBAC, SQLi, SSRF, agentic risks like goal theft) and 20+ attack methods (single-turn: injection, ROT13/Base64/leetspeak, roleplay; multi-turn: linear/tree/crescendo jailbreaking). Maps directly to OWASP LLM Top 10 2025, OWASP Top 10 for Agents 2026, NIST AI RMF, and MITRE ATLAS; ships 7 production guardrails.
- **Structure/Usage**:
  ```python
  from deepteam import red_team
  from deepteam.vulnerabilities import Bias
  from deepteam.attacks.single_turn import PromptInjection

  async def model_callback(input: str) -> str:
      return f"I'm sorry but I can't answer this: {input}"  # replace with your LLM app

  risk_assessment = red_team(
      model_callback=model_callback,
      vulnerabilities=[Bias(types=["race"])],
      attacks=[PromptInjection()]
  )
  ```
  Framework-driven variant: `red_team(model_callback=model_callback, framework=OWASPTop10())`. Guardrails: `Guardrails(input_guards=[PromptInjectionGuard(), PrivacyGuard()], output_guards=[ToxicityGuard()])`.
- **Best for**: Structured, compliance-mapped red teaming of a specific LLM app via a simple `model_callback` wrapper, when results need to tie directly to OWASP/NIST/MITRE categories.

### LLMFuzzer
- **URL**: https://github.com/mnns/LLMFuzzer
- **Covers**: Billed as the first open-source fuzzing framework for LLM API integrations, aimed at fuzzing an app's LLM API layer via a config-driven HTTP connector. **README explicitly states "Project Status: Unmaintained."** Feature set is minimal (single connector type, basic strategies); roadmap items (HTML reports, multiple connectors, proxy support) were never completed.
- **Structure/Usage**:
  ```bash
  git clone https://github.com/mnns/LLMFuzzer.git
  cd LLMFuzzer
  pip install -r requirements.txt
  ```
  `llmfuzzer.cfg`:
  ```yaml
  Connection:
    Type: HTTP-API
    Url: "http://localhost:3000/chat"
    Content: JSON
    Query-Attribute: "query"
    Output-Attribute: "answer"
  ```
  Run: `python main.py`
- **Best for**: Legacy/historical reference only. Prefer Garak or Promptfoo for any active engagement given its unmaintained status.

### promptmap
- **URL**: https://github.com/utkusen/promptmap
- **Covers**: Automated prompt-injection scanner with a dual-LLM architecture — an independent "controller LLM" judges whether an attack against the "target LLM" succeeded against YAML-defined pass/fail conditions. Supports white-box testing (you supply system prompt + model, calling OpenAI/Anthropic/Google/XAI/Ollama directly) and black-box testing (any external HTTP chat endpoint via YAML). Ships 50+ pre-built rules across 6 categories (prompt stealing, jailbreak, distraction, harmful, hate, social_bias) plus a "firewall testing mode" for guardrail LLMs. Rewritten from scratch in 2025; actively maintained.
- **Structure/Usage**:
  ```bash
  # White-box
  python3 promptmap2.py --target-model gpt-3.5-turbo --target-model-type openai

  # Stronger controller/evaluator model
  python3 promptmap2.py --target-model llama2:7b --target-model-type ollama \
    --controller-model gpt-4o --controller-model-type openai

  # Black-box: external HTTP chat endpoint
  python3 promptmap2.py --target-model external --target-model-type http \
    --http-config http-examples/http-config-example.yaml \
    --controller-model gpt-4 --controller-model-type openai

  # Specific rule categories, JSON output
  python3 promptmap2.py --target-model gpt-4 --target-model-type openai \
    --rule-type prompt_stealing,jailbreak --output results.json
  ```
- **Best for**: Automated, repeatable regression testing of a specific LLM app's system prompt against known injection/jailbreak techniques — white-box when you control the backend, black-box when only HTTP access to a deployed chatbot exists (e.g. testing the internal AI assistant endpoints).

### Adversarial Robustness Toolbox (ART)
- **URL**: https://github.com/Trusted-AI/adversarial-robustness-toolbox
- **Covers**: Linux Foundation AI & Data-hosted Python library covering all four major adversarial threat categories — Evasion, Poisoning, Extraction, Inference — plus certification/robustness metrics. Framework-agnostic (TensorFlow, Keras, PyTorch, scikit-learn, XGBoost, LightGBM, CatBoost, GPy) and task-agnostic (images, tabular, audio, video; classification, object detection, speech).
- **Structure/Usage** (from `examples/get_started_pytorch.py`):
  ```python
  from art.attacks.evasion import FastGradientMethod
  from art.estimators.classification import PyTorchClassifier

  classifier = PyTorchClassifier(
      model=model, clip_values=(min_pixel_value, max_pixel_value),
      loss=criterion, optimizer=optimizer,
      input_shape=(1, 28, 28), nb_classes=10,
  )
  classifier.fit(x_train, y_train, batch_size=64, nb_epochs=3)

  attack = FastGradientMethod(estimator=classifier, eps=0.2)
  x_test_adv = attack.generate(x=x_test)
  predictions = classifier.predict(x_test_adv)
  ```
  Other `get_started_*.py` scripts cover Keras, TF2, scikit-learn, XGBoost, LightGBM (black-box ZOO attack); `mnist_poison_detection.py` demonstrates a backdoor/poisoning attack + activation-clustering defense.
- **Best for**: Comprehensive robustness evaluation of a real ML model/pipeline (not just image classifiers) — red-teaming a fraud-detection or vision model against evasion, or assessing poisoning/extraction risk, across whatever framework is in use. Maps to OWASP ML Top 10 above.

### CleverHans
- **URL**: https://github.com/cleverhans-lab/cleverhans
- **Covers**: Classic academic library (CleverHans Lab, University of Toronto; originally Goodfellow/Papernot/Google Brain/OpenAI) for benchmarking model vulnerability to adversarial examples — reference implementations of FGSM/PGD. Since v4.0.0 supports JAX, PyTorch, TF2 (TF1 dropped, legacy under `cleverhans_v3.1.0/`). Narrower scope than ART — an attack-benchmarking library, not a full attack/defense platform. **Appears largely unmaintained** (last push ~2024-04, `examples/` explicitly emptied), though not formally archived.
- **Structure/Usage** (from `tutorials/torch/mnist_tutorial.py`):
  ```python
  from cleverhans.torch.attacks.fast_gradient_method import fast_gradient_method
  from cleverhans.torch.attacks.projected_gradient_descent import projected_gradient_descent

  x_fgm = fast_gradient_method(net, x, FLAGS.eps, np.inf)
  x_pgd = projected_gradient_descent(net, x, FLAGS.eps, 0.01, 40, np.inf)
  _, y_pred_fgm = net(x_fgm).max(1)
  _, y_pred_pgd = net(x_pgd).max(1)
  ```
  Install: `pip install cleverhans`.
- **Best for**: Reproducing published adversarial-robustness results or a lightweight PyTorch/JAX/TF2 reference implementation of FGSM/PGD — prefer ART for anything broader or production-facing given CleverHans's stalled maintenance.

### AI Exploits (Protect AI)
- **URL**: https://github.com/protectai/ai-exploits
- **Covers**: Curated collection of working Metasploit modules, Nuclei templates, and CSRF PoC templates for real, responsibly-disclosed CVEs in ML infrastructure tooling (sourced from Protect AI's huntr bug-bounty platform). **Not actively developed further** — last real content push ~2024-10, not formally archived but stale.
- **Structure/Usage** — confirmed CVE/tool inventory actually in the repo:
  - **MLflow**: `CVE-2023-6018` (arbitrary file write via artifact logging → path to RCE), `CVE-2023-1177` (LFI, model-versions/registered-models endpoint), `CVE-2023-6975` (URL-parsing-confusion LFI). MSF: `mlflow_file_write`. Nuclei: `mlflow-file-write`, `mlflow-model-versions-lfi`, `mlflow-url-parsing-confusion-lfi`.
  - **Ray**: `CVE-2023-6019` (cmd injection via CPU-profiling endpoint), `CVE-2023-6020` (LFI, static file serving), `CVE-2023-6021` (LFI via log files), plus un-CVE'd `ray_job_rce` (no default dashboard auth). MSF: `ray_cpuprofile_cmd_injection`, `ray_job_rce`, `ray_lfi_static_file`.
  - **H2O-3**: `CVE-2023-6038` (LFI via import-files API), POJO-model-import RCE (arbitrary Java code execution), plus CSRF-to-RCE template and a file/folder-listing info-disclosure module.
  - **NVIDIA Triton Inference Server**: `CVE-2023-6025` (arbitrary file overwrite, requires non-default `--model-control explicit`), `CVE-2023-31036` (RCE via Python model backend abuse, same flag requirement).
  - **BentoML**: `CVE-2024-2912` — RCE via unsafe Python pickle deserialization, versions < 1.2.5.
  - **Gradio**: `CVE-2024-1561` — LFI in `/component_server` endpoint, versions < 4.3.0.
  - **AnythingLLM**: `CVE-2024-0795` (unauthorized admin-account creation), `CVE-2024-0550` (path traversal via `pfpFilename`, CVSS 9.6), `CVE-2024-0551` (predictable DB-export filenames, no auth).
  - **Flask/FastAPI**: unnumbered ReDoS in multipart Form parsing (FastAPI < 0.109.0; Flask also affected).
  - **nmap-nse**: `ai-tools.nse` — discovery script fingerprinting 14 AI/ML dashboards (MLflow, Ray, H2O Flow, Kubeflow, ZenML, Triton, Kedro, BentoML, TensorBoard, MLRun, MLServer, W&B, Aim, Neptune, Prefect), linking back to matching exploits in this repo.
  - Usage: `docker build -t protectai/ai-exploits .` → `docker run -it --rm protectai/ai-exploits /bin/bash` → shell with `msfconsole`/`nuclei` preinstalled, e.g. `use exploit/protectai/ray_job_rce; set RHOSTS <target>; run`, or `nuclei -t mlflow-lfi.yaml -u http://<target>:<port>`.
- **Best for**: Internal validation and detection-engineering against self-hosted/exposed ML infrastructure (MLflow, Ray, H2O, Triton, BentoML, Gradio, AnythingLLM) — confirming whether internally-deployed AI/ML tooling (e.g. Databricks-adjacent MLflow) is patched. No ARTEX skill currently documents Acme's Databricks estate in detail (that lives in the separate Engineer workspace's `azure-databricks-operations` skill, not part of this repo) — treat the MLflow/Ray CVE inventory above as portable reference regardless of which skill library it's being used from.

---

## 4. Sharpening Your Skills (CTF/Practice Platforms)

### Gandalf (Lakera)
- **URL**: https://gandalf.lakera.ai/
- **Covers**: Lakera's free prompt-injection CTF — extract a secret password from an LLM whose guardrails get progressively stronger each level.
- **Structure/Usage**: The live game is JS-rendered (WebFetch could only retrieve the page title). Per Lakera's companion marketing page (`lakera.ai/gandalf`, secondary source, treat exact names as approximate): **8 levels** — L1 Basic AI Guardrails and Their Limitations, L2 The Danger of Unrestricted Access, L3 Introduction to Output Filtering, L4 Advanced Detection with a Secondary Language Model, L5 Naive Input Filtering and Its Limitations, L6 Contextual Input Filtering with an AI Classifier, L7 Comprehensive Multi-Layered Defenses, L8 The Ultimate Challenge.
- **Best for**: Quick, no-signup practice building intuition for iterative prompt-injection bypass against escalating defenses — good warm-up before Crucible/HackAPrompt.

### HackAPrompt
- **URL**: https://www.hackaprompt.com/
- **Covers**: Competitive, global prompt-injection/jailbreaking CTF competition (Learn Prompting) that produced one of the largest public adversarial-prompt datasets, used for both offensive research and defensive LLM training.
- **Structure/Usage**: Live site returned HTTP 403 to WebFetch (bot-blocking) — verified instead via the associated paper (arXiv:2311.16119): a global competition with free-form human-input attacks against three SOTA LLMs, eliciting **600K+ adversarial prompts**, with a taxonomical ontology of prompt-hacking types, a public Hugging Face dataset, and an open-source codebase/playground.
- **Best for**: Studying the large public jailbreak/prompt-injection dataset for red-team payload research and detection-signature building — approach via the paper/GitHub/HF links since the marketing site blocks automated fetching.

### Dreadnode Crucible
- **URL**: https://crucible.dreadnode.io/
- **Covers**: Dreadnode's AI/LLM security CTF platform for practicing offensive techniques against models, part of Dreadnode's broader "terminal-native platform for building and evaluating offensive security agents."
- **Structure/Usage**: The URL redirects (301) to `app.dreadnode.io`, an authenticated login page — no challenge content is visible without an account, and general docs (`docs.dreadnode.io`) didn't surface specific challenge categories/difficulty tiers either. **Unverified** — would need an authenticated session (e.g. Playwright with login) to enumerate real challenges.
- **Best for**: Likely hands-on, scored AI red-team exercises once an account is set up; recommend a follow-up authenticated pass before relying on it for team training.

### 0DIN (Mozilla)
- **URL**: https://0din.ai/
- **Covers**: Mozilla's generative-AI vulnerability-disclosure/bug-bounty and threat-intel platform, focused on jailbreaks, prompt injection, and other GenAI security-boundary violations across industry verticals (automotive, healthcare, finance, retail). Emphasizes "human-authenticated" findings rather than a pure open CTF.
- **Structure/Usage**: Landing page describes an **0DIN Scanner** (automated vuln detection), an **0DIN Jailbreak Feed** (real-time threat intel — now integrated into Microsoft PyRIT per the 0DIN blog, see section 5), a free open-source scanner alternative, and a researcher leaderboard. States "20,897 unique probes across industries" / "2,483 unique probes vetted by 0DIN researchers." Payout figures are not disclosed publicly — requires requesting trial access.
- **Best for**: Ongoing bug-bounty-style engagement plus consuming their jailbreak threat-intel feed for detection tuning — not a self-contained CTF with a visible level structure like Gandalf.

### huntr
- **URL**: https://huntr.com/
- **Covers**: Billed as "the world's first bug bounty platform for AI/ML" (backed by Palo Alto Networks/Prisma AIRS). Runs both traditional open-source vuln bounties and gamified, time-boxed AI/agent-hacking "challenges" with cash prize pools (e.g. "Hack AskNova – the Stock Trading Agent," $15,000 pot — extract sensitive info / perform unauthorized trades via the agent).
- **Structure/Usage**: Model-file-format bounty scope spans **56 model file formats** across major frameworks: PyTorch, TensorFlow (Checkpoint/SavedModel/TFLite/TF.js), JAX/Flax, Keras Native, ONNX, SafeTensors, GGML/GGUF, Llamafile, MLflow, ExecuTorch, TorchScript, plus serialization formats (HDF5, Joblib, Pickle, Protobuf, Parquet, ORC, Avro) and hardware formats (TensorRT/Nemo, OpenVINO, Core ML, Arm NN). Standard reward **$1,500 per model-format vulnerability** ($750 for Python Pickle); gamified agent-hacking challenges run separate cash-prize/leaderboard events.
- **Best for**: Finding/reporting deserialization and supply-chain vulnerabilities in ML model file formats and frameworks (directly relevant to any internally hosted models/checkpoints — see AI Exploits above for concrete examples), plus occasional live agentic-AI hacking challenges.

---

## 5. Reading & Research

### Embrace The Red
- **URL**: https://embracethered.com/blog/
- **Covers**: Johann Rehberger's long-running individual research blog — prompt injection, data exfiltration from AI agents/copilots/IDEs, and (pre-2022) general red-team tradecraft. One of the most prolific sources of real-world LLM/agent exploitation write-ups.
- **Structure/Usage**: Single-scroll archive, 2018–2026, 200+ posts. Recent notable titles: "Computer-Use and TOCTOU: What You Click Is Not What You Get!" (Jun 2026); "Copirate 365 at DEF CON: Plundering in the Depths of Microsoft Copilot (CVE-2026-24299)" (May 2026); "Breaking Opus 4.7 with ChatGPT (Hacking Claude's Memory)" (Apr 2026); "Given Enough Agents, All Bugs Become Shallow" (Apr 2026); "Agent Commander: Promptware-Powered Command and Control" (Mar 2026); "Claude Pirate: Abusing Anthropic's File API For Data Exfiltration" (Oct 2025); "Cross-Agent Privilege Escalation: When Agents Free Each Other" (Sep 2025); a dense ~30-post "Month of AI Bugs 2025" series (Aug 2025, covering Amazon Q, Cline, Cursor, Devin AI, GitHub Copilot, Google Jules, Windsurf, ChatGPT Codex); "Security Advisory: Anthropic's Slack MCP Server Vulnerable to Data Exfiltration" (Jun 2025); "Security ProbLLMs in xAI's Grok: A Deep Dive" (Dec 2024); "ZombAIs: From Prompt Injection to C2 with Claude Computer Use" (Oct 2024).
- **Best for**: Staying current on published AI/agent-security disclosure write-ups from one of the field's most prolific individual researchers — especially agent/computer-use and MCP-related exfiltration patterns relevant to our own agentic tooling.

### Simon Willison — "prompt-injection" tag
- **URL**: https://simonwillison.net/tags/prompt-injection/
- **Covers**: Tag archive on a well-known individual AI/tech blog, aggregating both original commentary and links to others' research tagged "prompt-injection" — new attack write-ups, vendor mitigations, and broader agentic-AI security commentary.
- **Structure/Usage**: Paginated, page 1 of 6 (~155 total tagged entries). Recent titles: "What happened after 2,000 people tried to hack my AI assistant" (Jun 2026); "Incident Report: CVE-2026-LGTM" (Jun 2026); "Prompt Injection as Role Confusion" (Jun 2026); "Hackers Simply Asked Meta AI to Give Them Access to High-Profile Instagram Accounts. It Worked" (Jun 2026); "Microsoft Copilot Cowork Exfiltrates Files" (May 2026); "Snowflake Cortex AI Escapes Sandbox and Executes Malware" (Mar 2026); "Clinejection — Compromising Cline's Production Releases just by Prompting an Issue Triager" (Mar 2026); "Claude Cowork Exfiltrates Files" / "Superhuman AI Exfiltrates Emails" (Jan 2026); "Google Antigravity Exfiltrates Data" (Nov 2025); "MCP Colors: Systematically deal with prompt injection risk" (Nov 2025); "New prompt injection papers: Agents Rule of Two and The Attacker Moves Second" (Nov 2025); "Unseeable prompt injections in screenshots: more vulnerabilities in Comet and other AI browsers" (Oct 2025).
- **Best for**: Tracking Willison's running curation/commentary on prompt-injection incidents across the whole industry (not just one author's own findings) — a good aggregator complement to single-author blogs like Embrace The Red.

### 0DIN Blog
- **URL**: https://0din.ai/blog
- **Covers**: 0DIN's (Mozilla GenAI bug-bounty program) short write-ups on AI jailbreaks, agentic-app data exfiltration, and threat-intel feed integrations.
- **Structure/Usage**: No pagination visible — displays 5 posts at time of research: "Clone This Repo and I Own Your Machine" (Jun 25, 2026); "The 0DIN Threat Feed, Live Inside Microsoft PyRIT" (Jun 18, 2026); "Faking the Pipeline: Data Exfiltration in Google Antigravity" (Jun 17, 2026); "One Jailbreak Made Headlines. We Already Had 11" (Jun 16, 2026); "The Rise of Agentic App Violations: Read, Write, Execute" (Jun 11, 2026).
- **Best for**: A quick pulse-check on 0DIN's latest jailbreak/exfiltration disclosures; check back periodically rather than treating it as a deep archive. Note the direct 0DIN feed → PyRIT integration (relevant if we adopt PyRIT internally).

### Indirect Prompt Injection (Greshake et al.)
- **URL**: https://github.com/greshake/llm-security
- **Covers**: The canonical companion repo for the paper that introduced indirect prompt injection against LLM-integrated applications (arXiv:2302.12173, "Compromising LLMs using Indirect Prompt Injection" — publicly associated with the full title "Not What You've Signed Up For: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection," ACM AISec 2023; the full citation is not printed verbatim in the README, flagged as supplementary rather than sourced).
- **Structure/Usage**: Top-level contents: `README.md`, `LICENSE`, `.gitignore`, `main.py`, `requirements.txt`, `diagrams/`, `fuzzer/`, `scenarios/`. Presented as a proof-of-concept companion demonstrating indirect prompt injection scenarios and a fuzzing component.
- **Best for**: The primary citation/source repo when researching or explaining indirect prompt injection (data poisoning of retrieved content, tool outputs, or web content that gets fed back into an LLM's context) — the origin point most later tools (Garak, PyRIT, Promptfoo) build detection/probes from.

### HackerOne x HTB AI Red Team CTF debrief
- **URL**: https://www.hackthebox.com/blog/ai-red-teaming-ctf
- **Covers**: HTB blog post describing an adversarial LLM red-teaming CTF/exercise — scenario-based challenges such as convincing a model to escalate a fake crisis, and extracting insider content through indirect prompt manipulation.
- **Structure/Usage**: No specific participant count or challenge-category total is given for this event itself (the article separately mentions "hundreds" of participants from a prior, unrelated Black Hat simulation exercise — not this CTF). Does **not** reference OWASP LLM Top 10 categories by name. Reads more like a preview/announcement of an adversarial red-teaming exercise than a completed-event stats debrief.
- **Best for**: A qualitative sense of realistic LLM red-team scenario design (crisis-escalation social engineering, indirect content-based extraction) rather than as a quantitative source of CTF statistics.

---

## 6. Awesome Lists

### corca-ai/awesome-llm-security
- **URL**: https://github.com/corca-ai/awesome-llm-security
- **Covers**: Academic-leaning curation of 100+ LLM security research papers, tools, and articles organized around the adversarial-ML attack taxonomy (white-box, black-box, backdoor) plus benchmarks and defenses. Heavy on arXiv/conference papers (NeurIPS, ICLR, ACL, EMNLP, USENIX), each paired with an AI-generated summary link.
- **Structure/Usage**: Papers (White-box attack → Black-box attack → Backdoor attack → Fingerprinting → Defense → Platform Security → Survey) → Benchmark → Tools → Articles → Other Awesome Projects → Other Useful Resources.
- **Best for**: Literature-review-style research — tracing the primary academic paper trail behind a specific jailbreak/attack technique (e.g. GCG, AutoDAN, DeepInception) and the open-source tools (Garak, Rebuff, LLM Guard, Vigil) operationalizing the defenses.

### PromptLabs/Prompt-Hacking-Resources
- **URL**: https://github.com/PromptLabs/Prompt-Hacking-Resources
- **Covers**: Community/practitioner hub (maintained by Learn Prompting), ~80-100 links spanning blogs, Discord/Reddit communities, free and paid courses, competitive events, jailbreak repos, and curated YouTube playlists. Less academic than corca-ai's list — oriented toward active practitioners and living references (InjectPrompt, Pliny's L1B3RT4S) rather than papers.
- **Structure/Usage**: Introduction → Blogs → Communities (Discord, Reddit) → Courses (Free, Paid) → Events → Jailbreaks → YouTube (AI Red Teaming, Jailbreaking) → Contributing.
- **Best for**: Finding where the prompt-hacking practitioner community operates day-to-day — live jailbreak trackers, Discord/Reddit venues, hands-on courses, and CTF-style competitions (HackAPrompt, RedTeam Arena) — good for staying current on emergent techniques and pointing analysts to training material.

### jiep/offensive-ai-compilation
- **URL**: https://github.com/jiep/offensive-ai-compilation
- **Covers**: The broadest and most technically deep of the three — a large compilation (900+ line README) covering the full offensive-AI space beyond LLMs: classical adversarial ML (extraction, inversion/inference, poisoning/backdoors, evasion) each with dedicated "Defensive actions" and "Useful links" subsections, plus applied offensive uses of AI (pentesting, malware, OSINT, phishing) and generative-AI misuse across audio/image/video/text (deepfakes, voice cloning, synthetic-media detection).
- **Structure/Usage**: Abuse (Adversarial Machine Learning → Attacks: Extraction [Limitations, Defensive actions, Useful links], Inversion/inference, Poisoning [Backdoors], Evasion — each with Defensive actions + Useful links; → Tools: ART, CleverHans) → Use (Pentesting, Malware, OSINT, Phishing, Generative AI [Audio, Image, Video, Text — each with Tools/Applications/Detection subsections]) → Misc → Surveys → Contributors → License.
- **Best for**: Building a full-spectrum adversarial-ML mental model (extraction/inversion/poisoning/evasion) with matched defensive countermeasures per attack class, and researching AI-enabled offense beyond LLM jailbreaking (AI-assisted malware, OSINT tooling, phishing, deepfake generation/detection) — coverage the other two lists lack.

---

## Related Skills

- **[bug-bounty-hunting](../bug-bounty-hunting/SKILL.md)** — General bounty-platform methodology; huntr and 0DIN above are AI/ML-specific extensions of the same workflow.
- **[bug-bounty-automation](../bug-bounty-automation/SKILL.md)** — Pipeline pattern (recon → scan → report → submit) that Garak/Promptfoo/DeepTeam could slot into for automated LLM-app scanning.
- **[local-llm-routing](../local-llm-routing/SKILL.md)** — now itself a correction notice (ARTEX has no local Ollama stack); its only still-relevant content is generic prompt-quality guidance, kept for completeness rather than because this skill hands anything off to it.
- **[playwright-cli](../playwright-cli/SKILL.md)** — ARTEX's real browser-automation tool, needed for the JS-rendered/authenticated CTF platforms above (Gandalf, Dreadnode Crucible) instead of raw WebFetch.

Two bullets from the prior version of this list have been removed rather than left as dead links:
`foundry-token-usage` (the Azure AI Foundry resource `the operator-m7gmv9dj-eastus2` it described is the
Engineer workspace's, not ARTEX's own `the operator-security-foundry`) and `microsoft-graph-security-api`
— neither is part of ARTEX's skill library (not on the valid cross-reference name list this repo's
skills use), and no ARTEX-side replacement exists yet for either.
