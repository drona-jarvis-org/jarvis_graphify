# Changelog

All notable changes to this project are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

> **Note on older entries.** Before 1.3.0 the changelog lived in the README,
> where three successive feature drops were all labelled `v1.2.0`. They are
> consolidated below under 1.2.0 rather than renumbered after the fact, since
> the published artifacts carry that version.

## [1.5.0] — 2026-12-22

Two scanner fixes, both found by pointing the tool at its own repository.
Together they take a scan of this project from **over four minutes and
unfinished** to **4.5 seconds**, and from 647 nodes to 319 — the nodes that
went away being minifier symbols out of a vendored bundle.

If you installed 1.4.0, you have neither fix: both landed after it was cut.

### Added

- A screenshot of the viewer in `README.md`, generated from a scan of this
  repository itself.

### Fixed

- **Minified bundles no longer become graph nodes.** Vendored assets such as
  `vis-network.min.js` were run through entity extraction like hand-written
  source. That single file produced **347 of the 647 nodes** in a scan of this
  repository — 54% of the graph, every node a meaningless single-letter
  symbol, and every one sent to the LLM to be summarised. Bundles are now
  detected by name (`.min.js`, `.bundle.js`, …) and by shape, so a renamed
  bundle is caught too. They are still scanned for secrets, because a bundler
  can inline an API key; they just contribute no code entities. Scanning this
  repository now yields 319 nodes instead of 647, and the bundle contributes
  none of them.
- **Scans no longer walk virtual environments.** `scan_directory` filtered
  ignored directories *after* listing the whole tree, so a repo with a venv in
  it still paid to walk every installed package. Scanning this repository took
  over four minutes and had not finished; it now takes under ten seconds.
  Ignored directories are pruned before descent, and a virtual environment is
  recognised by its `pyvenv.cfg` rather than by name — the name list did not
  have `.build-venv`, which this project's own build script creates. The
  ignore list also gained the common build, cache and dependency directories
  (`target`, `.next`, `vendor`, `.ruff_cache`, `site-packages`, and others).
  Node output is unchanged: verified identical on a clean checkout.

### Changed

- The release workflow moved off the Node 20 action versions GitHub had begun
  warning about on every run (`checkout` v4→v7, `setup-python` v5→v7,
  `upload-artifact` v4→v7, `download-artifact` v4→v8).

## [1.4.0] — 2026-12-20

Distribution is now served from this repository alone. Releases used to be
published to a separate `jarvis-graphify-releases` repo, which existed only so
a private code repo could hand out public binaries — a reason that disappeared
when this repository went public.

### Fixed

- **The Windows installer served v1.2.0 for the whole life of v1.3.0.**
  `install.ps1` carried a hardcoded `$Version`, so the one-line install
  command kept fetching whichever wheel had last been pinned by hand. It now
  asks the GitHub API for the latest release, and takes `-Version` to pin one
  deliberately.
- **Linux arm64 downloads 404'd.** `install.sh` has always mapped `aarch64` to
  a `jarvis-graphify-linux-arm64` asset, but no build job produced it. The
  release matrix now builds it on a GitHub-hosted arm64 runner.

### Changed

- **Releases, binaries and installers all live here.** `install.sh` and
  `install.ps1` moved to the repository root, so the one-line install command
  fetches them by a short raw URL. The Homebrew formula and the release
  workflow point at this repository's releases.
- **No release secret to maintain.** The publish job authenticates with the
  built-in `GITHUB_TOKEN` instead of a hand-made cross-repo PAT. The old token
  expired silently and failed the publish job with a bare `HTTP 401` while all
  three build jobs went green — a failure mode that cost a release.
- The Linux x86_64 binary is pinned to an Ubuntu 22.04 runner, documenting the
  glibc floor rather than letting `ubuntu-latest` raise it without notice.

### Added

- **[docs/DISTRIBUTION.md](docs/DISTRIBUTION.md)** — what each release artifact
  is and who it is for, how to build every one of them by hand, what the
  installers actually do, how to cut a release, how to ship a fork under your
  own name, how to install on an air-gapped machine, and the platform support
  matrix including the unsigned-binary caveats on macOS and Windows.
- A Linux arm64 standalone binary in every release.

### Removed

- `release/README.md` — a second copy of the main README that had already
  drifted a full version behind. The main `README.md` is now the only one.

## [1.3.0] — 2026-12-20

The open-source release. No breaking changes: every existing `settings.json`
keeps working exactly as before, and every default is unchanged.

### Added

- **Environment-variable configuration.** Every tunable can now be set through
  a `JARVIS_GRAPHIFY_*` variable, resolved above `settings.json`. The full
  precedence chain is env var → project settings → global settings → built-in
  default. See [docs/CONFIGURATION.md](docs/CONFIGURATION.md).
- **Runs with no config file at all.** Setting `JARVIS_GRAPHIFY_BACKEND` plus
  the matching url/key/model is enough for a complete scan, so containers and
  CI jobs no longer have to write credentials to disk before running.
- **`jarvis-graphify env`** — prints every variable, what it sets, its default,
  and which are currently set in your shell.
- **`JARVIS_GRAPHIFY_SETTINGS`** — point at a settings.json anywhere on disk,
  bypassing the upward directory search. A missing file here is a hard error
  rather than a silent fallback, because falling through would run the scan
  against the wrong backend.
- **Private registry mirrors.** `JARVIS_GRAPHIFY_PYPI_URL`, `_NPM_URL` and
  `_OSV_URL` redirect dependency lookups at an internal mirror.
- **`JARVIS_GRAPHIFY_OFFLINE`** — switches off every outbound registry and
  vulnerability lookup. Previously only the `--offline` flag could do this,
  which meant air-gapped runs burned the full timeout on each call.
- **`JARVIS_GRAPHIFY_OUT_DIR` / `_IN_DIR`** — the output and settings
  directory names are no longer fixed strings.
- **Test suite.** 31 tests covering config precedence, typed env readers,
  backend-specific key mapping and the offline short-circuit. Hermetic: no
  network, and inherited `JARVIS_GRAPHIFY_*` variables are stripped per test.
- **CI** on Linux, macOS and Windows across Python 3.9–3.13, plus `ruff`.
- Open-source project documentation: `CONTRIBUTING.md`, `SECURITY.md`,
  `CODE_OF_CONDUCT.md`, `docs/CONFIGURATION.md`, `docs/ARCHITECTURE.md`,
  issue and pull-request templates.

### Changed

- **Packaging metadata now lives only in `pyproject.toml`.** `setup.py` has
  been removed; it duplicated the metadata and had drifted — a different
  author, a different repository URL and a different `package-data` list than
  `pyproject.toml` declared.
- `LICENSE` names a real copyright holder and is byte-identical to the copy
  shipped inside the package. The two previously disagreed on both the year
  and the holder.
- The default constants for concurrency, timeouts, embedding model and the
  output directory are defined once in `env.py` instead of being repeated
  across five modules.
- Declared `requires-python = ">=3.9"` is now verified by CI rather than
  asserted.

### Fixed

- **`jarvis-graphify --help` crashed on Windows.** The help text contains `→`,
  which a cp1252 console cannot encode, so the command died with a
  `UnicodeEncodeError` before printing anything. stdout and stderr are now
  reconfigured to UTF-8 at startup, with `errors="replace"` so a console that
  genuinely cannot render a glyph degrades instead of failing.
- `jarvis-graphify-out` was hardcoded in three modules, so overriding it in
  one place left the others writing to the old location.
- A non-numeric `concurrency` in `settings.json` could propagate into
  `ThreadPoolExecutor` and fail with a traceback pointing at the pool rather
  than at the config. Invalid values now fall back to the default, and the
  value is floored at 1.

## [1.2.0] — 2026

### Added — parallel scanning

- LLM enrichment, library intelligence (PyPI/npm/OSV.dev) and embeddings all
  run concurrently; roughly 10× faster enrichment at the default concurrency
  of 10.
- `--no-embedding` on `scan` / `update` / `render` to skip the semantic index.

### Changed

- Default per-request LLM timeout lowered from 300s to 60s.
- Retry backoff tightened (2s/4s rather than 3s/6s; +5s rather than +10s on a
  429).

### Added — graph intelligence

- Call-graph extraction from the Python AST: `calls` edges across files.
- Entry → exit flow detection, with a Flow tab that walks it step by step.
- Project-structure hierarchy as first-class nodes: project → package → file →
  entity, with a structure tree in the HTML and an ASCII tree in the report.
- Per-node connections in both directions, each with a stated reason.
- Measured blast radius: `impact_pct`, the share of entities that transitively
  depend on a node.
- Live library intelligence: latest version, release date, age, and OSV
  vulnerabilities with the exact fixed-in version.
- Uniform `sections` (WHAT / WHY / IMPACT / VULNERABILITIES / EXTEND / DECAY)
  on every node including folders and the project itself.

### Added — modes, MCP and search

- Four setup modes: `custom_intelligence`, `claude`, `cursor`, `codex`.
- Guided `jarvis-graphify configure`, also run at install time, and fully
  scriptable for non-interactive use.
- `serve-mcp` exposing the graph to agents as structured MCP tools.
- `ask` and `find` — answer questions and locate symbols from the graph alone,
  without reading source.
- `assess` and `draft` — plan drift-check and grounded code generation.
- Semantic index `graph_embeddings.json`, built at scan time when the backend
  exposes an embeddings endpoint.

### Added — operations

- Versioned scans: each scan tags `<project>_v<N>` and snapshots to
  `jarvis-graphify-out/history/`.
- `project_meta.json` with a stable project UUID and per-scan metadata.
- `server-config` to push scan metadata and outputs to a Jarvis server.
- `render` to rebuild html/md/feedback from an existing `graph.json`.
- Auto-injection of always-apply rules into Cursor, Claude Code and Codex at
  the end of every scan.
- Secret scanning extended to all file types; `.env` files are always flagged
  as sensitive by nature, whether or not a pattern matches.

## [1.1.0]

- Incremental `update` — re-enriches only new or modified files.
- Exclusion rules for libraries, methods and files.

## [1.0.0]

- Initial release: multi-language scanning, LLM-enriched per-node summaries,
  interactive `graph.html`, and `graph_understanding.md`.

[Unreleased]: https://github.com/drona-jarvis-org/jarvis_graphify/compare/v1.5.0...HEAD
[1.5.0]: https://github.com/drona-jarvis-org/jarvis_graphify/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/drona-jarvis-org/jarvis_graphify/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/drona-jarvis-org/jarvis_graphify/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/drona-jarvis-org/jarvis_graphify/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/drona-jarvis-org/jarvis_graphify/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/drona-jarvis-org/jarvis_graphify/releases/tag/v1.0.0
