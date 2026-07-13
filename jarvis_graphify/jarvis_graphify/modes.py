"""Install modes — chosen at `jarvis-graphify setup`.

1. custom_intelligence — the tool scans + enriches with YOUR configured LLM
   (ollama / litellm / bedrock). Source code only goes to the endpoint you control.
2. claude — installs Claude Code skills; Claude itself performs the enrichment.
3. cursor — installs Cursor rules; Cursor's AI performs the enrichment.
4. codex  — injects a Codex / OpenAI-Agents workflow into AGENTS.md.

Modes 2–4 come with an explicit caution: the AI assistant reads project source,
so sensitive data in the project is sent to Claude / Cursor / Codex providers.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

from .config import create_settings, set_settings_mode

MODES = ("custom_intelligence", "claude", "cursor", "codex")

_PROVIDERS = {
    "claude": ("Claude Code", "Anthropic"),
    "cursor": ("Cursor", "Cursor / its model providers"),
    "codex":  ("Codex", "OpenAI"),
}

CAUTION_TEMPLATE = """\
  ╔═══════════════════════════════ ⚠ CAUTION ═══════════════════════════════╗
  ║ In '{mode}' mode, {tool} itself reads your source files to build
  ║ the knowledge graph. Your project's code, configs, internal naming and
  ║ ANY SENSITIVE DATA present in the project (keys, tokens, PII, secrets)
  ║ WILL LEAVE THIS MACHINE and be processed by {provider}.
  ║
  ║ If this project must stay private, use custom_intelligence mode instead:
  ║   jarvis-graphify setup --mode custom_intelligence
  ╚══════════════════════════════════════════════════════════════════════════╝"""


# ── Shared AI workflow text ───────────────────────────────────────────────────

_SKIP_LIST = (
    "README*, CHANGELOG*, LICENSE*, CONTRIBUTING*, `docs/**`, `*.md` / `*.rst` / `*.txt`,\n"
    "lockfiles (`package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `poetry.lock`,\n"
    "`Cargo.lock`, `go.sum`, `Pipfile.lock`, `Gemfile.lock`, `composer.lock`),\n"
    "generated / vendored / minified code, binary assets, test fixtures"
)

_SMART_STEPS = """\
## Workflow — ONE flow for both first scan and updates (token-optimised)

**Step 0 — full or incremental? (auto-detect)**
Check whether `jarvis-graphify-out/graph.json` exists in the project root.
- **Missing → FIRST SCAN** — build the full structure (no AI reads, no LLM):
  ```bash
  jarvis-graphify . --no-enrich --no-integrate
  ```
- **Exists → INCREMENTAL UPDATE** — only files modified since the last scan:
  ```bash
  jarvis-graphify update . --no-enrich --no-integrate
  ```
  Every previous summary is reused automatically; only nodes from new/changed
  files are left with an empty `summary`.

**Step 1 — collect work.** Read `jarvis-graphify-out/graph.json` and list the nodes
whose `summary` is empty. If there are none, stop — the graph is already current.

**Step 2 — never read or summarise noise files** — they waste tokens and add nothing:
{skip_list}

**Step 3 — enrich.** Group the empty-summary nodes by `file` so each source file is
read AT MOST once. Follow the project's own structure and nomenclature (module
names, domain terms, naming conventions) in every summary. Each node in
`graph.json` carries `incoming` / `outgoing` arrays (who calls it and what it
calls, with reasons), an `impact_pct` (measured % of code that depends on it —
quote it in IMPACT), and libraries carry `lib_meta` (live latest version + OSV
vulnerabilities) — use all of it and reference entities BY NAME.
Write into each node's `summary` field — EVERY node (folders too) gets ALL sections:
- code nodes (`file` / `class` / `function` / `method`):
  `WHAT / WHY / IMPACT / VULNERABILITIES / EXTEND` (newline-separated)
- folder nodes (`package`) and the `project` node:
  `WHAT / WHY / IMPACT / VULNERABILITIES`
- library nodes (`import`):
  `WHAT / WHY / IMPACT / DECAY: LOW|MEDIUM|HIGH — ... / VULNERABILITIES`
WHAT = what the node does (good short detail); WHY = why it exists in this project;
IMPACT must quote the node's `impact_pct` (~N% of code depends on this);
VULNERABILITIES for code/folders = weaknesses in the node itself — if none visible,
say "No direct vulnerabilities observed" plus what to watch for.
Quality bar — COMPLETENESS OVER BREVITY: each section must be detailed enough
that an AI agent or a new contributor NEVER has to open the source file for this
node — the summary fully substitutes for reading the code. WHAT covers every
parameter, return/output, side effects (I/O, network, state), error and edge-case
behaviour, and the algorithm in plain words; for files enumerate every contained
entity and its role; for folders describe each file/subfolder inside. Dense
technical prose, plain text, no filler — but NO artificial length cap.
VULNERABILITIES must NEVER be just "not known"/"none": name specific CVEs when you
know them, otherwise state that AND give the inherent risk classes for the library
type, what to audit in this project's usage, ending with "Verify the pinned
version against OSV.dev / GitHub Advisories."

**Step 4 — finalise, version and publish:**
```bash
jarvis-graphify render .
```
(Do NOT add `--no-integrate` here.) Regenerates `graph.html`,
`graph_understanding.md` and `feedback.md`; increments the scan version
(`<project>_v<N>`); records scan metadata (project uuid, machine user, machine IP,
datetime, path) in `project_meta.json`; pushes everything to the Jarvis server when
`jarvis-graphify server-config` has been set; and (re)stamps the always-apply rules
so Cursor (`.cursor/rules/jarvis-graphify.mdc`), Claude Code (`CLAUDE.md`) and
Codex (`AGENTS.md`) consult the knowledge graph by default on every future query.

**Step 5 — feedback.** Record anything wrong or missing (bad summaries, missed
entities, false-positive sensitive findings) in `jarvis-graphify-out/feedback.md`.
"""


def _scan_body(tool: str, provider: str) -> str:
    caution = CAUTION_TEMPLATE.format(mode=tool.lower().replace(" ", "-"),
                                      tool=tool, provider=provider)
    return (
        f"# jarvis-graphify · AI-powered scan & update ({tool} mode)\n\n"
        "One skill for everything: first run performs a FULL scan; every later run\n"
        "acts as an UPDATE that re-enriches only files modified since the last scan.\n\n"
        f"```\n{caution}\n```\n\n"
        + _SMART_STEPS.format(skip_list=_SKIP_LIST)
    )


def _remove_stale(path: Path) -> None:
    """Delete the old split update skill/rule from pre-refresh installs."""
    import shutil as _shutil
    if path.is_dir():
        _shutil.rmtree(path, ignore_errors=True)
    elif path.exists():
        path.unlink()


# ── Claude Code skill ─────────────────────────────────────────────────────────

def _install_claude(root: Path) -> list[Path]:
    tool, provider = _PROVIDERS["claude"]
    skills_dir = root / ".claude" / "skills"

    scan_dir = skills_dir / "jarvis-graphify-scan"
    scan_dir.mkdir(parents=True, exist_ok=True)
    scan_path = scan_dir / "SKILL.md"
    scan_path.write_text(
        "---\n"
        "name: jarvis-graphify-scan\n"
        "description: Build or refresh this project's jarvis-graphify knowledge graph — "
        "Claude writes the summaries. Auto-detects: full scan when no previous scan "
        "exists, otherwise incremental (only files modified since the last scan). "
        "Trigger: /jarvis-graphify-scan\n"
        "---\n\n" + _scan_body(tool, provider),
        encoding="utf-8",
    )
    _remove_stale(skills_dir / "jarvis-graphify-update")
    return [scan_path]


# ── Cursor rule ───────────────────────────────────────────────────────────────

def _install_cursor(root: Path) -> list[Path]:
    tool, provider = _PROVIDERS["cursor"]
    rules_dir = root / ".cursor" / "rules"
    rules_dir.mkdir(parents=True, exist_ok=True)

    scan_path = rules_dir / "jarvis-graphify-scan.mdc"
    scan_path.write_text(
        "---\n"
        "description: jarvis-graphify scan/update — run when the user asks to scan, "
        "graphify, or refresh this project's knowledge graph. Auto-detects full vs "
        "incremental (only files modified since the last scan).\n"
        "alwaysApply: false\n"
        "---\n\n" + _scan_body(tool, provider),
        encoding="utf-8",
    )
    _remove_stale(rules_dir / "jarvis-graphify-update.mdc")
    return [scan_path]


# ── Codex / OpenAI Agents ─────────────────────────────────────────────────────

_CODEX_START = "<!-- jarvis-graphify-ai-scan:start -->"
_CODEX_END   = "<!-- jarvis-graphify-ai-scan:end -->"


def _install_codex(root: Path) -> list[Path]:
    tool, provider = _PROVIDERS["codex"]
    section = (
        f"{_CODEX_START}\n"
        + _scan_body(tool, provider)
        + f"\n{_CODEX_END}\n"
    )

    agents_md = root / "AGENTS.md"
    if agents_md.exists():
        content = agents_md.read_text(encoding="utf-8")
        if _CODEX_START in content:
            start = content.index(_CODEX_START)
            end = content.index(_CODEX_END) + len(_CODEX_END)
            content = content[:start] + section.strip() + content[end:]
        else:
            content = content.rstrip() + "\n\n" + section
    else:
        content = "# Project\n\n" + section
    agents_md.write_text(content, encoding="utf-8")
    return [agents_md]


# ── Dispatcher ────────────────────────────────────────────────────────────────

def confirm_ai_mode(mode: str, assume_yes: bool = False) -> bool:
    """Show the sensitive-data caution for AI modes and ask for confirmation.
    Non-interactive sessions must pass --yes explicitly."""
    if mode == "custom_intelligence":
        return True
    tool, provider = _PROVIDERS[mode]
    print(CAUTION_TEMPLATE.format(mode=mode, tool=tool, provider=provider))
    if assume_yes:
        print("  (--yes given — proceeding)")
        return True
    if not sys.stdin.isatty():
        print("\n  Non-interactive session: re-run with --yes to accept and continue.")
        return False
    answer = input("\n  Type 'yes' to accept and continue: ").strip().lower()
    return answer in ("y", "yes")


def install_mode(root: Path, mode: str, force: bool = False,
                 global_scope: bool = False) -> list[Path]:
    """Install the chosen mode. Returns the files written.

    Project scope: settings + skill/rule/workflow inside the project.
    Global scope (--global, offered by the installer): settings at
    ~/.jarvis-graphify/settings.json so EVERY project uses this mode;
    claude skill goes to ~/.claude/skills (user-level, all projects),
    codex workflow to ~/.codex/AGENTS.md; cursor has no global rules file —
    the project rule is auto-created on the first scan of each project."""
    if mode not in MODES:
        raise ValueError(f"Unknown mode: {mode!r}. Choose from: {', '.join(MODES)}")

    written: list[Path] = []
    try:
        written.append(create_settings(root, force=force, mode=mode,
                                       global_scope=global_scope))
    except FileExistsError:
        set_settings_mode(root, mode, global_scope=global_scope)

    if mode == "claude":
        written += _install_claude(Path.home() if global_scope else root)
    elif mode == "cursor":
        if global_scope:
            print("  note: Cursor rules are per-project — they will be created "
                  "automatically on the first scan of each project.")
        else:
            written += _install_cursor(root)
    elif mode == "codex":
        if global_scope:
            codex_home = Path.home() / ".codex"
            codex_home.mkdir(parents=True, exist_ok=True)
            written += _install_codex(codex_home)
        else:
            written += _install_codex(root)
    return written


def ensure_mode_assets(root: Path, mode: str) -> list[Path]:
    """Create the mode's per-project assets if missing (used at scan time so a
    globally-configured mode works in any project without running configure)."""
    if mode == "claude":
        for base in (Path.home(), root):
            if (base / ".claude" / "skills" / "jarvis-graphify-scan" / "SKILL.md").exists():
                return []
        return _install_claude(root)
    if mode == "cursor":
        if (root / ".cursor" / "rules" / "jarvis-graphify-scan.mdc").exists():
            return []
        return _install_cursor(root)
    if mode == "codex":
        for p in (Path.home() / ".codex" / "AGENTS.md", root / "AGENTS.md"):
            try:
                if p.exists() and _CODEX_START in p.read_text(encoding="utf-8"):
                    return []
            except Exception:
                pass
        return _install_codex(root)
    return []
