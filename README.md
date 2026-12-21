# jarvis-graphify

[![CI](https://github.com/drona-jarvis-org/jarvis_graphify/actions/workflows/ci.yml/badge.svg)](https://github.com/drona-jarvis-org/jarvis_graphify/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/downloads/)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

> **Enriched code knowledge graph** — point it at any codebase and get an interactive graph where every node has a working summary, every library has a threat profile, and every sensitive file is flagged.
> AI coding tools (Cursor, Claude Code, Codex) are wired in automatically — they read the graph first, cutting token usage by **10–50×** on every project query.

<p align="center">
  <img src="docs/assets/graph-ui.png" width="100%"
       alt="The jarvis-graphify viewer showing a scan of its own codebase: an interactive graph of files, folders and libraries on the left, with entry points starred and a file flagged for sensitive content; on the right, the detail panel for scanner.py listing what contains it and every library and symbol it uses.">
</p>
<p align="center">
  <sub><i>jarvis-graphify scanning its own source. Entry points are starred, files with
  sensitive content are red, and every node opens to show what calls it and what it
  calls. Shown here from a structural scan (<code>--no-enrich</code>) — configure an
  LLM backend and each node also carries a working summary.</i></sub>
</p>

---

## Why jarvis-graphify?

Without the graph, an AI tool answers "which files handle anonymisation?" by opening dozens of source files, searching directories, and burning 20 000–100 000 tokens per question.

With the graph, it reads one pre-computed file (`graph_understanding.md`) and goes straight to the exact files and line numbers — **~2 000 tokens, same answer, better reasoning**.

### Token cost comparison (real project, 142-node codebase)

| Approach | Files explored | Token cost |
|----------|---------------|-----------|
| **With jarvis-graphify graph** | graph_understanding.md + 2 targeted files | ~$0.37 for 1M tokens |
| Without graph (raw source exploration) | 25+ files browsed | ~$0.58 for 1.7M tokens |

---

## Business use cases

| Use case | How jarvis-graphify helps |
|----------|---------------------------|
| **Onboarding new engineers** | `graph_understanding.md` + the interactive graph replace weeks of "read the code, ask around" with a self-serve map of every entity, its purpose, and its blast radius |
| **AI coding tool cost control** | Cuts AI assistant token spend 10–50× per query by letting Cursor/Claude/Codex read one pre-computed graph instead of grepping source repeatedly — directly reduces API/subscription cost at scale |
| **Security & dependency audits** | Every library node carries live OSV.dev vulnerabilities with the exact fixed-in version, plus a maintenance-risk (DECAY) rating — an instant, always-current audit trail without a separate SCA tool |
| **Secrets / PII exposure review** | Sensitive-data detection flags hardcoded credentials, tokens, and PII across code AND config files (`.env`, `.yaml`, `.json`, certs) before they reach a security review or a customer audit |
| **Legacy / unfamiliar codebase triage** | Entry-point detection + call-graph traversal show where execution actually starts and how it flows, without reverse-engineering the architecture by hand |
| **Change-impact assessment** | Measured blast-radius % on every node answers "what breaks if I touch this?" before a refactor or a risky merge, not after |
| **Safer AI-generated code (brain/hands gateway)** | `assess_plan` catches a plan that's drifted from the actual request before any code is generated; `draft_code` grounds generation in real signatures and rejects hallucinated symbols — cuts AI-introduced bugs in generated PRs |
| **M&A / due-diligence codebase reviews** | A structured, versioned snapshot of an entire codebase's architecture, dependencies, and risk posture — generated in minutes, no source access required beyond the scan itself |
| **Compliance & audit trails** | Versioned scans (`<project>_vN`), scan metadata (who/when/where), and feedback logs give a defensible history of what the codebase looked like at any point in time |

## Benefits

- **10–50× lower AI token cost** on every codebase question, once integrated with Cursor/Claude Code/Codex
- **Minutes, not weeks**, to produce a navigable map of an unfamiliar codebase
- **Always-current vulnerability intel** — no separate SCA subscription, no stale CVE database
- **Works with any LLM** — your own self-hosted model, a corporate gateway, or a cloud provider; nothing proprietary required
- **Fully offline option** — local Ollama backend + bundled offline graph.html, zero code leaves your machine
- **Scales to your infrastructure** — configurable concurrency turns scan time from "make coffee" into "wait a few seconds" without touching a line of code
- **Plugs into what you already use** — MCP tools for Cursor/Claude Code/Codex, or the plain CLI/JSON output for anything else

---

## Install — one command

**macOS / Linux:**
```bash
curl -fsSL https://raw.githubusercontent.com/drona-jarvis-org/jarvis_graphify/main/install.sh | bash
```

**Windows (PowerShell):**
```powershell
Invoke-WebRequest -Uri "https://raw.githubusercontent.com/drona-jarvis-org/jarvis_graphify/main/install.ps1" -OutFile install.ps1; .\install.ps1
```

After install, restart your terminal then verify:
```bash
jarvis-graphify --version
```

<details>
<summary><b>Other ways to install</b></summary>

```bash
# Homebrew (macOS)
brew install --formula ./homebrew_jarvis_graphify/Formula/jarvis_graphify.rb

# pip — from a release wheel (works anywhere Python 3.9+ runs)
pip install https://github.com/drona-jarvis-org/jarvis_graphify/releases/download/v1.4.0/jarvis_graphify-1.4.0-py3-none-any.whl

# from source, editable
git clone https://github.com/drona-jarvis-org/jarvis_graphify.git
cd jarvis_graphify/jarvis_graphify && pip install -e .

# standalone binary, no Python needed — pick your platform from
# https://github.com/drona-jarvis-org/jarvis_graphify/releases/latest
```

Every release ships a wheel plus prebuilt binaries for macOS arm64, Linux
x86_64, Linux arm64 and Windows x86_64.
[docs/DISTRIBUTION.md](docs/DISTRIBUTION.md) explains what each artifact is,
how to build them yourself, and how to install on an air-gapped machine.

</details>

---

## What it does

```
Your codebase
     │
     ▼
jarvis-graphify .
     │
     ├── graph.html                    ← interactive graph (open in any browser)
     ├── graph.json                    ← full graph data with summaries + scan_meta
     ├── graph_understanding.md        ← text report of every entity
     ├── feedback.md                   ← per-scan feedback template
     ├── project_meta.json             ← project uuid + versioned scan history
     ├── history/<project>_v<N>/       ← snapshot of every scan version
     ├── .cursor/rules/jarvis-graphify.mdc  ← Cursor always-apply rule  ← auto-injected
     ├── CLAUDE.md                          ← Claude Code rule           ← auto-injected
     └── AGENTS.md                          ← Codex / OpenAI rule        ← auto-injected
```

Every node in the graph — **folders included** — gets the same structured sections,
stored per node in `graph.json` (`sections`) and rendered separately in the UI:

| Node type | Sections |
|-----------|----------|
| Project / Folder (package) | WHAT · WHY · IMPACT (·%) · VULNERABILITIES |
| File | WHAT · WHY · IMPACT (·%) · VULNERABILITIES · EXTEND |
| Class / Function / Method | WHAT · WHY · IMPACT (·%) · VULNERABILITIES · EXTEND |
| Library / Import | WHAT · WHY · IMPACT · DECAY · VULNERABILITIES + 📡 live intel |

IMPACT always carries the measured blast radius (~% of code that depends on the node);
VULNERABILITIES covers the node's own weaknesses and is never left blank.

Plus:
- **⭐ Entry point detection** — `main()`, HTTP routes, CLI commands, `__main__` blocks
- **🔴 Sensitive file detection** — `.env`, `.yaml`, `.json`, certs, code files all scanned for secrets
- **🤖 Auto-inject AI rules** — Cursor, Claude Code and Codex get `alwaysApply: true` rules wired in after every scan, so AI tools read the graph before touching source
- **⚡ Incremental update** — `jarvis-graphify update` re-enriches only changed files; unchanged summaries are reused
- **Traversal paths** — click any entry point and walk the graph node-by-node with breadcrumb trail
- **Zero cloud dependency option** — works fully offline with a local Ollama model

---

## Quick start

### 1 · Install

```bash
curl -fsSL https://raw.githubusercontent.com/drona-jarvis-org/jarvis_graphify/main/install.sh | bash
source ~/.zshrc
```

### 2 · Choose a mode

The installer offers to run this right after installing the binary. You can rerun it
any time:

```bash
cd /path/to/your-project
jarvis-graphify configure        # (setup is an alias of the same flow)
```

You'll be asked to pick one of four modes:

| # | Mode | Who does the enrichment | Data privacy |
|---|------|------------------------|--------------|
| 1 | `custom_intelligence` | Your own model — you're then asked which backend: `jarvis_server` (url + key), `litellm` for any OpenAI-style hosted model (url + key + model), or `ollama` (url + key + model) | Code goes only to the endpoint **you** control |
| 2 | `claude` | Claude Code — installs the `/jarvis-graphify-scan` skill into `.claude/skills/` (auto-detects: full scan first time, incremental after — only files modified since the last scan) | ⚠ **sensitive data in the project goes to Anthropic** |
| 3 | `cursor` | Cursor's AI — installs scan + update rules into `.cursor/rules/` | ⚠ **sensitive data in the project goes to Cursor** |
| 4 | `codex` | Codex / OpenAI Agents — scan + update workflow injected into `AGENTS.md` | ⚠ **sensitive data in the project goes to OpenAI** |

Modes 2–4 show an explicit caution and require confirmation (`--yes` in scripts):
the AI assistant reads your source files, so project code — including any secrets
accidentally present — leaves your machine. If the project must stay private, use
`custom_intelligence`.

Non-interactive examples:

```bash
jarvis-graphify configure --mode claude --yes
jarvis-graphify configure --mode jarvis_server --url https://jarvis.example.com --key JRV-KEY-123
jarvis-graphify configure --mode litellm --url http://127.0.0.1:8000/v1 --key sk-local --model_name llama-3.1-8b
jarvis-graphify configure --mode ollama --url http://127.0.0.1:11434 --key '' --model_name qwen3:4b
```

For `custom_intelligence`, the answers are written to `jarvis-graphify-in/settings.json`
(you can still edit it by hand — see below).

### 3 · Run

```bash
jarvis-graphify .
open jarvis-graphify-out/graph.html     # macOS
xdg-open jarvis-graphify-out/graph.html # Linux
```

---

## Configuration

Three ways to configure anything, highest priority first:

```
1. JARVIS_GRAPHIFY_* environment variable
2. <project>/jarvis-graphify-in/settings.json     ← jarvis-graphify configure
3. ~/.jarvis-graphify/settings.json               ← jarvis-graphify configure --global
4. built-in default
```

Nothing is hardcoded above that chain. To see the whole surface, including
which variables are live in your shell:

```bash
jarvis-graphify env
```

**Run with no config file at all** — the CI and container case, where you do
not want a key written to disk:

```bash
export JARVIS_GRAPHIFY_BACKEND=litellm
export JARVIS_GRAPHIFY_URL=https://api.openai.com/v1
export JARVIS_GRAPHIFY_API_KEY="$OPENAI_API_KEY"
export JARVIS_GRAPHIFY_MODEL=gpt-4o-mini
jarvis-graphify .
```

**Override one value for a single run**, leaving your config untouched:

```bash
JARVIS_GRAPHIFY_CONCURRENCY=2 jarvis-graphify .     # ease off a rate-limited endpoint
```

**Air-gapped or offline** — no LLM, no registry calls, no outbound traffic:

```bash
JARVIS_GRAPHIFY_OFFLINE=true jarvis-graphify . --no-enrich --no-embedding
```

**Behind a corporate proxy** with an internal mirror:

```bash
export JARVIS_GRAPHIFY_PYPI_URL=https://nexus.corp.internal/repository/pypi
export JARVIS_GRAPHIFY_SSL_VERIFY=false
```

Full table of every variable, the `settings.json` schema and the exclusion
rules: **[docs/CONFIGURATION.md](docs/CONFIGURATION.md)**.

---

## LLM backends

Set `"backend"` in `jarvis-graphify-in/settings.json` to one of:
`jarvis_server` · `ollama` · `litellm` · `bedrock` — or just run `jarvis-graphify configure`
and answer the questions.

---

### Option 0 — Jarvis server (url + key)

Your Jarvis server hosts the model (OpenAI-compatible endpoint at
`<url>/api/v1/llm/chat/completions`) — no model name needed, the server decides.
The same url + key are automatically saved as the **push target**, so scan results
upload to the same server.

```bash
jarvis-graphify configure --mode jarvis_server --url https://jarvis.example.com --key JRV-KEY-123
```

```json
{
  "llm": {
    "backend": "jarvis_server",
    "jarvis_server": {
      "url": "https://jarvis.example.com",
      "api_key": "JRV-KEY-123",
      "model": "",
      "ssl_verify": true
    }
  }
}
```

---

### Option A — Ollama (local, no API key, fully offline)

Ollama runs models locally on your machine. Supports **any model available via Ollama** —
qwen3, llama3, mistral, phi3, gemma2, deepseek, and more.

```bash
# Install Ollama (macOS)
brew install ollama

# Pull a model and start the server
ollama pull qwen3:4b
ollama serve
```

```json
{
  "llm": {
    "backend": "ollama",
    "ollama": {
      "base_url": "http://127.0.0.1:11434",
      "model": "qwen3:4b"
    }
  }
}
```

> List available models: `ollama list`  
> Hosted Ollama server with TLS? Add `"ssl_verify": false` for self-signed certs.

---

### Option B — LiteLLM / OpenAI-compatible APIs

Works with **any endpoint that speaks OpenAI's `/chat/completions` format**:

| Platform | Notes |
|----------|-------|
| **LiteLLM proxy** | Self-hosted unified gateway to 100+ providers |
| **vLLM** | Self-hosted high-throughput inference server |
| **TensorRT-LLM** | NVIDIA GPU-optimised inference |
| **Custom Python** | Any FastAPI/Flask server with OpenAI-style API |
| **OpenRouter** | `https://openrouter.ai/api/v1` — 100+ models, one key |
| **Azure OpenAI** | Your Azure deployment endpoint |
| **Groq, Together AI, Anyscale** | Drop in their base_url + api_key |

```json
{
  "llm": {
    "backend": "litellm",
    "litellm": {
      "base_url": "https://your-litellm-server.example.com",
      "model": "gpt-4o",
      "api_key": "sk-YOUR-KEY-HERE",
      "ssl_verify": false
    }
  }
}
```

**Or read the key from an environment variable** (keeps secrets out of the file):
```json
{
  "llm": {
    "backend": "litellm",
    "litellm": {
      "base_url": "https://openrouter.ai/api/v1",
      "model": "anthropic/claude-3-haiku",
      "api_key_env": "OPENROUTER_API_KEY"
    }
  }
}
```
```bash
export OPENROUTER_API_KEY="sk-or-..."
```

> `"ssl_verify": false` — use for corporate/self-signed certificates.

---

### Option C — AWS Bedrock

Access Claude, Llama, Mistral, Titan and other foundation models via **AWS managed infrastructure**.
No model hosting needed — pay per token.

**Available models (examples):**

| Model | model_id |
|-------|---------|
| Claude 3.5 Haiku | `anthropic.claude-3-5-haiku-20241022-v1:0` |
| Claude 3.5 Sonnet | `anthropic.claude-3-5-sonnet-20241022-v2:0` |
| Llama 3.3 70B | `meta.llama3-3-70b-instruct-v1:0` |
| Mistral Large | `mistral.mistral-large-2402-v1:0` |
| Amazon Titan Premier | `amazon.titan-text-premier-v1:0` |

```json
{
  "llm": {
    "backend": "bedrock",
    "bedrock": {
      "region": "us-east-1",
      "model_id": "anthropic.claude-3-5-haiku-20241022-v1:0",
      "aws_access_key_id": "AKIAIOSFODNN7EXAMPLE",
      "aws_secret_access_key": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
    }
  }
}
```

**Or use environment variables (recommended — no keys in files):**
```bash
export AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE
export AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY
export AWS_DEFAULT_REGION=us-east-1
```
```json
{
  "llm": {
    "backend": "bedrock",
    "bedrock": {
      "region": "us-east-1",
      "model_id": "anthropic.claude-3-5-haiku-20241022-v1:0"
    }
  }
}
```

**Credential resolution order:**
1. Explicit keys in `settings.json`
2. `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` / `AWS_SESSION_TOKEN` env vars
3. `~/.aws/credentials` profile (`aws configure`)
4. IAM role attached to EC2 / ECS / Lambda (no config needed)

**Install boto3** (required for Bedrock, not bundled):
```bash
pip install boto3
# or inside the jarvis-graphify venv:
~/.jarvis-graphify/venv/bin/pip install boto3
```

> Enable the model in your AWS account first:  
> AWS Console → Bedrock → Model access → Request access

---

## All commands

**Complete list (v1.2.0):**

| Command | What it does |
|---------|-------------|
| `jarvis-graphify configure` (alias `setup`) | pick mode + backend + url/key/model; `--global`, `--embedding-model`, `--concurrency` |
| `jarvis-graphify .` | full scan + enrich (default). Flags: `--no-enrich --offline --no-integrate --no-embedding -v --out` |
| `jarvis-graphify update .` | incremental — only changed files |
| `jarvis-graphify render .` | finalise AI-filled graph.json → version, metadata, push |
| `jarvis-graphify serve-mcp .` | MCP server (10 tools) for Claude Code / Cursor / Codex |
| `jarvis-graphify ask "…"` | answer a question from the graph, no source reading |
| `jarvis-graphify find "…"` | semantic/keyword symbol search (JSON) |
| `jarvis-graphify assess "…" --steps a,b` | drift check before coding (graph + LLM) |
| `jarvis-graphify draft "…" --targets X` | grounded, verified code generation via your custom model |
| `jarvis-graphify embed .` | build semantic vectors from existing graph.json (parallel, `--concurrency` at a time) |
| `jarvis-graphify render-html .` | rebuild only graph.html (offline, no LLM) |
| `jarvis-graphify server-config …` | set Jarvis push target (`--show` / `--clear`) |
| `jarvis-graphify integrate` | (re)write Cursor/Claude/Codex rules + MCP registration |

Every command, every flag, with examples.

### `jarvis-graphify configure` — guided config (also runs at install time)

Same flow the installer runs: pick a **mode**, and for `custom_intelligence` pick a
**backend** and enter its connection details. `setup` is an alias of the same flow.

```bash
jarvis-graphify configure                # fully interactive (mode → backend → url/key/model)
jarvis-graphify --configure              # flag form — identical

# custom_intelligence backends, non-interactive:
jarvis-graphify configure --mode jarvis_server --url https://jarvis.example.com --key JRV-KEY-123
                                         # Jarvis server hosts the model (url + key);
                                         # also becomes the push target for scan results
jarvis-graphify configure --mode litellm --url http://127.0.0.1:8000/v1 --key sk-local --model_name llama-3.1-8b
                                         # any model hosted OpenAI-style, local or remote
                                         # (vLLM, LM Studio, LiteLLM proxy, OpenRouter, Azure…)
jarvis-graphify configure --mode ollama --url http://127.0.0.1:11434 --key '' --model_name qwen3:4b
                                         # local Ollama (key optional)

# AI-assisted modes (the assistant performs the scan — caution shown + confirmation):
jarvis-graphify configure --mode claude --yes   # Claude Code skills → .claude/skills/
jarvis-graphify configure --mode cursor --yes   # Cursor rules      → .cursor/rules/
jarvis-graphify configure --mode codex  --yes   # Codex workflow    → AGENTS.md

jarvis-graphify configure --force        # overwrite an existing settings.json

jarvis-graphify configure --concurrency 20              # scan faster: 20 nodes/libraries in parallel
jarvis-graphify configure --concurrency 20 --global     # same, machine-wide (every project)
```

| Flag | Meaning |
|------|---------|
| `--mode` | `custom_intelligence` \| `claude` \| `cursor` \| `codex` — or a backend name (`jarvis_server` / `litellm` / `ollama`) as shorthand for custom |
| `--backend` | backend for custom mode (alternative to the `--mode` shorthand) |
| `--url` | backend / Jarvis server URL |
| `--key` (alias `--api-key`) | API key — pass `''` for none (e.g. local Ollama) |
| `--model_name` (alias `--model`) | model name — required for `litellm` / `ollama`, optional for `jarvis_server` |
| `--yes` | accept the sensitive-data caution for AI modes (non-interactive) |
| `--force` | overwrite existing config |
| `--concurrency N` | nodes/libraries/embeddings enriched in parallel per batch (default: **10**) — see [Scan performance](#scan-performance-concurrency--timeouts) below |
| `--embedding-model [name]` | enable semantic search — set + download an embedding model (default: `nomic-embed-text` via local Ollama) |

### `jarvis-graphify setup` — same flow as `configure`

```bash
jarvis-graphify setup                    # interactive mode picker + backend questions
jarvis-graphify setup --mode claude --yes
jarvis-graphify setup --force
```

### `jarvis-graphify [scan]` — full scan (default command)

```bash
jarvis-graphify .                        # full scan — current directory
jarvis-graphify /path/to/project         # scan any directory
jarvis-graphify scan .                   # explicit subcommand form
jarvis-graphify . --no-enrich            # structure + secrets only, no LLM calls
                                         # (AI modes use this as step 1 — no version assigned)
jarvis-graphify . --no-integrate         # don't refresh existing AI-tool rules
                                         # (missing rules are ALWAYS created after a scan)
jarvis-graphify . --out /tmp/my-graph    # custom output directory
jarvis-graphify . -v                     # verbose — show each node as enriched
jarvis-graphify . --no-embedding         # skip building semantic-search embeddings this run
```

Each enriched scan: bumps the version (`<project>_vN`), writes `graph.json` /
`graph.html` / `graph_understanding.md` / `feedback.md`, appends scan metadata
(uuid, datetime, user, machine IP, path) to `project_meta.json`, snapshots to
`history/<project>_vN/`, and pushes to the Jarvis server when configured.

### `jarvis-graphify update` — incremental (only changed files)

```bash
jarvis-graphify update                   # re-enrich only new/modified files (fast)
jarvis-graphify update /path/to/project  # update a specific project
jarvis-graphify update --no-enrich       # reuse summaries; leave changed nodes empty (AI modes)
jarvis-graphify update --force-libraries # also re-enrich library summaries
jarvis-graphify update --no-integrate    # don't refresh existing rules (missing ones still created)
jarvis-graphify update -v                # verbose — show which nodes are updated
jarvis-graphify update --no-embedding    # skip re-embedding this run
```

### `jarvis-graphify render` — finalise a scan from graph.json (AI modes)

```bash
jarvis-graphify render .                 # re-render html/md/feedback from graph.json,
                                         # assign the next version, record metadata,
                                         # push to the Jarvis server
jarvis-graphify render . --out /tmp/out --no-integrate
jarvis-graphify render . --no-embedding  # skip embeddings for this render
```

### `jarvis-graphify embed` — build semantic-search vectors

Embeddings power **semantic** search (`find` / `ask` / MCP `find_symbol`) — matching by
meaning instead of exact keywords. Once an embedding model is configured
(`jarvis-graphify configure --embedding-model`), vectors are built **automatically**
every time you run `jarvis-graphify .` / `update` / `render` (skip a single run with
`--no-embedding`). Use the standalone `embed` command when you want to (re)build the
index alone — no re-scan, no re-enrichment — e.g. the first time you turn embeddings
on for an already-scanned project, or after switching embedding models:

```bash
jarvis-graphify embed .                                    # build from the existing graph.json
jarvis-graphify embed . --embedding-model nomic-embed-text  # (re)configure the model, then build
jarvis-graphify embed . --embedding-provider litellm --embedding-url https://your-api/v1 --embedding-key sk-...
```

Vectors are written to `graph_embeddings.json`, built `--concurrency` nodes at a time
(same setting as scan/update). Nodes are embedded in parallel via a thread pool, so
larger projects build the index in a fraction of the sequential time.

### `jarvis-graphify server-config` — Jarvis server push target

```bash
jarvis-graphify server-config --url https://jarvis.example.com --api-key JRV-KEY-123
jarvis-graphify --server-config --url https://jarvis.example.com --api-key JRV-KEY-123   # flag form
jarvis-graphify server-config --no-ssl-verify --url https://jarvis.internal --api-key K  # self-signed certs
jarvis-graphify server-config --show     # show current config (key masked)
jarvis-graphify server-config --clear    # stop pushing
```

Stored at `~/.jarvis-graphify/server.json` (chmod 600). Once set, every
scan / update / render POSTs scan metadata and PUTs every output file to
`/api/v1/projects/<project_uuid>/scans/<project>_vN/files/<name>` — a separate
folder per project on the server.

### `jarvis-graphify integrate` — (re)write AI-tool rules manually

```bash
jarvis-graphify integrate                # all three: Cursor + Claude Code + Codex
jarvis-graphify integrate --cursor       # Cursor only  → .cursor/rules/jarvis-graphify.mdc
jarvis-graphify integrate --claude       # Claude Code  → CLAUDE.md
jarvis-graphify integrate --codex        # Codex / OpenAI Agents → AGENTS.md
```

### `jarvis-graphify env` — show the configuration surface

Prints every `JARVIS_GRAPHIFY_*` variable, what it sets, its default, and
marks the ones currently set in your shell. Names and defaults only — never
values, so the output is safe to paste into an issue.

```bash
jarvis-graphify env
```

### Misc

```bash
jarvis-graphify --version
jarvis-graphify --help
jarvis-graphify <command> --help         # per-command help
```

---

## Incremental update (`jarvis-graphify update`)

After the first full scan, use `update` instead of a full rescan when you add or modify files:

```bash
jarvis-graphify update                   # re-enrich only changed files
jarvis-graphify update --force-libraries # also refresh library summaries
jarvis-graphify update -v                # verbose — show each updated node
```

### How it works

| File state | What happens |
|-----------|-------------|
| **Modified** (mtime > graph.json) | All nodes in this file are re-enriched |
| **New file** | Scanned and enriched from scratch |
| **Deleted file** | Its nodes are removed from the graph |
| **Unchanged file** | Existing summaries reused — no LLM call |
| **Library / import** | Summary always reused (use `--force-libraries` to refresh) |

The `update` command outputs a clear summary:

```
jarvis-graphify 1.1.0  update (incremental)
  project : /path/to/your-project

[1/3] Scanning codebase…
  142 nodes · 89 edges · 5 entry points

[2/3] Detecting changes…
  3 file(s) changed since last graph
    • src/api.py  (modified)
    • src/models/user.py  (new)
    • src/utils/parser.py  (modified)
  Reusing 118 existing summaries
  Enriching 24 nodes via ollama (qwen3:4b)…
  enriched 24 nodes

[3/3] Rebuilding graph…
Done. 24 nodes updated, 118 reused.
```

> **First run with `update`:** if no `graph.json` exists yet, it performs a full scan automatically.

---

## Scan performance (concurrency & timeouts)

Enrichment, library vulnerability lookups, and embeddings are all independent
per-node network calls, so they run in a **thread pool of `concurrency` workers**
instead of one call at a time — the default (**10**) cuts scan time roughly
10x over the old sequential behaviour on medium/large codebases.

```bash
jarvis-graphify configure --concurrency 20            # this project
jarvis-graphify configure --concurrency 20 --global   # every project on this machine
```

Stored in `settings.json` under `"scan": { "concurrency": 10 }`. Raise it if your
backend has spare capacity (a hosted API, a beefy self-hosted vLLM box); lower it
if you're hitting rate limits (HTTP 429) on a shared/rate-limited endpoint.

**Per-request timeout** — each LLM call defaults to a 60s timeout (`timeout` in the
backend's block in `settings.json`), with up to 3 retries on transient failures
(429/5xx/timeouts) using a short bounded backoff. Raise `timeout` if you're running a
large local model that's genuinely slow to respond:

```json
{
  "llm": {
    "backend": "ollama",
    "ollama": { "base_url": "http://127.0.0.1:11434", "model": "qwen3:14b", "timeout": 180 }
  }
}
```

---

## Exclusions

Control what gets LLM summaries and what gets sensitivity scanning via the `exclude`
section in `jarvis-graphify-in/settings.json`:

```json
{
  "exclude": {
    "libraries": ["os", "sys", "re", "json", "typing", "abc", "pathlib",
                  "collections", "itertools", "functools"],
    "methods":   ["__init__", "__str__", "__repr__", "__eq__", "__hash__",
                  "__len__", "__iter__", "__next__"],
    "enrich_files":      [],
    "sensitivity_files": ["tests/**", "**/*.example", "**/*.sample"]
  },
  "llm": { ... }
}
```

### Exclusion rules

| Key | Applies to | Effect |
|-----|-----------|--------|
| `libraries` | `import` nodes whose name matches | Skip LLM summary generation — node still appears in graph, just without a summary |
| `methods` | `method` and `function` nodes whose bare name matches (e.g. `__init__`) | Skip LLM summary generation |
| `enrich_files` | Glob patterns matched against file path | Skip LLM enrichment for **all nodes** in matching files |
| `sensitivity_files` | Glob patterns matched against file path | Skip sensitive-data scanning for matching files (they won't appear as red nodes) |

### Examples

**Skip stdlib and boilerplate — fastest scans:**
```json
"exclude": {
  "libraries": ["os", "sys", "re", "json", "typing", "abc", "pathlib",
                "collections", "itertools", "functools", "logging", "datetime"],
  "methods":   ["__init__", "__str__", "__repr__", "__eq__", "__hash__",
                "__len__", "__iter__", "__enter__", "__exit__"]
}
```

**Skip test files entirely:**
```json
"exclude": {
  "enrich_files":      ["tests/**", "**/test_*.py", "**/*_test.py"],
  "sensitivity_files": ["tests/**", "**/fixtures/**"]
}
```

**Skip generated / migration files from sensitivity scanning:**
```json
"exclude": {
  "sensitivity_files": ["**/migrations/**", "**/*.generated.*", "**/*.example"]
}
```

> Exclusions are read from `jarvis-graphify-in/settings.json` in the project directory (or any parent).
> Run `jarvis-graphify setup` to get a pre-filled template with sensible defaults.

---

## IDE deep-integration (`jarvis-graphify integrate`)

After generating the graph, run `integrate` to automatically wire the knowledge graph
into your AI coding tools:

```bash
cd /path/to/your-project
jarvis-graphify .           # generate the graph
jarvis-graphify integrate   # create IDE rules for all supported tools
```

This creates project-level rules that instruct each AI tool to **always consult the
pre-computed knowledge graph before reading raw source files**, reducing token usage
and giving the AI richer context on every query.

### What gets created

| Tool | File created / updated | Effect |
|------|----------------------|--------|
| **Cursor** | `.cursor/rules/jarvis-graphify.mdc` | `alwaysApply: true` rule — injected into every Cursor AI request |
| **Claude Code** | `CLAUDE.md` | `<!-- jarvis-graphify:start/end -->` section — read by Claude Code on every session |
| **Codex / OpenAI Agents** | `AGENTS.md` | Standard Codex agents knowledge file |

### How the AI uses it

Each rule tells the AI:

1. **Project questions** → read `jarvis-graphify-out/graph_understanding.md` first (pre-summarised, lowest token cost)
2. **Node-level detail** → look up in `jarvis-graphify-out/graph.json` by `id` or `label`
3. **Raw source** → only when implementation specifics aren't covered by the graph
4. **Library questions** → check node `summary.DECAY` + `summary.VULNERABILITIES` in graph.json

The rules also embed live stats (node count, edge count, entry points, sensitive files)
pulled from `graph.json` so the AI knows the graph exists and what it contains.

### Keeping it up to date

Re-run both commands after significant code changes:

```bash
jarvis-graphify .           # regenerate graph
jarvis-graphify integrate   # refresh IDE rules with updated stats
```

The `integrate` command is idempotent — it replaces the existing section rather than appending.

---

## Using the graph

Open `jarvis-graphify-out/graph.html` in any browser — no internet required.

| Action | Result |
|--------|--------|
| **Click a node** | WHAT / WHY / IMPACT / EXTEND in the sidebar |
| **Click a library** | WHAT / WHY / IMPACT / DECAY / VULNERABILITIES |
| **Click a 🔴 red node** | Sensitive findings (category + line number) |
| **Entry point chips ⭐** | Jump to any entry point |
| **Next nodes panel** | All outgoing connections — click to traverse |
| **Breadcrumb trail** | Navigate back through your path |
| **Search box** | Find and highlight any node |
| Scroll / Drag | Zoom / Pan |

### Node colours

| Colour | Meaning |
|--------|---------|
| ⭐ Gold star | Entry point |
| 🔵 Blue box | Source file |
| 🟠 Orange ellipse | Class |
| 🟢 Green dot | Function |
| 🩵 Teal dot | Method |
| 🔴 Red diamond | Library / import |
| 🔴 Red (any shape) | Sensitive file — credentials / PII / secrets detected |

---

## Troubleshooting

**`jarvis-graphify: command not found`**
```bash
export PATH="$HOME/.local/bin:$PATH"
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
```

**`No LLM config found`**  
Run `jarvis-graphify setup`, then edit `jarvis-graphify-in/settings.json`.

**`SSL: CERTIFICATE_VERIFY_FAILED`**  
Add `"ssl_verify": false` to the `ollama` or `litellm` block.

**`Connection refused` (Ollama)**  
Start the server: `ollama serve`

**`boto3 is required for AWS Bedrock`**  
```bash
~/.jarvis-graphify/venv/bin/pip install boto3
```

**`Could not connect to the endpoint URL` (Bedrock)**  
Check your `region` and that the model is enabled in AWS Console → Bedrock → Model access.

**LLM returns empty responses**  
Run `jarvis-graphify . -v` to see which nodes fail. Try a smaller/faster model or check rate limits.

---

## How it works

```
scanner.py     → AST-based code scan (Python) + regex (JS/TS/Java/Go)
                 detects: files, classes, functions, methods, imports
                 flags:   entry points, sensitive data

enricher.py    → sends each node to your LLM for a structured summary
                 code nodes:    WHAT / WHY / IMPACT / EXTEND
                 library nodes: WHAT / WHY / IMPACT / DECAY / VULNERABILITIES

graph_builder  → assembles nodes + edges, BFS traversal from each entry point

renderer.py    → graph.html (vis.js), graph.json, graph_understanding.md
```

---

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for the full history.

**Latest — 1.4.0:** releases, binaries and installers all moved into this
repository; a Linux arm64 binary; fixed a Windows installer that had been
serving the previous version; new [distribution guide](docs/DISTRIBUTION.md).
No breaking changes.

**1.3.0:** environment-variable configuration for every setting, so the tool
runs in CI and containers with no config file and no credentials on disk;
`jarvis-graphify env`; private registry mirrors; a test suite and CI.

---

## Tech stack

Deliberately small. The whole point is that this installs anywhere, including
inside corporate networks where each new package is a procurement conversation.

| Layer | What it uses |
|---|---|
| Language | Python 3.9+ |
| Runtime dependencies | [`requests`](https://pypi.org/project/requests/) — and nothing else |
| Code parsing | `ast` (Python, exact call edges) · conservative regex extraction (other languages) |
| Concurrency | `concurrent.futures.ThreadPoolExecutor` |
| HTTP | `urllib.request` (stdlib) |
| Visualisation | [vis-network](https://visjs.github.io/vis-network/) — vendored and inlined, so `graph.html` opens offline from `file://` |
| Agent interface | [Model Context Protocol](https://modelcontextprotocol.io/) over stdio |
| Dependency intelligence | [PyPI](https://pypi.org) · [npm](https://www.npmjs.com) · [OSV.dev](https://osv.dev) |
| Packaging | `setuptools` via `pyproject.toml` · PyInstaller for standalone binaries · Homebrew tap |
| Tests / lint | `pytest` · `ruff` |

LLM backends are pluggable and none is required to produce a structural graph
(`--no-enrich`): Ollama, any OpenAI-compatible API, a Jarvis server, or AWS
Bedrock.

---

## Documentation

| Document | What's in it |
|---|---|
| [docs/CONFIGURATION.md](docs/CONFIGURATION.md) | Every setting, environment variable and backend, with recipes for CI, air-gapped and proxied networks |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | How the pipeline fits together and why it is built this way |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Local setup, project layout, and how to add a config option, language or backend |
| [docs/DISTRIBUTION.md](docs/DISTRIBUTION.md) | Building the wheel and the standalone binaries, how the installers work, cutting a release, and shipping your own fork |
| [SECURITY.md](SECURITY.md) | Reporting vulnerabilities, and exactly what this tool does with your code and credentials |
| [CHANGELOG.md](CHANGELOG.md) | Release history |

---

## Contributing

Contributions are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) covers getting
set up, the project layout, and the conventions a change needs to follow —
the short version is: no new runtime dependencies, nothing hardcoded that a
user might need to change, and a scan must never die on a recoverable error.

```bash
git clone https://github.com/drona-jarvis-org/jarvis_graphify.git
cd jarvis_graphify/jarvis_graphify
pip install -e ".[dev]"
python -m pytest && ruff check .
```

Participation is governed by the [Code of Conduct](CODE_OF_CONDUCT.md).

Found a security issue? Please report it privately — see [SECURITY.md](SECURITY.md).

---

## License

[MIT](LICENSE) © Abhijit Chaudhry

You are free to use, modify and distribute this, commercially included. The
only requirement is that the copyright notice travels with it.
