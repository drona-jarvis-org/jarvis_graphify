"""LLM enrichment — generates per-node working summaries with impact, why, and decay."""
from __future__ import annotations

import fnmatch
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import env
from .llm import call_llm
from .scanner import _CODE_EXTENSIONS, CodeNode

DEFAULT_CONCURRENCY = env.DEFAULT_CONCURRENCY  # nodes enriched in parallel; see config.load_scan_settings

_SYSTEM = (
    "You are a senior software architect building a code knowledge index used by "
    "AI coding agents (Claude, Cursor, Codex) and by humans onboarding onto the "
    "project. Your summaries must let a reader understand and modify the entity "
    "WITHOUT opening the source file. Be specific and technical: name concrete "
    "inputs, outputs, side effects, and the connected entities by name. Never be "
    "generic or padded. Answer in structured plain text — no markdown. "
    "Do NOT repeat the entity name in the opening sentence."
)


def attach_neighbor_context(result) -> None:
    """Attach caller/callee context strings to nodes so summaries can reference
    the real connections (who calls this, what it calls)."""
    label_of = {n.id: n.label for n in result.nodes}
    inc: dict[str, list[str]] = {}
    out: dict[str, list[str]] = {}
    for e in result.edges:
        s, t = label_of.get(e.source), label_of.get(e.target)
        if not s or not t:
            continue
        out.setdefault(e.source, []).append(f"{t} ({e.relation})")
        inc.setdefault(e.target, []).append(f"{s} ({e.relation})")
    from .graph_builder import compute_impact_pct
    impact = compute_impact_pct(result.nodes, result.edges)
    for n in result.nodes:
        n.callers_ctx = ", ".join(sorted(set(inc.get(n.id, [])))[:12]) or "(none detected)"
        n.callees_ctx = ", ".join(sorted(set(out.get(n.id, [])))[:12]) or "(none detected)"
        n.impact_pct = impact.get(n.id, 0)

# ── Per-kind prompt templates ──────────────────────────────────────────────

_QUALITY_BAR = """\
Quality bar (applies to every section):
- COMPLETENESS OVER BREVITY. Write as much as needed so an AI agent or a new
  contributor NEVER has to open the source to answer questions about this node —
  each section must fully substitute for reading the code. No artificial length cap.
- WHAT must cover, concretely: every parameter/input and its meaning, the return
  value/output, side effects (I/O, network, state mutation, files touched), error
  and edge-case behaviour, and the algorithm step-by-step in plain words.
  For files: enumerate every contained entity and its role. For folders: describe
  the role of each file/subfolder inside.
- WHY must explain the design intent: which feature/flow needs this, why it lives
  here rather than elsewhere, and what would be worse without it.
- Reference the connected entities BY NAME (callers, callees, containing class/file)
  so a reader can navigate the graph without source files.
- Dense technical prose — no filler, no repetition, no "this is important"."""

_PROMPTS: dict[str, str] = {
    "function": """\
Analyze this function and answer the four questions in order, each on a new line prefixed with its label:

WHAT: Mechanics — algorithm, parameters, return value, side effects (I/O, network, state mutation), errors raised.
WHY: The role it plays in THIS project — which flow/feature needs it, and why it lives here (see who calls it).
IMPACT: What concretely breaks if it is removed or returns wrong results — name the dependent callers/flows, state the blast radius using the measured structural impact percentage provided below.
VULNERABILITIES: Security weaknesses IN THIS NODE — injection, unvalidated input, hardcoded secrets, unsafe I/O/deserialisation, path traversal, missing auth. If none are visible, say "No direct vulnerabilities observed" and name what to watch for when extending it.
EXTEND: How to safely modify or extend it — where new logic goes, what contracts/invariants must be preserved.

""" + _QUALITY_BAR + """

Function name: {label}
File: {file} line {line}
Signature: {snippet}
Docstring: {docstring}
Called by: {callers}
Calls / uses: {callees}
Structural impact (measured): ~{impact}% of code entities depend on this node.
""",

    "method": """\
Analyze this class method and answer the four questions in order, each on a new line prefixed with its label:

WHAT: Mechanics — algorithm, parameters, return value, side effects, errors raised.
WHY: The responsibility it carries on its class and which flows need it (see who calls it).
IMPACT: What concretely breaks if removed or wrong — name the dependent callers/flows, state the blast radius using the measured structural impact percentage provided below.
VULNERABILITIES: Security weaknesses IN THIS NODE — injection, unvalidated input, hardcoded secrets, unsafe I/O/deserialisation, path traversal, missing auth. If none are visible, say "No direct vulnerabilities observed" and name what to watch for when extending it.
EXTEND: How to override or extend safely — contracts and invariants to preserve.

""" + _QUALITY_BAR + """

Method name: {label}
File: {file} line {line}
Signature: {snippet}
Docstring: {docstring}
Called by: {callers}
Calls / uses: {callees}
Structural impact (measured): ~{impact}% of code entities depend on this node.
""",

    "class": """\
Analyze this class and answer the four questions in order, each on a new line prefixed with its label:

WHAT: Responsibility, core state/data it owns, and its key methods' collective behaviour.
WHY: The domain concept or service it models in THIS project and which flows instantiate/use it.
IMPACT: What depends on it and what breaks if it is removed or refactored — be specific, state the blast radius using the measured structural impact percentage provided below.
VULNERABILITIES: Security weaknesses IN THIS NODE — injection, unvalidated input, hardcoded secrets, unsafe I/O/deserialisation, path traversal, missing auth. If none are visible, say "No direct vulnerabilities observed" and name what to watch for when extending it.
EXTEND: How to subclass or extend — override points, initialisation requirements, invariants.

""" + _QUALITY_BAR + """

Class name: {label}
File: {file} line {line}
Declaration: {snippet}
Docstring: {docstring}
Used by: {callers}
Uses: {callees}
Structural impact (measured): ~{impact}% of code entities depend on this node.
""",

    "file": """\
Analyze this source file and answer the four questions in order, each on a new line prefixed with its label:

WHAT: What it contains and implements — its entities and their collective purpose.
WHY: Its architectural role in the project — which layer/module it belongs to and why.
IMPACT: What breaks if it is removed or corrupted — name dependent files/flows and state the blast radius using the measured structural impact percentage provided below.
VULNERABILITIES: Security weaknesses in this file's code (injection, secrets, unsafe I/O…). If none visible, say "No direct vulnerabilities observed" plus what to watch for.
EXTEND: How to add functionality via this file — where new entities belong.

""" + _QUALITY_BAR + """

File path: {label}
Contains / connects to: {callees}
Referenced by: {callers}
Structural impact (measured): ~{impact}% of code entities depend on this node.
""",

    "package": """\
Analyze this FOLDER/PACKAGE of a software project and answer the four questions in order, each on a new line prefixed with its label:

WHAT: What this folder contains and what its modules collectively do — good short detail.
WHY: Why this folder exists in the project — the architectural layer/domain it groups and why it is separated.
IMPACT: What breaks if this folder is removed or its contracts change — name dependent flows and state the blast radius using the measured structural impact percentage provided below.
VULNERABILITIES: Security posture of this folder — sensitive files inside, risky patterns across its modules, exposure points. If nothing concrete, say "No direct vulnerabilities observed" plus what to watch.

""" + _QUALITY_BAR + """

Folder path: {file}/
Direct contents: {callees}
Referenced by: {callers}
Structural impact (measured): ~{impact}% of code entities depend on this node.
""",

    "project": """\
Analyze this software PROJECT as a whole and answer the four questions in order, each on a new line prefixed with its label:

WHAT: What the project does end-to-end — good short detail of its purpose and main capabilities.
WHY: The problem it solves and for whom.
IMPACT: The most critical parts (highest blast radius) and what breaks first if they fail.
VULNERABILITIES: Overall security posture — sensitive files, vulnerable dependencies, exposure points.

""" + _QUALITY_BAR + """

Project name: {label}
Top-level contents: {callees}
""",

    "import": """\
Analyze this third-party library used in a software project and answer all five questions in order, each on a new line prefixed with its label:

WHAT: Core purpose and main capabilities of this library.
WHY: The specific problem it solves in THIS project (see which files/functions use it).
IMPACT: Which features/flows break if it is removed — name them.
DECAY: Maintenance risk — actively maintained, ageing, or end-of-life? Rate LOW / MEDIUM / HIGH and justify.
VULNERABILITIES: Security assessment. NEVER answer only "not known" or "none". Either
  (a) name specific well-known CVEs / advisories with their issue class, or
  (b) if you recall no specific CVE, state that explicitly AND describe the inherent risk
      classes for this library type (e.g. SSRF/redirect handling for HTTP clients,
      deserialization for parsers, injection for template engines), what a reviewer should
      audit in this project's usage, and finish with: "Verify the pinned version against
      OSV.dev / GitHub Advisories."

""" + _QUALITY_BAR + """

Library name: {label}
Used by: {callers}
""",
}


# Files that never get LLM summaries — docs, licences, lockfiles and other
# prose/generated content add tokens without adding graph knowledge.
_ALWAYS_SKIP_ENRICH = [
    "README*", "readme*", "CHANGELOG*", "LICENSE*", "LICENCE*", "CONTRIBUTING*",
    "CODE_OF_CONDUCT*", "NOTICE*", "AUTHORS*",
    "*.md", "*.rst", "*.txt",
    "docs/**", "doc/**",
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock",
    "Pipfile.lock", "Cargo.lock", "go.sum", "composer.lock", "Gemfile.lock",
]

def _is_noise_file(node: CodeNode) -> bool:
    """Built-in token optimisation — skip docs/lockfiles and non-code file nodes
    (e.g. .env/.yaml nodes that exist only for sensitive-data findings)."""
    if not node.file:
        return False
    name = node.file.split("/")[-1]
    for pattern in _ALWAYS_SKIP_ENRICH:
        if fnmatch.fnmatch(node.file, pattern) or fnmatch.fnmatch(name, pattern):
            return True
    if node.kind == "file":
        ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext and ext not in _CODE_EXTENSIONS:
            return True
    return False


def _should_skip(node: CodeNode, exclusions: dict) -> bool:
    """Return True if this node should be skipped for LLM enrichment."""
    if _is_noise_file(node):
        return True

    if not exclusions:
        return False

    # Library exclusions
    if node.kind == "import":
        excluded_libs = {lib.lower() for lib in exclusions.get("libraries", [])}
        if node.label.lower() in excluded_libs:
            return True

    # Method / function name exclusions
    if node.kind in ("method", "function"):
        excluded_methods = set(exclusions.get("methods", []))
        # label is like "ClassName.method_name()" or "func_name()"
        bare = node.label.rstrip("()").split(".")[-1]
        if bare in excluded_methods:
            return True

    # File glob exclusions (applies to all node kinds)
    for pattern in exclusions.get("enrich_files", []):
        if node.file and fnmatch.fnmatch(node.file, pattern):
            return True
        # Filename-only match
        if node.file and fnmatch.fnmatch(node.file.split("/")[-1], pattern):
            return True
        # Strip leading **/ to support patterns like "**/foo.py"
        stripped = pattern.lstrip("*").lstrip("/")
        if stripped and node.file and fnmatch.fnmatch(node.file, stripped):
            return True

    return False


def preflight_llm(config: dict) -> str | None:
    """One tiny call to the configured backend before bulk enrichment.
    Returns None when healthy, else the error message — so a misconfigured
    backend aborts once instead of failing on every node."""
    try:
        call_llm(config, "Reply with the single word: ok", "You are a health check.")
        return None
    except Exception as exc:
        return str(exc)


def _enrich_one(node: CodeNode, prompt: str, config: dict, verbose: bool, label_prefix: str) -> None:
    """Run the LLM call (with retries) for a single node. Mutates node in place.
    Retries tolerate transient 429/5xx/timeouts with a short, bounded backoff —
    kept small since a stuck node no longer blocks the rest of the batch."""
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            node.summary = call_llm(config, prompt, _SYSTEM)
            node.enrich_error = ""
            last_exc = None
            break
        except Exception as exc:
            last_exc = exc
            if attempt < 2:
                wait = 2 * (attempt + 1) + (5 if "429" in str(exc) else 0)
                if verbose:
                    print(f"    ~ {label_prefix} retry {attempt + 1} for {node.label} in {wait}s: "
                          f"{str(exc)[:120]}", file=sys.stderr)
                time.sleep(wait)
    if last_exc is not None:
        node.summary = ""
        node.enrich_error = str(last_exc)     # stored separately, not polluting summary
        if verbose:
            print(f"    ⚠ enrichment failed for {node.label}: {last_exc}", file=sys.stderr)


def enrich_nodes(nodes: list[CodeNode], config: dict, verbose: bool = False,
                 exclusions: dict | None = None, concurrency: int = DEFAULT_CONCURRENCY) -> None:
    """Mutate ALL nodes in-place (including imports) with LLM-generated working summaries.

    Each summary covers: WHAT / WHY / IMPACT / EXTEND (code nodes) or
    WHAT / WHY / IMPACT / DECAY / VULNERABILITIES (library nodes).
    Nodes matching the exclusions dict are skipped silently.

    Enrichment is I/O-bound (one LLM HTTP call per node) so nodes are processed
    in a thread pool of `concurrency` workers (default 10, configurable via
    `jarvis-graphify configure --concurrency N`) instead of one-at-a-time —
    a slow/stuck node no longer stalls the whole scan.
    """
    total = len(nodes)
    exclusions = exclusions or {}
    concurrency = max(1, int(concurrency or DEFAULT_CONCURRENCY))

    worklist: list[tuple[int, CodeNode, str]] = []
    for idx, node in enumerate(nodes, 1):
        template = _PROMPTS.get(node.kind, "")
        if not template:
            continue
        if _should_skip(node, exclusions):
            if verbose:
                print(f"  [{idx}/{total}] skipping {node.kind}: {node.label} (excluded)", file=sys.stderr)
            continue
        prompt = template.format(
            label=node.label,
            file=getattr(node, "file", ""),
            line=getattr(node, "line", 0),
            snippet=node.source_snippet or "(not available)",
            docstring=node.docstring or "(none)",
            callers=getattr(node, "callers_ctx", "(unknown)"),
            callees=getattr(node, "callees_ctx", "(unknown)"),
            impact=getattr(node, "impact_pct", 0),
        )
        worklist.append((idx, node, prompt))

    if verbose:
        print(f"  enriching {len(worklist)} nodes across {concurrency} parallel workers…",
              file=sys.stderr)

    done_lock = threading.Lock()
    done = 0
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = {
            pool.submit(_enrich_one, node, prompt, config, verbose, f"[{idx}/{total}]"): (idx, node)
            for idx, node, prompt in worklist
        }
        for future in as_completed(futures):
            idx, node = futures[future]
            future.result()  # _enrich_one never raises — surfaces node.enrich_error instead
            if verbose:
                print(f"  [{idx}/{total}] enriched {node.kind}: {node.label}", file=sys.stderr)
            with done_lock:
                done += 1
                d = done
            if not verbose and d % 20 == 0:
                n_fail = sum(1 for x in nodes if getattr(x, "enrich_error", ""))
                print(f"    …{d}/{len(worklist)} processed" + (f" · {n_fail} failed so far" if n_fail else ""),
                      flush=True)
    _report_failures(nodes)


def _report_failures(nodes) -> None:
    """After bulk enrichment, print WHY nodes failed (top reasons) so users
    don't have to dig through graph.json."""
    errs = [n.enrich_error for n in nodes if getattr(n, "enrich_error", "")]
    if not errs:
        return
    print(f"  ⚠ {len(errs)} node(s) failed after 3 attempts — top reasons:", file=sys.stderr)
    for msg, cnt in Counter(e[:140] for e in errs).most_common(3):
        print(f"    {cnt} × {msg}", file=sys.stderr)
    print("    Fix the backend (jarvis-graphify configure) or raise llm.<backend>.timeout / "
          "max_tokens in settings.json, then re-run:  jarvis-graphify update", file=sys.stderr)
