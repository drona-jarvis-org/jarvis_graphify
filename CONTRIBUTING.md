# Contributing to jarvis-graphify

Thanks for considering a contribution. This document covers how to get the
project running locally, what the codebase looks like from the inside, and what
a change needs to carry before it can be merged.

Contributions are accepted under the [MIT License](LICENSE) — by opening a pull
request you agree your work is licensed on those terms.

---

## Table of contents

- [Ground rules](#ground-rules)
- [Getting set up](#getting-set-up)
- [Running the tests](#running-the-tests)
- [Project layout](#project-layout)
- [Making a change](#making-a-change)
  - [Adding a configuration option](#adding-a-configuration-option)
  - [Adding a language to the scanner](#adding-a-language-to-the-scanner)
  - [Adding an LLM backend](#adding-an-llm-backend)
  - [Adding a CLI command](#adding-a-cli-command)
- [Coding conventions](#coding-conventions)
- [Commit and pull request style](#commit-and-pull-request-style)
- [Reporting bugs](#reporting-bugs)
- [Releasing](#releasing-maintainers)

---

## Ground rules

Three things shape most review feedback, so they are worth stating up front.

**No new runtime dependencies without a strong reason.** The tool depends on
`requests` and nothing else; everything else — HTTP, JSON, threading, AST
parsing, the HTML renderer — is standard library. That is deliberate: people
run this inside corporate networks where every new package is a procurement
conversation. A pull request that adds a dependency needs to say why the
standard library cannot do the job.

**Nothing is hardcoded that a user might need to change.** Endpoints, model
names, directory names, timeouts and concurrency all resolve through
[`env.py`](jarvis_graphify/jarvis_graphify/env.py). See
[adding a configuration option](#adding-a-configuration-option).

**A scan must never die on a recoverable error.** Scans take minutes and cost
tokens. A malformed config value, an unreachable registry or one bad source
file degrades to a default and a warning — it does not raise. Fail loudly only
where continuing would produce a silently wrong result, such as a
`JARVIS_GRAPHIFY_SETTINGS` path that does not exist.

## Getting set up

Requires Python 3.9 or newer.

```bash
git clone https://github.com/drona-jarvis-org/jarvis_graphify.git
cd jarvis_graphify/jarvis_graphify
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

That gives you an editable install, so `jarvis-graphify` on your PATH runs the
code in your working tree.

To do anything beyond `--no-enrich`, you need an LLM backend. The cheapest
local setup is Ollama:

```bash
ollama pull qwen3:4b
jarvis-graphify configure --mode ollama --url http://127.0.0.1:11434 --model_name qwen3:4b
```

Or point at anything OpenAI-compatible without writing a config file at all:

```bash
export JARVIS_GRAPHIFY_BACKEND=litellm
export JARVIS_GRAPHIFY_URL=https://your-endpoint/v1
export JARVIS_GRAPHIFY_API_KEY=sk-...
```

## Running the tests

```bash
cd jarvis_graphify          # the directory containing pyproject.toml
python -m pytest            # whole suite, ~0.1s
python -m pytest -q -k env  # a subset
ruff check .                # lint
```

The suite is offline and hermetic — it makes no network calls and writes only
to `tmp_path`. It also strips every `JARVIS_GRAPHIFY_*` variable from the
environment before each test, so your own shell config cannot change a result.
Keep both properties: a test that needs the network belongs behind a marker,
and a test that depends on ambient environment will fail for someone else.

CI runs the suite on Linux, macOS and Windows against Python 3.9 through 3.13.

## Project layout

```
jarvis_graphify/                  repo root
├── jarvis_graphify/              the Python package (pyproject.toml lives here)
│   ├── jarvis_graphify/          source
│   └── tests/                    pytest suite
├── docs/                         configuration, architecture, distribution
├── homebrew_jarvis_graphify/     Homebrew tap formula
├── release/                      wheel build scripts
├── install.sh                    end-user installer — macOS / Linux
└── install.ps1                   end-user installer — Windows
```

The two installers sit at the repo root on purpose: they are fetched by raw
URL in the one-line install command, and a short path makes that command
readable.

Inside the package, the scan pipeline runs in this order:

| Module | Responsibility |
|---|---|
| `__main__.py` | CLI: argument parsing and command dispatch |
| `config.py` | Resolves settings.json across project/global scope |
| `env.py` | `JARVIS_GRAPHIFY_*` variables — the top config layer |
| `scanner.py` | Extracts functions, classes, methods and imports from source |
| `sensitive.py` | Flags hardcoded secrets, PII and credentials |
| `enricher.py` | Per-node LLM summaries (WHAT/WHY/IMPACT/EXTEND/DECAY) |
| `cli_enricher.py` | Same, but driven by an AI assistant instead of an API |
| `lib_intel.py` | PyPI / npm / OSV lookups for dependency nodes |
| `embeddings.py` | Vectors for semantic search |
| `graph_builder.py` | Assembles nodes and edges into `graph.json` |
| `renderer.py` | Writes `graph.html`, `graph_understanding.md` |
| `integrator.py` | Writes CLAUDE.md / AGENTS.md / MCP rule files |
| `query.py` | `GraphIndex` — the shared query engine |
| `mcp_server.py` | Exposes the graph to agents as MCP tools |

[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) goes into how the pieces fit.

## Making a change

### Adding a configuration option

This is the most common contribution, and it has a fixed shape. Everything
lives in `env.py` so that one file answers "what can I configure?".

1. Add a default constant to `env.py` if the value needs one.
2. Add a named accessor (`def my_option() -> str`) next to the others — call
   sites should read as intent, not as string lookups.
3. Add a row to the `VARIABLES` table at the bottom of `env.py`. This feeds
   `jarvis-graphify env` and the documentation; forgetting it means the option
   is undiscoverable.
4. If it belongs in `settings.json` too, layer it in `config.py` so that
   env wins over project, project wins over global, global wins over default.
5. Add a precedence test to `tests/test_config_precedence.py`.
6. Document it in [`docs/CONFIGURATION.md`](docs/CONFIGURATION.md).

A test asserts that every entry in `VARIABLES` uses the `JARVIS_GRAPHIFY_`
prefix and appears in `jarvis-graphify env`, so step 3 is enforced.

### Adding a language to the scanner

`scanner.py` detects entities per file extension. A new language needs an
extraction function returning the same node shape the existing ones produce,
plus an entry in the extension dispatch table. Python uses the `ast` module;
other languages use conservative regex extraction — precision over recall,
since a false node costs tokens on every scan thereafter.

Add the ecosystem to `_ECOSYSTEM_BY_EXT` in `lib_intel.py` if its packages are
resolvable on OSV.

### Adding an LLM backend

Add a `_call_<name>(cfg, prompt, system)` function to `llm.py` returning the
response text, and register it in `call_llm`'s dispatch. Then:

- add the backend to `BACKENDS` in `configure.py` and to the settings template
  in `config.py`;
- add its URL key to `_URL_KEY` in `env.py` if it does not use `base_url`;
- raise `RuntimeError` with an actionable message on failure — the user should
  learn what to change, not just that something returned 404.

### Adding a CLI command

Register a subparser in `__main__.py`, add the name to the `_SUBCOMMANDS` set
(it is what lets bare `jarvis-graphify .` default to `scan`), and dispatch to a
`_cmd_<name>(args) -> int` function returning an exit code.

## Coding conventions

- `from __future__ import annotations` at the top of every module; the project
  supports Python 3.9, so `X | Y` annotations need it.
- Type hints on public functions. The codebase is not strictly typed and does
  not run mypy, but signatures should be honest.
- Comments explain *why*, not *what*. The existing code is heavily commented in
  exactly this style — explaining the failure mode a piece of defensive code
  exists to prevent. Match it. A comment restating the line below it will be
  flagged in review; one explaining a non-obvious constraint will not.
- Docstrings on every module and public function, opening with a one-line
  summary. `CONTRIBUTING.md` and `docs/ARCHITECTURE.md` are generated by hand
  from these, so keep the first line meaningful.
- Line length 110 (`ruff` enforces the rest; `E501` is off because prompt
  strings read worse wrapped).
- User-facing errors name the fix: `"Pull it first: ollama pull qwen3:4b"`
  beats `"model not found"`.

## Commit and pull request style

Commit subjects are lowercase, imperative, and scoped where it helps:

```
config: let env vars override settings.json
scanner: handle Kotlin companion objects
docs: document JARVIS_GRAPHIFY_OFFLINE
```

A pull request should say what changed and why, and note anything a reviewer
would otherwise have to discover — a behaviour change, a new default, a
dependency. If it changes behaviour, update `CHANGELOG.md` under
`## [Unreleased]`.

Before pushing:

```bash
python -m pytest && ruff check .
```

## Reporting bugs

Open an issue with the output of `jarvis-graphify --version`, your OS and
Python version, the command you ran, and what happened instead. For scan
problems, `--verbose` output is usually what identifies the cause.

Redact before pasting: `jarvis-graphify env` prints variable *names* and
defaults, never values, but your own settings.json may contain an API key.

**Do not open a public issue for a security vulnerability** — see
[SECURITY.md](SECURITY.md).

## Releasing (maintainers)

1. Update `CHANGELOG.md`: move `[Unreleased]` entries under the new version.
2. Bump the version in `jarvis_graphify/pyproject.toml` **and**
   `jarvis_graphify/jarvis_graphify/__init__.py` — they must match.
3. Tag `vX.Y.Z` and push the tag. `.github/workflows/release.yml` builds the
   macOS, Linux and Windows binaries plus the wheel, and publishes them as a
   release on this repository. The notes are assembled from the tag and this
   repo's `CHANGELOG.md` section for that version — there is nothing
   version-specific to edit in the workflow.

   The publish job authenticates with the built-in `GITHUB_TOKEN`; no secret
   needs rotating. `gh release create` is idempotent, so a failed job can be
   re-run on the same tag.
4. Update `homebrew_jarvis_graphify/Formula/jarvis_graphify.rb` with the new
   version and the `sha256` of the published artifacts. Do this *after* the
   release exists — the formula pins real checksums, so bumping it early
   breaks `brew install` for everyone.

   ```bash
   gh release download vX.Y.Z --pattern 'jarvis-graphify-macos-arm64' --dir /tmp
   gh release download vX.Y.Z --pattern '*.whl' --dir /tmp
   shasum -a 256 /tmp/jarvis-graphify-macos-arm64 /tmp/*.whl
   ```

Nothing else needs touching. `install.sh` follows the
`releases/latest/download/` redirect and `install.ps1` asks the GitHub API for
the latest tag, so neither script carries a version to bump.

[`docs/DISTRIBUTION.md`](docs/DISTRIBUTION.md) covers the whole packaging story
— what each artifact is, how to build every one of them by hand, and how to
ship a fork under your own name.
