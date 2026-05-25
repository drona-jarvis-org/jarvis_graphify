"""Deep-integrate jarvis-graphify outputs into Cursor, Claude Code, and Codex."""
from __future__ import annotations
import json
from pathlib import Path

# Where jarvis-graphify writes its outputs
_OUT_DIR  = "jarvis-graphify-out"
_GRAPH_MD = "graph_understanding.md"
_GRAPH_JSON = "graph.json"


def _graph_paths(project_root: Path) -> tuple[Path, Path]:
    out = project_root / _OUT_DIR
    return out / _GRAPH_MD, out / _GRAPH_JSON


def _read_graph_summary(json_path: Path) -> dict:
    """Read key stats from graph.json for inclusion in rules."""
    if not json_path.exists():
        return {}
    try:
        g = json.loads(json_path.read_text(encoding="utf-8"))
        return {
            "nodes": len(g.get("nodes", [])),
            "edges": len(g.get("edges", [])),
            "entry_points": [ep.get("label", ep.get("id", "")) for ep in g.get("entry_points", [])],
            "sensitive_files": [sf.get("file", sf.get("id", "")) for sf in g.get("sensitive_files", [])],
        }
    except Exception:
        return {}


# ── Cursor ────────────────────────────────────────────────────────────────────

_CURSOR_RULE = """\
---
description: jarvis-graphify project knowledge graph — always apply for project understanding
alwaysApply: true
---

# Project Knowledge Graph (jarvis-graphify)

This project has been analysed by **jarvis-graphify**. The following files contain
pre-computed, LLM-generated understanding of the entire codebase. **Always consult
these before reading raw source files** — they save tokens and provide richer context.

## Outputs (regenerate with: `jarvis-graphify .`)

| File | Contents |
|------|----------|
| `{out_dir}/graph_understanding.md` | Full text report: every file, class, function, method and library with WHAT/WHY/IMPACT summaries |
| `{out_dir}/graph.json` | Structured node graph with summaries, entry points, edges, traversal paths, sensitive files |
| `{out_dir}/graph.html` | Interactive visual graph (open in browser) |

## How to use this knowledge

### For project-level questions
Read `{out_dir}/graph_understanding.md` — it contains a prose summary of every
entity in the codebase. Use it as your primary context instead of grepping source.

### For specific function / class / file questions
Check `{out_dir}/graph.json` — each node has:
- `summary` — LLM-generated WHAT/WHY/IMPACT/EXTEND
- `kind` — file | class | function | method | import
- `file` + `line` — exact location
- `is_entry_point` — true for main/routes/CLI
- `sensitive_meta` — present if file contains hardcoded secrets or PII

### Token optimisation strategy
1. **First** check graph_understanding.md for the answer (pre-summarised, low token cost)
2. **Then** look up the specific node in graph.json for structured detail
3. **Only then** read the raw source file if you need implementation specifics
4. For library/dependency questions, use the DECAY + VULNERABILITIES fields in graph.json

### Entry points (system boundaries)
{entry_points_block}

### Sensitive files (handle with care)
{sensitive_block}

### Graph stats
- **{n_nodes} nodes** · **{n_edges} edges**
- Regenerate after code changes: `jarvis-graphify .`
"""


def integrate_cursor(project_root: Path) -> Path:
    """Create .cursor/rules/jarvis-graphify.mdc"""
    md_path, json_path = _graph_paths(project_root)
    stats = _read_graph_summary(json_path)

    eps = stats.get("entry_points", [])
    sf  = stats.get("sensitive_files", [])
    entry_block = "\n".join(f"- `{e}`" for e in eps) if eps else "_None detected yet — run `jarvis-graphify .` first_"
    sens_block  = "\n".join(f"- `{f}`" for f in sf)  if sf  else "_None detected_"

    rule_dir = project_root / ".cursor" / "rules"
    rule_dir.mkdir(parents=True, exist_ok=True)
    rule_path = rule_dir / "jarvis-graphify.mdc"

    rule_path.write_text(
        _CURSOR_RULE.format(
            out_dir=_OUT_DIR,
            n_nodes=stats.get("nodes", "?"),
            n_edges=stats.get("edges", "?"),
            entry_points_block=entry_block,
            sensitive_block=sens_block,
        ),
        encoding="utf-8",
    )
    return rule_path


# ── Claude Code ───────────────────────────────────────────────────────────────

_CLAUDE_SECTION_MARKER = "<!-- jarvis-graphify:start -->"
_CLAUDE_SECTION_END    = "<!-- jarvis-graphify:end -->"

_CLAUDE_SECTION = """\
<!-- jarvis-graphify:start -->
## Project Knowledge Graph (jarvis-graphify)

This project has been analysed by **jarvis-graphify**. Pre-computed LLM summaries
for every file, class, function, method, and library are available in:

- `{out_dir}/graph_understanding.md` — full prose report (primary reference)
- `{out_dir}/graph.json` — structured nodes, edges, entry points, sensitive files

### Rules for using the graph

1. **Project questions** → read `{out_dir}/graph_understanding.md` first
2. **Node-level detail** → look up in `{out_dir}/graph.json` by `id` or `label`
3. **Raw source** → only when you need implementation specifics not covered above
4. **Library questions** → check node `summary` for WHAT/WHY/IMPACT/DECAY/VULNERABILITIES

### Token optimisation
The graph is a compressed representation of the whole codebase. Using it as context
instead of reading source files reduces token usage significantly for project-wide queries.
Each node in `graph.json` has `summary`, `kind`, `file`, `line`, `is_entry_point`, `sensitive_meta`.

### Entry points
{entry_points_block}

### Sensitive files (treat with extra care)
{sensitive_block}

### Stats: {n_nodes} nodes · {n_edges} edges
Regenerate: `jarvis-graphify .` — always regenerate after significant code changes.
<!-- jarvis-graphify:end -->
"""


def integrate_claude(project_root: Path) -> Path:
    """Append/update jarvis-graphify section in CLAUDE.md"""
    md_path, json_path = _graph_paths(project_root)
    stats = _read_graph_summary(json_path)

    eps = stats.get("entry_points", [])
    sf  = stats.get("sensitive_files", [])
    entry_block = "\n".join(f"- `{e}`" for e in eps) if eps else "_None detected yet — run `jarvis-graphify .` first_"
    sens_block  = "\n".join(f"- `{f}`" for f in sf)  if sf  else "_None detected_"

    section = _CLAUDE_SECTION.format(
        out_dir=_OUT_DIR,
        n_nodes=stats.get("nodes", "?"),
        n_edges=stats.get("edges", "?"),
        entry_points_block=entry_block,
        sensitive_block=sens_block,
    )

    claude_md = project_root / "CLAUDE.md"
    if claude_md.exists():
        content = claude_md.read_text(encoding="utf-8")
        # Replace existing section if present
        if _CLAUDE_SECTION_MARKER in content:
            start = content.index(_CLAUDE_SECTION_MARKER)
            end   = content.index(_CLAUDE_SECTION_END) + len(_CLAUDE_SECTION_END)
            content = content[:start] + section.strip() + content[end:]
        else:
            content = content.rstrip() + "\n\n" + section
    else:
        content = (
            "# Project\n\n"
            "_Add your project-level instructions for Claude Code here._\n\n"
            + section
        )

    claude_md.write_text(content, encoding="utf-8")
    return claude_md


# ── Codex / OpenAI Agents ─────────────────────────────────────────────────────

_CODEX_SECTION_MARKER = "<!-- jarvis-graphify:start -->"
_CODEX_SECTION_END    = "<!-- jarvis-graphify:end -->"

_CODEX_SECTION = """\
<!-- jarvis-graphify:start -->
## Project Knowledge Graph (jarvis-graphify)

Pre-computed LLM summaries for every entity in this codebase:

- `{out_dir}/graph_understanding.md` — full report (files, classes, functions, libraries)
- `{out_dir}/graph.json` — structured graph (nodes, edges, entry_points, sensitive_files)

### Usage instructions

- For project questions: read `{out_dir}/graph_understanding.md` as primary context
- For node detail: query `{out_dir}/graph.json` by `id` or `label`
- For library questions: check node `summary.DECAY` and `summary.VULNERABILITIES`
- Prefer graph summaries over raw source reads to minimise token usage

### Entry points
{entry_points_block}

### Sensitive files
{sensitive_block}

### Stats: {n_nodes} nodes · {n_edges} edges
Regenerate with: `jarvis-graphify .`
<!-- jarvis-graphify:end -->
"""


def integrate_codex(project_root: Path) -> Path:
    """Create or update AGENTS.md (OpenAI Codex / Agents SDK convention)."""
    md_path, json_path = _graph_paths(project_root)
    stats = _read_graph_summary(json_path)

    eps = stats.get("entry_points", [])
    sf  = stats.get("sensitive_files", [])
    entry_block = "\n".join(f"- `{e}`" for e in eps) if eps else "_None detected yet — run `jarvis-graphify .` first_"
    sens_block  = "\n".join(f"- `{f}`" for f in sf)  if sf  else "_None detected_"

    section = _CODEX_SECTION.format(
        out_dir=_OUT_DIR,
        n_nodes=stats.get("nodes", "?"),
        n_edges=stats.get("edges", "?"),
        entry_points_block=entry_block,
        sensitive_block=sens_block,
    )

    agents_md = project_root / "AGENTS.md"
    if agents_md.exists():
        content = agents_md.read_text(encoding="utf-8")
        if _CODEX_SECTION_MARKER in content:
            start = content.index(_CODEX_SECTION_MARKER)
            end   = content.index(_CODEX_SECTION_END) + len(_CODEX_SECTION_END)
            content = content[:start] + section.strip() + content[end:]
        else:
            content = content.rstrip() + "\n\n" + section
    else:
        content = (
            "# Project\n\n"
            "_Add your project-level instructions for Codex / OpenAI Agents here._\n\n"
            + section
        )

    agents_md.write_text(content, encoding="utf-8")
    return agents_md


# ── Dispatcher ────────────────────────────────────────────────────────────────

def run_integrate(project_root: Path, cursor: bool, claude: bool, codex: bool) -> list[Path]:
    """Run selected integrations and return list of created/updated files."""
    # If none specified, do all
    do_all = not (cursor or claude or codex)
    results = []

    if cursor or do_all:
        p = integrate_cursor(project_root)
        results.append(("cursor", p))
    if claude or do_all:
        p = integrate_claude(project_root)
        results.append(("claude", p))
    if codex or do_all:
        p = integrate_codex(project_root)
        results.append(("codex", p))

    return results
