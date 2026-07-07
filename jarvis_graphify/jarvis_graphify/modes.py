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

_SCAN_STEPS = """\
## Scan workflow (token-optimised — follow exactly)

1. **Structure pass (no AI reads yet):**
   ```bash
   jarvis-graphify . --no-enrich --no-integrate
   ```
   Writes `jarvis-graphify-out/graph.json` — every file/class/function/method/import
   node and edge, entry points, sensitive-data findings — with empty `summary` fields.

2. **Read `jarvis-graphify-out/graph.json`** and list nodes whose `summary` is empty.

3. **Never read or summarise noise files** — they waste tokens and add nothing:
   {skip_list}

4. **Enrich efficiently.** Group nodes by `file` so each source file is read AT MOST
   once. Follow the project's own structure and nomenclature (module names, domain
   terms, naming conventions) in every summary. Write into each node's `summary`
   field in `graph.json`:
   - code nodes (`file` / `class` / `function` / `method`):
     `WHAT: ...` newline `WHY: ...` newline `IMPACT: ...` newline `EXTEND: ...`
   - library nodes (`import`):
     `WHAT / WHY / IMPACT / DECAY: LOW|MEDIUM|HIGH — ... / VULNERABILITIES: ...`
   Keep each section to 1–2 sentences. Plain text, no markdown inside summaries.

5. **Render, version and publish:**
   ```bash
   jarvis-graphify render .
   ```
   Regenerates `graph.html`, `graph_understanding.md` and `feedback.md`; increments
   the scan version (`<project>_v<N>`); records scan metadata (project uuid, machine
   user, machine IP, datetime, path) in `project_meta.json`; and pushes everything to
   the Jarvis server when `jarvis-graphify server-config` has been set.

6. **Feedback:** record anything wrong or missing (bad summaries, missed entities,
   false-positive sensitive findings) in `jarvis-graphify-out/feedback.md`.
"""

_UPDATE_STEPS = """\
## Update workflow (incremental — only changed files)

1. **Incremental structure pass:**
   ```bash
   jarvis-graphify update . --no-enrich --no-integrate
   ```
   Reuses every existing summary; only nodes from new/modified files are left
   with an empty `summary`.

2. **Enrich only the empty-summary nodes** in `jarvis-graphify-out/graph.json`,
   using the same format and skip-list as the scan workflow (one read per file).

3. **Render + publish:**
   ```bash
   jarvis-graphify render .
   ```
"""


def _scan_body(tool: str, provider: str) -> str:
    caution = CAUTION_TEMPLATE.format(mode=tool.lower().replace(" ", "-"),
                                      tool=tool, provider=provider)
    return (
        f"# jarvis-graphify · AI-powered scan ({tool} mode)\n\n"
        f"```\n{caution}\n```\n\n"
        + _SCAN_STEPS.format(skip_list=_SKIP_LIST)
    )


# ── Claude Code skills ────────────────────────────────────────────────────────

def _install_claude(root: Path) -> list[Path]:
    tool, provider = _PROVIDERS["claude"]
    skills_dir = root / ".claude" / "skills"
    written: list[Path] = []

    scan_dir = skills_dir / "jarvis-graphify-scan"
    scan_dir.mkdir(parents=True, exist_ok=True)
    scan_path = scan_dir / "SKILL.md"
    scan_path.write_text(
        "---\n"
        "name: jarvis-graphify-scan\n"
        "description: Full jarvis-graphify knowledge-graph scan of this project — "
        "Claude performs the code enrichment. Trigger: /jarvis-graphify-scan\n"
        "---\n\n" + _scan_body(tool, provider),
        encoding="utf-8",
    )
    written.append(scan_path)

    upd_dir = skills_dir / "jarvis-graphify-update"
    upd_dir.mkdir(parents=True, exist_ok=True)
    upd_path = upd_dir / "SKILL.md"
    upd_path.write_text(
        "---\n"
        "name: jarvis-graphify-update\n"
        "description: Incremental jarvis-graphify update — re-enrich only new or "
        "modified files. Trigger: /jarvis-graphify-update\n"
        "---\n\n"
        f"# jarvis-graphify · AI-powered update ({tool} mode)\n\n"
        f"Same caution as the scan skill: source content read here goes to {provider}.\n\n"
        + _UPDATE_STEPS,
        encoding="utf-8",
    )
    written.append(upd_path)
    return written


# ── Cursor rules ──────────────────────────────────────────────────────────────

def _install_cursor(root: Path) -> list[Path]:
    tool, provider = _PROVIDERS["cursor"]
    rules_dir = root / ".cursor" / "rules"
    rules_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    scan_path = rules_dir / "jarvis-graphify-scan.mdc"
    scan_path.write_text(
        "---\n"
        "description: jarvis-graphify AI scan — run when the user asks to scan/graphify "
        "this project or rebuild its knowledge graph\n"
        "alwaysApply: false\n"
        "---\n\n" + _scan_body(tool, provider),
        encoding="utf-8",
    )
    written.append(scan_path)

    upd_path = rules_dir / "jarvis-graphify-update.mdc"
    upd_path.write_text(
        "---\n"
        "description: jarvis-graphify incremental update — run when the user asks to "
        "update/refresh the knowledge graph after code changes\n"
        "alwaysApply: false\n"
        "---\n\n"
        f"# jarvis-graphify · AI-powered update ({tool} mode)\n\n"
        f"Same caution as the scan rule: source content read here goes to {provider}.\n\n"
        + _UPDATE_STEPS,
        encoding="utf-8",
    )
    written.append(upd_path)
    return written


# ── Codex / OpenAI Agents ─────────────────────────────────────────────────────

_CODEX_START = "<!-- jarvis-graphify-ai-scan:start -->"
_CODEX_END   = "<!-- jarvis-graphify-ai-scan:end -->"


def _install_codex(root: Path) -> list[Path]:
    tool, provider = _PROVIDERS["codex"]
    section = (
        f"{_CODEX_START}\n"
        + _scan_body(tool, provider)
        + "\n" + _UPDATE_STEPS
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


def install_mode(root: Path, mode: str, force: bool = False) -> list[Path]:
    """Install the chosen mode into the project. Returns the files written.
    Always ensures jarvis-graphify-in/settings.json exists and records the mode."""
    if mode not in MODES:
        raise ValueError(f"Unknown mode: {mode!r}. Choose from: {', '.join(MODES)}")

    written: list[Path] = []
    try:
        written.append(create_settings(root, force=force, mode=mode))
    except FileExistsError:
        set_settings_mode(root, mode)

    if mode == "claude":
        written += _install_claude(root)
    elif mode == "cursor":
        written += _install_cursor(root)
    elif mode == "codex":
        written += _install_codex(root)
    return written
