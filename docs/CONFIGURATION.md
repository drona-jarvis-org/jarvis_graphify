# Configuration reference

Every tunable in jarvis-graphify resolves through the same four layers.
Highest priority wins:

```
1. JARVIS_GRAPHIFY_* environment variable
2. <project>/jarvis-graphify-in/settings.json     ← project scope
3. ~/.jarvis-graphify/settings.json               ← machine scope
4. built-in default
```

Nothing is hardcoded above that chain. If you find a value you cannot change,
that is a bug — please [open an issue](https://github.com/drona-jarvis-org/jarvis_graphify/issues).

To see the whole surface from the terminal, including which variables are set
in your current shell:

```bash
jarvis-graphify env
```

---

## Contents

- [Quick recipes](#quick-recipes)
- [Environment variables](#environment-variables)
- [settings.json](#settingsjson)
- [Backends](#backends)
- [Exclusions](#exclusions)
- [Precedence in practice](#precedence-in-practice)

---

## Quick recipes

**Run in CI with no config file and no secret on disk**

```bash
export JARVIS_GRAPHIFY_BACKEND=litellm
export JARVIS_GRAPHIFY_URL=https://api.openai.com/v1
export JARVIS_GRAPHIFY_API_KEY="$OPENAI_API_KEY"
export JARVIS_GRAPHIFY_MODEL=gpt-4o-mini
jarvis-graphify . --no-integrate
```

**Air-gapped / fully offline structural scan** — no LLM, no registries, no
outbound traffic at all:

```bash
JARVIS_GRAPHIFY_OFFLINE=true jarvis-graphify . --no-enrich --no-embedding
```

**Behind a corporate proxy with an internal mirror**

```bash
export JARVIS_GRAPHIFY_PYPI_URL=https://nexus.corp.internal/repository/pypi
export JARVIS_GRAPHIFY_NPM_URL=https://nexus.corp.internal/repository/npm
export JARVIS_GRAPHIFY_SSL_VERIFY=false     # self-signed inspection certificate
```

**Temporarily override one value** without touching the committed config:

```bash
JARVIS_GRAPHIFY_CONCURRENCY=2 jarvis-graphify .   # go easy on a rate-limited endpoint
```

**Keep config outside the repository being scanned**

```bash
JARVIS_GRAPHIFY_SETTINGS=/run/secrets/graphify.json jarvis-graphify /src
```

---

## Environment variables

### LLM backend

| Variable | Sets | Default |
|---|---|---|
| `JARVIS_GRAPHIFY_BACKEND` | Backend: `ollama`, `litellm`, `jarvis_server`, `bedrock` | from settings.json |
| `JARVIS_GRAPHIFY_URL` | Endpoint for the active backend | per backend |
| `JARVIS_GRAPHIFY_API_KEY` | API key / bearer token | *(none)* |
| `JARVIS_GRAPHIFY_MODEL` | Model name (`model_id` on bedrock) | per backend |
| `JARVIS_GRAPHIFY_TIMEOUT` | Seconds per LLM request | `60` |
| `JARVIS_GRAPHIFY_SSL_VERIFY` | Verify TLS certificates | `true` |
| `JARVIS_GRAPHIFY_AWS_REGION` | AWS region, bedrock only | `us-east-1` |

`JARVIS_GRAPHIFY_URL` is written to the key the active backend expects —
`url` for `jarvis_server`, `base_url` for the OpenAI-compatible backends — so
you never have to know which. Likewise `JARVIS_GRAPHIFY_MODEL` becomes
`model_id` when the backend is bedrock.

Setting `JARVIS_GRAPHIFY_BACKEND` switches backend *and* directs the
url/key/model variables at the new backend's block, leaving the one in your
settings file untouched. That makes a one-command switch safe:

```bash
# settings.json says ollama; this run uses a hosted endpoint instead
JARVIS_GRAPHIFY_BACKEND=litellm \
JARVIS_GRAPHIFY_URL=https://api.example.com/v1 \
JARVIS_GRAPHIFY_API_KEY=sk-... \
  jarvis-graphify .
```

### Scanning

| Variable | Sets | Default |
|---|---|---|
| `JARVIS_GRAPHIFY_MODE` | `custom_intelligence`, `claude`, `cursor`, `codex` | `custom_intelligence` |
| `JARVIS_GRAPHIFY_CONCURRENCY` | Nodes/libraries processed in parallel | `10` |
| `JARVIS_GRAPHIFY_CLI_BATCH` | Nodes per batch in AI-assisted modes | `8` |

Concurrency is the main performance lever and the main way to get rate
limited. Raise it against a local Ollama; lower it against a metered API.
Values below 1 are floored at 1, and a non-numeric value falls back to the
default rather than aborting the scan.

### Paths

| Variable | Sets | Default |
|---|---|---|
| `JARVIS_GRAPHIFY_OUT_DIR` | Directory name for generated graphs | `jarvis-graphify-out` |
| `JARVIS_GRAPHIFY_IN_DIR` | Directory name holding settings.json | `jarvis-graphify-in` |
| `JARVIS_GRAPHIFY_SETTINGS` | Explicit settings.json path | *(upward search)* |

`JARVIS_GRAPHIFY_SETTINGS` skips the directory search entirely. If the path
does not exist the run **fails** rather than falling back — a silent fallback
would send your code to whichever backend happened to be configured
elsewhere.

### Embeddings

Semantic search is configured independently of the chat model, because
embeddings commonly run on a local Ollama even when chat goes to a hosted API.

| Variable | Sets | Default |
|---|---|---|
| `JARVIS_GRAPHIFY_EMBEDDING_PROVIDER` | Embedding provider | `ollama` |
| `JARVIS_GRAPHIFY_EMBEDDING_MODEL` | Embedding model | `nomic-embed-text` |
| `JARVIS_GRAPHIFY_EMBEDDING_URL` | Embedding endpoint | `http://127.0.0.1:11434` |
| `JARVIS_GRAPHIFY_EMBEDDING_API_KEY` | Embedding API key | *(none)* |

### Registries and network

| Variable | Sets | Default |
|---|---|---|
| `JARVIS_GRAPHIFY_PYPI_URL` | PyPI JSON API base | `https://pypi.org/pypi` |
| `JARVIS_GRAPHIFY_NPM_URL` | npm registry base | `https://registry.npmjs.org` |
| `JARVIS_GRAPHIFY_OSV_URL` | OSV query endpoint | `https://api.osv.dev/v1/query` |
| `JARVIS_GRAPHIFY_REGISTRY_TIMEOUT` | Seconds per registry request | `6` |
| `JARVIS_GRAPHIFY_OFFLINE` | Skip all registry lookups | `false` |

Only package *names* are sent to these endpoints — never source code. See
[SECURITY.md](../SECURITY.md) for the full data-flow description.

### Value formats

Booleans accept `1`, `true`, `yes`, `on` and `0`, `false`, `no`, `off`, case
insensitively. An unrecognised value is ignored and the layer below applies —
a typo in a CI variable should not abort a scan that costs money.

An empty or whitespace-only variable counts as **unset**, so an unpopulated
variable in a CI matrix falls through to your config file rather than
blanking it.

---

## settings.json

Created by `jarvis-graphify configure`, in the project
(`jarvis-graphify-in/settings.json`) or machine-wide
(`~/.jarvis-graphify/settings.json`, via `--global`).

```jsonc
{
  "mode": "custom_intelligence",

  "scan": {
    "concurrency": 10
  },

  "exclude": {
    "libraries": ["os", "sys", "re", "json", "typing"],
    "methods": ["__init__", "__repr__"],
    "enrich_files": [],
    "sensitivity_files": ["tests/**", "**/fixtures/**"]
  },

  "llm": {
    "backend": "ollama",

    "ollama": {
      "base_url": "http://127.0.0.1:11434",
      "model": "qwen3:4b",
      "timeout": 60,
      "ssl_verify": true
    },

    "litellm": {
      "base_url": "https://your-endpoint/v1",
      "model": "gpt-4o",
      "api_key": "",
      "api_key_env": "LITELLM_API_KEY",
      "timeout": 60,
      "ssl_verify": true
    },

    "jarvis_server": {
      "url": "https://jarvis.example.com",
      "api_key": "",
      "model": "",
      "ssl_verify": true
    },

    "bedrock": {
      "region": "us-east-1",
      "model_id": "anthropic.claude-3-5-haiku-20241022-v1:0"
    },

    "embeddings": {
      "provider": "ollama",
      "model": "nomic-embed-text",
      "url": "http://127.0.0.1:11434"
    }
  }
}
```

Only the block matching your chosen `backend` needs filling in.

> **Credentials.** `api_key` in this file is stored in plaintext. In CI and
> containers prefer `JARVIS_GRAPHIFY_API_KEY`, or `api_key_env` to name a
> variable the key is read from. `jarvis-graphify-in/` is gitignored by
> default — check that it still is before committing.

---

## Backends

| Backend | Use when | Needs |
|---|---|---|
| `ollama` | You want everything local and free; nothing leaves the machine | Ollama running, a pulled model |
| `litellm` | Any OpenAI-compatible API: LiteLLM proxy, vLLM, OpenRouter, Azure OpenAI, Groq, Together | `base_url`, `api_key`, `model` |
| `jarvis_server` | You run a Jarvis server that fronts the model | `url`, `api_key` |
| `bedrock` | You are on AWS and want managed models | region, `model_id`, AWS credentials |

Bedrock credentials resolve in the usual AWS order: explicit keys in
settings, then `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` /
`AWS_SESSION_TOKEN`, then `~/.aws/credentials`, then an attached IAM role.

### Picking a model

Enrichment asks for structured sections per node, so instruction-following
matters more than raw size. `qwen3:4b` is a good local default; anything in
the GPT-4o-mini / Claude Haiku class is comfortable hosted. Very small models
(under ~3B) tend to drop sections, which shows up as sparse summaries rather
than as an error.

---

## Exclusions

The `exclude` block controls what gets LLM summaries and what gets scanned
for secrets.

| Key | Effect |
|---|---|
| `libraries` | Standard-library and other imports not worth a summary |
| `methods` | Dunder and boilerplate methods to skip |
| `enrich_files` | Glob patterns to skip during enrichment |
| `sensitivity_files` | Glob patterns to skip during secret scanning |

Docs and lockfiles (`README*`, `CHANGELOG*`, `LICENSE*`, `docs/**`, `*.md`,
`package-lock.json`, `poetry.lock`, …) are always skipped for enrichment, so
there is no need to list them.

`sensitivity_files` is for suppressing known false positives — test fixtures
with dummy keys, generated configs. Be conservative: a pattern that is too
broad hides real findings.

---

## Precedence in practice

Given a project settings file that says:

```json
{ "llm": { "backend": "ollama", "ollama": { "model": "qwen3:4b" } },
  "scan": { "concurrency": 20 } }
```

| Command | Backend | Model | Concurrency |
|---|---|---|---|
| `jarvis-graphify .` | ollama | qwen3:4b | 20 |
| `JARVIS_GRAPHIFY_CONCURRENCY=4 jarvis-graphify .` | ollama | qwen3:4b | 4 |
| `JARVIS_GRAPHIFY_MODEL=llama3 jarvis-graphify .` | ollama | llama3 | 20 |
| `JARVIS_GRAPHIFY_BACKEND=litellm JARVIS_GRAPHIFY_URL=… jarvis-graphify .` | litellm | *litellm block* | 20 |

In the last row the `ollama` block is left exactly as it is — switching
backend does not rewrite your local configuration, it just stops using it for
that run.
