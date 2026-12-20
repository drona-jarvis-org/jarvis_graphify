"""Enrich nodes with the AI tool's OWN model via its headless CLI.

In claude / cursor / codex mode there is no API key and no model in settings —
the enrichment runs through the tool's logged-in CLI, using the same model the
user codes with:

    claude mode → `claude -p`          (Claude Code headless)
    cursor mode → `cursor-agent -p`    (Cursor CLI)
    codex  mode → `codex exec`         (Codex CLI)

Nodes are sent in batches (one CLI invocation per ~15 nodes) with a strict
JSON-only contract, so a 250-node project needs ~17 CLI calls, not 250.
When the CLI is not installed, callers fall back to the skill-driven flow
(scan --no-enrich → assistant fills graph.json → render).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys

from .enricher import _should_skip
from .scanner import CodeNode

# CLI executable per mode; override with env JARVIS_GRAPHIFY_<MODE>_CLI
_CLI_NAMES = {
    "claude": "claude",
    "cursor": "cursor-agent",
    "codex":  "codex",
}

_BATCH_NODES = int(os.environ.get("JARVIS_GRAPHIFY_CLI_BATCH", "8"))  # smaller batches → room for detailed sections
_BATCH_CHARS = 12_000          # cap payload size per invocation
_CLI_TIMEOUT = 600             # seconds per batch


def find_cli(mode: str) -> str | None:
    """Return the path of the mode's headless CLI, or None if not installed."""
    override = os.environ.get(f"JARVIS_GRAPHIFY_{mode.upper()}_CLI")
    if override and shutil.which(override):
        return shutil.which(override)
    name = _CLI_NAMES.get(mode)
    return shutil.which(name) if name else None


# ── Prompt ────────────────────────────────────────────────────────────────────

_BATCH_PROMPT = """\
You are building a code knowledge index used by AI coding agents and by humans
onboarding onto this project. For EVERY entity in the JSON array below, write a
working summary that lets a reader understand and modify the entity WITHOUT
opening the source file.

Output contract — follow exactly:
- Return ONLY one JSON object: {{"<entity id>": "<summary>", ...}} — every id, no extras.
- No markdown fences, no commentary before or after the JSON.
- Summary format for code entities (kind file/class/function/method), with real
  newlines (\\n) between sections:
  "WHAT: ...\\nWHY: ...\\nIMPACT: ...\\nEXTEND: ..."
- Summary format for library entities (kind import):
  "WHAT: ...\\nWHY: ...\\nIMPACT: ...\\nDECAY: LOW|MEDIUM|HIGH — ...\\nVULNERABILITIES: ..."
- IMPACT must state the blast radius using the entity's measured impact_pct field
  ("~N% of code entities depend on this") and flag security concerns in the node itself.
- COMPLETENESS OVER BREVITY: write as much as needed so an agent NEVER has to
  open the source for this node — each section must fully substitute for reading
  the code. WHAT covers every parameter, return value, side effects (I/O, network,
  mutation), error/edge-case behaviour, and the algorithm in plain words; for files
  enumerate every contained entity and its role; for folders describe each
  file/subfolder inside. Reference connected entities BY NAME (see called_by /
  calls fields). Dense technical prose, no filler — but NO artificial length cap.
- VULNERABILITIES: NEVER answer only "not known"/"none". Name specific CVEs when
  you recall them; otherwise say so AND describe the inherent risk classes for
  this library type, what to audit in this usage, and end with "Verify the
  pinned version against OSV.dev / GitHub Advisories."
- Plain text inside summaries, no markdown. Use the project's own naming and
  terminology visible in the snippets.

Entities:
{entities_json}
"""


def _node_payload(n: CodeNode) -> dict:
    return {
        "id": n.id,
        "kind": n.kind,
        "label": n.label,
        "file": n.file,
        "line": n.line,
        "snippet": (n.source_snippet or "")[:800],
        "docstring": (n.docstring or "")[:400],
        "called_by": getattr(n, "callers_ctx", ""),
        "calls": getattr(n, "callees_ctx", ""),
        "impact_pct": getattr(n, "impact_pct", 0),
    }


def _batches(nodes: list[CodeNode]):
    batch: list[CodeNode] = []
    size = 0
    for n in nodes:
        item = len(json.dumps(_node_payload(n)))
        if batch and (len(batch) >= _BATCH_NODES or size + item > _BATCH_CHARS):
            yield batch
            batch, size = [], 0
        batch.append(n)
        size += item
    if batch:
        yield batch


# ── CLI invocation ────────────────────────────────────────────────────────────

def _run_cli(mode: str, cli: str, prompt: str) -> str:
    """One headless invocation; prompt on stdin, final message on stdout."""
    if mode == "claude":
        cmd = [cli, "-p", "--output-format", "text"]
    elif mode == "cursor":
        cmd = [cli, "-p", "--output-format", "text"]
    else:  # codex — `exec -` reads the prompt from stdin
        cmd = [cli, "exec", "--skip-git-repo-check", "-"]

    proc = subprocess.run(
        cmd, input=prompt, capture_output=True, text=True, timeout=_CLI_TIMEOUT,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"{' '.join(cmd[:2])} exited {proc.returncode}: {err[:300]}")
    return proc.stdout


def _extract_json(text: str) -> dict:
    """Pull the JSON object out of the CLI output (tolerates fences/log lines)."""
    text = re.sub(r"```(?:json)?", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError(f"no JSON object in CLI output: {text[:200]!r}")
    return json.loads(text[start:end + 1])


# ── Main entry ────────────────────────────────────────────────────────────────

def enrich_nodes_via_cli(nodes: list[CodeNode], mode: str, cli: str,
                         verbose: bool = False,
                         exclusions: dict | None = None) -> tuple[int, int]:
    """Enrich nodes in batches through the mode's CLI. Returns (ok, failed).
    Applies the same skip rules (docs, lockfiles, excluded libs/methods) as
    backend enrichment."""
    todo = [n for n in nodes
            if not n.summary and not _should_skip(n, exclusions or {})]
    if not todo:
        return 0, 0

    ok = failed = 0
    batches = list(_batches(todo))
    for i, batch in enumerate(batches, 1):
        if verbose:
            print(f"  [batch {i}/{len(batches)}] {len(batch)} nodes via {mode} CLI…",
                  file=sys.stderr)
        prompt = _BATCH_PROMPT.format(
            entities_json=json.dumps([_node_payload(n) for n in batch],
                                     ensure_ascii=False, indent=1)
        )
        try:
            answers = _extract_json(_run_cli(mode, cli, prompt))
        except Exception as exc:
            for n in batch:
                n.enrich_error = f"{mode} CLI batch failed: {exc}"
            failed += len(batch)
            if verbose:
                print(f"    ⚠ batch failed: {exc}", file=sys.stderr)
            continue

        for n in batch:
            summary = answers.get(n.id)
            if isinstance(summary, str) and summary.strip():
                n.summary = summary.strip()
                ok += 1
            else:
                n.enrich_error = f"{mode} CLI returned no summary for this node"
                failed += 1
    return ok, failed
