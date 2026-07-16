# jarvis-graphify skill

## Trigger
`/jarvis-graphify`

## What it does
Scans any codebase and generates an enriched knowledge graph where **every node has a working summary**.

### Code nodes (functions, methods, classes, files)
Each gets a structured LLM summary with four sections:
- 📌 **WHAT** — what it does mechanically
- 🎯 **WHY** — why it exists in this project
- ⚡ **IMPACT** — what breaks if it is removed or wrong
- 🔧 **EXTEND** — how to extend or modify it

### Library nodes (imports)
Each gets a five-section profile from the LLM:
- 📌 **WHAT** — what the library does
- 🎯 **WHY** — why it is used in this project
- ⚡ **IMPACT** — what breaks if removed
- ⏳ **DECAY** — maintenance health (LOW / MEDIUM / HIGH) with explanation
- 🔴 **VULNERABILITIES** — known CVEs and security issues from LLM training data

### Entry points
Automatically detected: `main`, `run`, `start`, Flask/FastAPI routes, Click CLI commands, `if __name__ == "__main__"` blocks. Shown as gold ⭐ stars in the graph.

### Interactive traversal
Click any node → see its summary + all **next nodes** (direct outgoing connections) as clickable chips in the sidebar. Click a chip to navigate to that node and see its next nodes — walk the entire graph step by step. A breadcrumb trail tracks where you've been.

## Modes (chosen at `jarvis-graphify setup`)
| Mode | Who enriches | Data privacy |
|------|-------------|--------------|
| `custom_intelligence` | Your own LLM (ollama / litellm / bedrock) | Code goes only to the endpoint you control |
| `claude` | Claude Code (installs the `/jarvis-graphify-scan` skill — full scan first time, incremental after) | ⚠ project data (incl. sensitive content) goes to Anthropic |
| `cursor` | Cursor AI (installs `.cursor/rules/` scan + update rules) | ⚠ project data goes to Cursor |
| `codex` | Codex / OpenAI Agents (AGENTS.md workflow) | ⚠ project data goes to OpenAI |

AI modes are token-optimised: structure comes from `--no-enrich` (no AI reads), the AI
only fills summaries (one read per file, docs/lockfiles skipped), then `jarvis-graphify render`
regenerates the outputs.

## Outputs (written to `jarvis-graphify-out/`)
| File | Description |
|------|-------------|
| `graph.html` | Interactive vis.js graph with full sidebar |
| `graph.json` | Full graph data (nodes, edges, summaries, traversals, scan_meta) |
| `graph_understanding.md` | Text report of every entity with structured summaries |
| `feedback.md` | Per-scan feedback template (wrong summaries, missed entities, …) |
| `project_meta.json` | Project uuid + scan history (version, datetime, user, machine IP, path) |
| `history/<project>_v<N>/` | Versioned snapshot of every scan's outputs |

Every scan gets an incremented version tag `<project>_v<N>`.

## Usage
```bash
jarvis-graphify configure          # guided: mode → backend (jarvis_server/litellm/ollama) → url/key/model
jarvis-graphify configure --mode ollama --url http://127.0.0.1:11434 --model_name qwen3:4b
jarvis-graphify configure --mode jarvis_server --url https://jarvis.example.com --key <KEY>
jarvis-graphify setup              # same flow (alias)
jarvis-graphify .                  # full run — LLM summaries + library profiles
jarvis-graphify . --no-enrich      # fast scan — structure only, no LLM calls
jarvis-graphify update .           # incremental — only re-enrich changed files
jarvis-graphify render .           # re-render from graph.json (AI modes), bump version
jarvis-graphify . -v               # verbose — see each node being enriched
jarvis-graphify /path/to/project   # any absolute path
jarvis-graphify . --out /tmp/out   # custom output directory
```

## Query the graph (MCP · ask · find)
```bash
jarvis-graphify serve-mcp .              # MCP server — 10 tools: find_symbol / who_calls /
                                         # impact_of / flow_from / security_report / assess_plan /
                                         # draft_code (brain plans, custom model generates, graph verifies)
jarvis-graphify ask "how does auth work?"  # answer from the graph, no source reading
jarvis-graphify find "rate limiting"       # semantic/keyword symbol search (JSON)
jarvis-graphify configure --embedding-model nomic-embed-text  # enable semantic search (local ollama, auto-downloads model)
jarvis-graphify embed .                     # build vectors from existing graph.json (no re-scan)
jarvis-graphify assess "add user export" --steps "export_user, save_file"   # drift check (graph + LLM)
jarvis-graphify draft "implement export_user" --targets "UserService"       # grounded, verified code-gen
```
The MCP server is **auto-registered** for Claude Code (`.mcp.json`), Cursor
(`.cursor/mcp.json`) and VS Code (`.vscode/mcp.json`) on every scan/integrate, so
agents connect the graph tools automatically. Query utilization (every tool call:
tool, query, machine user, IP, client) is logged to `utilization_log.jsonl` and
pushed to the Jarvis server whenever a server target is configured (server-config
set, or the jarvis_server backend).

Semantic search: `graph_embeddings.json` is built (a) automatically during
`jarvis-graphify .` / `render`, and (b) on demand via `jarvis-graphify embed`.
Embeddings use a dedicated provider — set with `configure --embedding-model` — so
you can run a small LOCAL ollama model (auto-downloaded) even when chat is on
jarvis_server/litellm. jarvis_server backend uses its own `/api/v1/llm/embeddings`.
Without an embeddings provider, `find`/`ask` fall back to keyword search.

## Server push
```bash
jarvis-graphify server-config --url https://jarvis.example.com --api-key <KEY>
```
Once set, every scan / update / render pushes the scan metadata and all output
files to the Jarvis server, stored in a per-project folder keyed by `project_uuid`.

## Config (cursor_gate_config.json)
Place in `.claude/`, `.cursor/`, or `.codex/` in your project or any parent directory.

**Ollama (local):**
```json
{ "backend": "ollama", "ollama": { "base_url": "http://127.0.0.1:11434", "model": "qwen3:4b" } }
```

**LiteLLM / corporate endpoint:**
```json
{ "backend": "litellm", "litellm": { "base_url": "https://...", "model": "gpt-4o", "api_key": "sk-...", "ssl_verify": false } }
```
> Use `"ssl_verify": false` for corporate / self-signed certificates.
