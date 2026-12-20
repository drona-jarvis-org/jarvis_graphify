# Architecture

How jarvis-graphify turns a directory of source files into a queryable
knowledge graph, and why it is built the way it is.

---

## The problem it solves

An AI assistant asked a question about an unfamiliar codebase explores it by
reading files — grep, open, follow an import, open another. On a large
project that costs tens of thousands of tokens per question, repeated for
every question, and the assistant still only sees the files it happened to
open.

jarvis-graphify pays that cost **once**, offline, and writes the result to
disk. A question then costs a graph query of roughly 200 tokens instead of a
file-reading expedition. The graph also holds things reading cannot cheaply
recover: who calls what across files, how much of the codebase transitively
depends on a given function, and which dependencies carry known
vulnerabilities.

## Design constraints

Four constraints explain most of the structure.

**One runtime dependency.** `requests`, and nothing else. HTTP, JSON,
threading, AST parsing and the HTML renderer are all standard library. This
tool is meant to run inside corporate networks where each new package is a
procurement conversation, and as a single-file binary with no install step.

**Never die mid-scan.** A scan takes minutes and costs tokens. A bad config
value, an unreachable registry, an unparseable source file — each degrades to
a default and a warning. The only hard failures are ones where continuing
would silently produce a *wrong* result.

**The output is a file, not a service.** Everything lands in
`jarvis-graphify-out/`. No daemon, no database, no network dependency to read
it back. `graph.html` opens from `file://` with the visualisation library
inlined, so it works with no internet connection.

**Nothing hardcoded that a user might need to change.** Endpoints, models,
directory names, timeouts and concurrency all resolve through `env.py`. See
[CONFIGURATION.md](CONFIGURATION.md).

## The pipeline

```
                     ┌──────────────┐
  source files  ───► │  scanner.py  │  AST + regex extraction
                     └──────┬───────┘
                            │  nodes: project, folder, file, class,
                            │         function, method, library
                            ▼
                     ┌──────────────┐
                     │ sensitive.py │  secrets, PII, credentials
                     └──────┬───────┘
                            ▼
         ┌──────────────────┴──────────────────┐
         │          enrichment (parallel)      │
         │                                     │
    ┌────▼─────┐   ┌──────────────┐   ┌────────▼──────┐
    │enricher  │   │ lib_intel.py │   │ embeddings.py │
    │   .py    │   │ PyPI/npm/OSV │   │   vectors     │
    │ LLM      │   └──────────────┘   └───────────────┘
    │ summaries│
    └────┬─────┘
         │  (cli_enricher.py in AI-assisted modes)
         ▼
  ┌──────────────────┐
  │ graph_builder.py │  nodes + edges + impact_pct
  └────────┬─────────┘
           ▼
     graph.json  ◄──────── the single durable artifact
           │
     ┌─────┴────────┬──────────────┬─────────────┐
     ▼              ▼              ▼             ▼
 renderer.py   integrator.py   query.py    mcp_server.py
 graph.html    CLAUDE.md       ask/find    MCP tools
 understanding AGENTS.md
 .md           .mcp.json
```

### Stage by stage

**`scanner.py` — extraction.** Walks the tree and pulls out entities per
file. Python goes through the `ast` module, which gives exact call edges.
Other languages use conservative regex extraction — deliberately biased to
precision over recall, because a false node costs tokens on every subsequent
scan and pollutes every summary that mentions it.

**`sensitive.py` — secret detection.** Pattern-matches hardcoded credentials,
keys and PII across all file types. `.env` files are flagged by nature, not
by pattern, since their contents are sensitive whether or not a regex fires.

**`enricher.py` — the expensive stage.** For each node, sends the source plus
neighbouring context to the configured LLM and asks for six structured
sections: WHAT it does, WHY it exists, IMPACT if it changes, VULNERABILITIES,
how to EXTEND it, and DECAY signals. Runs on a thread pool —
`JARVIS_GRAPHIFY_CONCURRENCY`, default 10. Docs and lockfiles are skipped
unconditionally to save tokens.

`cli_enricher.py` is the alternative path for `claude` / `cursor` / `codex`
modes, where the AI assistant performs the enrichment in batches instead of
an API being called directly.

**`lib_intel.py` — dependency intelligence.** For each import node, queries
PyPI or npm for the latest version and release dates, and OSV for known
vulnerabilities with the exact fixed-in version. Short timeouts, silent
per-library fallback, and the whole stage is skippable with `--offline` or
`JARVIS_GRAPHIFY_OFFLINE`. Only package names leave the machine.

**`embeddings.py` — semantic index.** Builds vectors so `ask` and `find`
can match on meaning rather than substring. Configured separately from the
chat model, because running embeddings on a local Ollama while chat goes to a
hosted API is the common case.

**`graph_builder.py` — assembly.** Combines nodes and edges, and computes
`impact_pct` per node: the share of all entities that transitively depend on
it. That number is what turns "this function is used somewhere" into "changing
this touches 40% of the codebase".

**`renderer.py` — output.** Writes `graph.html` (vis-network inlined, so it
opens offline), `graph_understanding.md` (the full prose report), and
`feedback.md` (a place to record wrong summaries for the next scan).

**`integrator.py` — AI tool wiring.** Writes always-apply rules into
`CLAUDE.md`, `AGENTS.md`, `.cursor/rules/`, and MCP configuration, so an
assistant working in the repository is told to query the graph before reading
files.

## Reading the graph back

Three entry points share one engine, `query.py`'s `GraphIndex`:

| Interface | For | Example |
|---|---|---|
| CLI | Humans | `jarvis-graphify ask "how does auth work?"` |
| MCP | Agents | `find_symbol`, `who_calls`, `impact_of`, `flow_from` |
| Files | Both | `graph.html`, `graph_understanding.md` |

The MCP server (`mcp_server.py`) is the highest-leverage path: an agent calls
`impact_of("validate_token")` and gets a precise answer for a couple of
hundred tokens, rather than reading six files to infer it.

## Configuration resolution

`config.py` and `env.py` implement one chain, used by everything:

```
JARVIS_GRAPHIFY_* env var
  └─► <project>/jarvis-graphify-in/settings.json
        └─► ~/.jarvis-graphify/settings.json
              └─► built-in default (env.py)
```

`env.py` holds every default constant and the `VARIABLES` table that
documents them. A test asserts the table stays complete, so
`jarvis-graphify env` and the docs cannot drift from the code.

Env vars exist specifically so the tool can run with **no settings file at
all** — a container or CI job sets four variables and never writes a
credential to disk.

## Incremental updates

`updater.py` compares file modification times against the previous scan
recorded in `project_meta.json`, re-enriches only what changed, and merges
the result into the existing `graph.json`. On a large project this is the
difference between a full re-scan and a few seconds, which is what makes
running it on every branch practical.

## Modes

| Mode | Who writes the summaries | When to use it |
|---|---|---|
| `custom_intelligence` | Your configured LLM, called directly | Default. Fully automated. |
| `claude` / `cursor` / `codex` | The AI assistant you are already using | No API key, no separate model to run |

AI-assisted modes get structure from a `--no-enrich` scan (zero AI reads),
then hand the assistant batches of nodes to summarise, then `render` to
finalise. They trade automation for not needing a second LLM.

## Where state lives

| Path | Contents | In git? |
|---|---|---|
| `jarvis-graphify-in/settings.json` | Config, may hold an API key | No — gitignored |
| `jarvis-graphify-out/graph.json` | The graph. The one durable artifact | No — gitignored |
| `jarvis-graphify-out/graph.html` | Interactive visualisation | No |
| `jarvis-graphify-out/graph_understanding.md` | Prose report | No |
| `jarvis-graphify-out/project_meta.json` | Project UUID, scan history | No |
| `jarvis-graphify-out/history/<project>_v<N>/` | Per-scan snapshots | No |
| `CLAUDE.md`, `AGENTS.md`, `.cursor/rules/` | Generated AI rules | Usually yes |

Everything under `jarvis-graphify-out/` is derived and reproducible from a
scan. It is gitignored by default partly for size and partly because the
sensitivity report can quote the secrets it found.
