# jarvis-graphify

> **Enriched code knowledge graph** — point it at any codebase and get an interactive graph where every node has a working summary, every library has a threat profile, and every sensitive file is flagged.
> AI coding tools (Cursor, Claude Code, Codex) are wired in automatically — they read the graph first, cutting token usage by **10–50×** on every project query.

![jarvis-graphify interactive graph](docs/assets/graph-ui.png)

---

## Why jarvis-graphify?

Without the graph, an AI tool answers "which files handle anonymisation?" by opening dozens of source files, searching directories, and burning 20 000–100 000 tokens per question.

With the graph, it reads one pre-computed file (`graph_understanding.md`) and goes straight to the exact files and line numbers — **~2 000 tokens, same answer, better reasoning**.

### Token cost comparison (real project, 142-node codebase)

| Approach | Files explored | Token cost |
|----------|---------------|-----------|
| **With jarvis-graphify graph** | graph_understanding.md + 2 targeted files | ~$0.37 for 1M tokens |
| Without graph (raw source exploration) | 25+ files browsed | ~$0.58 for 1.7M tokens |

![Claude Code using graph files](docs/assets/claude-with-graph.png)
*Claude Code with graph loaded — pinpoints exactly which files handle anonymisation in 2 searches*

![Cursor without graph](docs/assets/cursor-without-graph.png)
*Same question without graph — explores 25+ files speculatively*

![Claude billing showing low cost](docs/assets/billing.png)
*Real billing: a full codebase scan + repeated queries costs under $1*

> **Copy your 4 screenshots to `docs/assets/` with these names:**
> `graph-ui.png`, `claude-with-graph.png`, `cursor-without-graph.png`, `billing.png`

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
curl -fsSL https://raw.githubusercontent.com/drona-jarvis-org/jarvis-graphify-releases/main/install.sh | bash
```

**Windows (PowerShell):**
```powershell
Invoke-WebRequest -Uri "https://raw.githubusercontent.com/drona-jarvis-org/jarvis-graphify-releases/main/install.ps1" -OutFile install.ps1; .\install.ps1
```

After install, restart your terminal then verify:
```bash
jarvis-graphify --version
```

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
curl -fsSL https://raw.githubusercontent.com/drona-jarvis-org/jarvis-graphify-releases/main/install.sh | bash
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

### v1.2.0 (refresh) — Parallel scanning: ~10x faster enrichment, library intel, and embeddings

**Concurrency (the big one)**
- LLM enrichment, library vulnerability lookups (PyPI/npm/OSV.dev), and embeddings
  were all strictly sequential — one network call at a time. Now they run in a thread
  pool of **10 workers by default**, configurable per-project or machine-wide:
  `jarvis-graphify configure --concurrency 20 [--global]` → stored as
  `settings.json → scan.concurrency`
- Verified locally: an 8-file test project against a mock backend went from 34.4s
  (concurrency=1) to 5.2s (concurrency=10) — a ~6.6× speedup with identical output;
  gains scale further with node count and worker count

**Timeout / retry tuning**
- Default per-request LLM timeout lowered from 300s to **60s** (`timeout` in the
  backend's `settings.json` block — raise it back up for slow local models) so one
  stuck node can no longer stall a scan for up to 15 minutes
- Retry backoff tightened (2s/4s vs 3s/6s, +5s vs +10s on a 429) since a slow node
  no longer blocks the rest of the batch

**`--no-embedding` flag**
- `jarvis-graphify .` / `update` / `render` now accept `--no-embedding` to skip
  building semantic-search vectors for a single run even when an embedding model is
  configured
- `jarvis-graphify embed` remains the standalone way to (re)build the semantic index
  alone, after enrichment is already done — e.g. the first time you turn embeddings
  on for an already-scanned project

### v1.2.0 — Setup modes, guided configure, versioned scans, scan metadata, Jarvis server push

**Graph intelligence upgrades**
- Real **call-graph extraction** (Python AST): `calls` edges connect functions/methods/classes across files
- **Entry → exit flows**: exit points (terminal code) detected and shown alongside entry points; Flow tab walks entry→exit step by step
- **Project-structure hierarchy**: project → packages/folders → files → entities as first-class graph nodes; 🗂 Structure tree in the HTML and an ASCII project tree in graph_understanding.md
- **Per-node connections with reasons**: every node lists "called/referenced by" and "calls/uses" with a why for each edge (both directions), in graph.json, the report, and the HTML sidebar
- `.env` files always flagged sensitive (by nature), even when no secret pattern matches; local packages no longer misdetected as third-party libraries
- Library VULNERABILITIES never answer just "not known" — specific CVEs or inherent risk classes + "verify against OSV.dev"
- Summaries upgraded to contribution grade: inputs/outputs, side effects, dependent flows named — with caller/callee context fed into every prompt
- HTML UI overhaul: top toolbar (fit/zoom/physics), entry/exit/sensitive chips, Details · Flow · Structure tabs, connection cards with reasons, smooth scroll/zoom/keyboard navigation

**Uniform structured sections on EVERY node (folders included)**
- Every node — project, folder/package, file, class, function, method, library — carries
  the same separate sections: **WHAT** (short detail), **WHY** (why it exists in the project),
  **IMPACT** (what breaks + rough % of code affected, measured), **VULNERABILITIES**
  (of the node itself — never blank), plus EXTEND for code and DECAY for libraries
- Stored as a structured `sections` object per node in `graph.json` AND rendered as
  separate coloured sections in the HTML details pane and the report
- Folders/project are now first-class enriched nodes (LLM/AI writes their sections;
  deterministic fallbacks guarantee all four sections even on structure-only scans)
- Folder impact % inherits the highest-impact entity inside the folder

**Deep understanding upgrades**
- **⚡ Measured blast radius**: every node carries `impact_pct` — the % of code entities that transitively depend on it — quoted in IMPACT summaries, shown as a badge in the UI and in the report
- **📡 Live library intel (experimental)**: latest version, release date, library age, and OSV.dev vulnerabilities with the exact "fixed in" version — fetched from PyPI/npm at scan time (`--offline` to skip; tolerates corporate proxies)
- **▶ Start-here pointers**: project and folder nodes tell you where to begin traversing (first ⭐ entry point in their subtree)
- Folder/package nodes get auto-summaries (contents + starting point), shown as one-line snippets with ellipsis on connection cards and tree tooltips

**Brain/hands code gateway + drift detection (custom_intelligence)**
- `assess_plan(intent, steps)` (MCP) / `jarvis-graphify assess` — drift check before coding:
  graph signals (unknown targets, blast radius) + a short LLM verdict; catches plans that
  diverge from the request before a token is spent
- `draft_code(plan, targets)` (MCP) / `jarvis-graphify draft` — delegate output-heavy code
  generation to the configured custom model (jarvis_server/litellm/ollama), grounded with real
  signatures and verified against the graph; hallucinated symbols are rejected and cheaply
  delta-retried (brain plans, cheap model types, graph verifies — token-saving model cascade)
- Input optimization: generation gets the smallest grounded slice (real signatures), never whole files
- Generation logging (jarvis_server mode only): every generation → generation_log.jsonl +
  generation_log.html (tokens, machine user, IP, copilot, verification) and pushed to the Jarvis server

**MCP server + semantic search (query the graph, don't grep it)**
- `jarvis-graphify serve-mcp` — MCP server exposing the graph as structured tools
  (`find_symbol`, `who_calls`, `calls`, `impact_of`, `flow_from`, `node_detail`,
  `security_report`, `lib_risk`); agents get exact ~200-token answers instead of grepping
- `jarvis-graphify ask "…"` — answer a question from the graph, no source reading
- `jarvis-graphify find "…"` — semantic/keyword symbol search
- Semantic index: `graph_embeddings.json` built at scan time when the backend exposes
  an /embeddings endpoint (litellm/ollama/jarvis_server); keyword fallback otherwise
- Injected AI rules now tell agents to prefer MCP tools and route by question type

**Guided configure (`jarvis-graphify configure`, also runs at install time)**
- Mode picked at install: `custom_intelligence` / `claude` / `cursor` / `codex`
- `custom_intelligence` then asks for a backend: `jarvis_server` (url + key),
  `litellm` — any model hosted OpenAI-style locally or remotely (url + key + model),
  or `ollama` (url + key + model)
- `jarvis_server` backend also becomes the push target for scan results
- Fully scriptable: `jarvis-graphify configure --mode ollama --url http://127.0.0.1:11434 --model_name qwen3:4b`

**Four setup modes (`jarvis-graphify setup`)**
- `custom_intelligence` — your own LLM does the enrichment (previous behaviour)
- `claude` / `cursor` / `codex` — the AI assistant itself performs scan + update:
  scan & update skills/rules are installed into `.claude/skills/`, `.cursor/rules/`,
  or `AGENTS.md`; each shows an explicit caution that **sensitive project data goes
  to Anthropic / Cursor / OpenAI** and requires confirmation (`--yes` for scripts)
- AI modes are token-optimised: structure comes from `--no-enrich` (zero AI reads),
  the AI fills only empty summaries (one read per file), then `jarvis-graphify render`
  regenerates all outputs
- ONE smart skill per tool (`/jarvis-graphify-scan`, Cursor rule, AGENTS.md workflow):
  first run = full scan, later runs auto-update only files modified since the last scan
- Bonus: when the tool's headless CLI is installed (`claude`, `cursor-agent`, `codex`),
  a plain `jarvis-graphify .` / `update` enriches automatically with **that tool's own
  logged-in model** — batched (~15 nodes per call), no API key, nothing from settings

**Token-optimised enrichment (all modes)**
- README*, CHANGELOG*, LICENSE*, `docs/**`, `*.md`/`*.rst`/`*.txt`, lockfiles
  (`package-lock.json`, `poetry.lock`, `Cargo.lock`, `go.sum`, …) and non-code
  file nodes are never sent to the LLM

**Versioned scans + feedback**
- Every scan gets an incremented version tag `<project>_v<N>`
- Outputs snapshot to `jarvis-graphify-out/history/<project>_v<N>/`
- New `feedback.md` per scan — record wrong summaries, missed entities,
  false-positive sensitive findings; versioned and pushed with the scan

**Scan metadata (`project_meta.json`)**
- Project name, stable project UUID (created on first scan), creation date,
  project folder path, machine username, machine IP, last scan datetime
- Every scan appends an entry with version, datetime, user, IP, and graph stats
- The same block is embedded in `graph.json` as `scan_meta`

**Jarvis server push (`jarvis-graphify server-config`)**
- `jarvis-graphify server-config --url <URL> --api-key <KEY>` (stored at
  `~/.jarvis-graphify/server.json`, chmod 600)
- Once set, every scan / update / render pushes scan metadata plus every output
  file to the server into a per-project folder keyed by `project_uuid`
- New `render` command for AI modes: re-render html/md/feedback from graph.json,
  assign the version, record metadata, push

### v1.2.0 — Auto-integrate + stronger AI rules + secret scanning for all file types

**Auto-inject always-apply rules**
- `jarvis-graphify .` now automatically injects always-apply rules into Cursor (`.cursor/rules/jarvis-graphify.mdc`), Claude Code (`CLAUDE.md`), and Codex (`AGENTS.md`) at the end of every scan — no separate `integrate` step needed
- Rules are re-stamped after every `update` too, keeping entry points and stats current
- Skip with `--no-integrate` if you manage your own IDE rules

**Stronger AI workflow rules**
- Cursor rule: `alwaysApply: true` with a mandatory 4-step workflow (Orient → Pinpoint → Open only those files → Act) and a clear token cost comparison (~2 000 vs 20 000–100 000)
- Claude Code + Codex rules updated to match — same prescriptive steps, same token guidance
- Entry points and sensitive files listed inside the rules so AI tools know the system boundaries without reading source

**Secret scanning for non-code files**
- `.env`, `.env.local`, `.env.production` (and all `.env.*` variants) are now scanned for secrets
- `.yaml`, `.yml`, `.json`, `.toml`, `.ini`, `.cfg`, `.pem`, `.key`, `.cer`, `.xml` and more are scanned
- Files over 512 KB (e.g. `package-lock.json`) are skipped automatically
- Example/template files (`*.example`, `*.sample`, `*.stub`, etc.) are excluded — they're meant to be committed
- These file types appear as red nodes in the graph only when a finding is detected

**Exclusions**
- `exclude.libraries` in `settings.json` — skip LLM enrichment for stdlib / noise imports
- `exclude.methods` — skip enrichment for boilerplate methods (`__init__`, `__str__`, etc.)
- `exclude.enrich_files` — glob patterns to skip enrichment entirely for matching files
- `exclude.sensitivity_files` — glob patterns to skip secret scanning for test fixtures, generated files, etc.

**Incremental update**
- `jarvis-graphify update` — re-enriches only files modified since the last graph; reuses all other summaries
- `--force-libraries` to also refresh library DECAY/VULNERABILITIES summaries
- Prints a clear diff: which files changed, how many nodes updated vs reused

---

### v1.1.0
- Collapsible sidebar panels (entry points, sensitive files) with count badges
- Two-tab node detail (Details / ⚡ Flow)
- Execution flow tab: numbered path from entry point to exit with connector lines
- `jarvis-graphify integrate` command — inject rules into Cursor, Claude Code, Codex
- `jarvis-graphify integrate --cursor / --claude / --codex` — individual targets

### v1.0.0
- Initial release: scan, enrich, render pipeline
- Python AST scanner + JS/TS/Java/Go regex scanner
- Ollama, LiteLLM, AWS Bedrock backends
- Sensitive data detection in code files
- Entry point detection (routes, CLI, main)
- Interactive vis.js graph with sidebar

---

## License

MIT
