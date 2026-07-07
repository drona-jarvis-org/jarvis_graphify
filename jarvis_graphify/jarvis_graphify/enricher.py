"""LLM enrichment — generates per-node working summaries with impact, why, and decay."""
from __future__ import annotations
import fnmatch
import sys
from .llm import call_llm
from .scanner import CodeNode, NodeKind, _CODE_EXTENSIONS

_SYSTEM = (
    "You are a senior software architect performing a deep code review. "
    "Answer in structured plain text. Be specific, technical, and concise. "
    "Do NOT repeat the entity name in the opening sentence. Output plain text only — no markdown."
)

# ── Per-kind prompt templates ──────────────────────────────────────────────

_PROMPTS: dict[str, str] = {
    "function": """\
Analyze this function and answer the following four questions in order, each on a new line prefixed with its label:

WHAT: What does this function do mechanically? Describe its algorithm, inputs, and outputs.
WHY: Why does this function exist in the project? What business or technical need does it serve?
IMPACT: What breaks or degrades if this function is removed or incorrect? What other parts depend on it?
EXTEND: How would a developer extend or modify this function? What are the key extension points?

Function name: {label}
File: {file} line {line}
Signature: {snippet}
Docstring: {docstring}
""",

    "method": """\
Analyze this class method and answer the following four questions in order, each on a new line prefixed with its label:

WHAT: What does this method do mechanically? Describe its algorithm, inputs, and outputs.
WHY: Why does this method exist on this class? What responsibility does it carry?
IMPACT: What breaks or degrades if this method is removed or incorrect?
EXTEND: How would a developer override or extend this method?

Method name: {label}
File: {file} line {line}
Signature: {snippet}
Docstring: {docstring}
""",

    "class": """\
Analyze this class and answer the following four questions in order, each on a new line prefixed with its label:

WHAT: What is this class responsible for? Describe its core data and behaviour.
WHY: Why does this class exist in the project? What domain concept does it model or what service does it provide?
IMPACT: What parts of the system depend on this class? What breaks if it is removed or refactored?
EXTEND: How would a developer subclass or extend this class? What are the key override points?

Class name: {label}
File: {file} line {line}
Declaration: {snippet}
Docstring: {docstring}
""",

    "file": """\
Analyze this source file and answer the following four questions in order, each on a new line prefixed with its label:

WHAT: What does this file contain and implement?
WHY: What role does this file play in the overall project architecture?
IMPACT: What would break if this file were removed or corrupted?
EXTEND: How would a developer add new functionality to or via this file?

File path: {label}
""",

    "import": """\
Analyze this third-party library used in a software project and answer all five questions in order, each on a new line prefixed with its label:

WHAT: What does this library do? Describe its core purpose and main capabilities.
WHY: Why is it likely used in this project? What specific problem does it solve here?
IMPACT: What features or functionality would break if this library were removed?
DECAY: What is the decay risk of this library? Is it actively maintained, nearing end-of-life, or known to have poor long-term support? Rate: LOW / MEDIUM / HIGH and explain briefly.
VULNERABILITIES: Based on your training knowledge, list any well-known CVEs or security issues associated with this library (common injection risks, deserialization issues, prototype pollution, etc.). If none are well-known, say "No widely known vulnerabilities."

Library name: {label}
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
        excluded_libs = {l.lower() for l in exclusions.get("libraries", [])}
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


def enrich_nodes(nodes: list[CodeNode], config: dict, verbose: bool = False,
                 exclusions: dict | None = None) -> None:
    """Mutate ALL nodes in-place (including imports) with LLM-generated working summaries.

    Each summary covers: WHAT / WHY / IMPACT / EXTEND (code nodes) or
    WHAT / WHY / IMPACT / DECAY / VULNERABILITIES (library nodes).
    Nodes matching the exclusions dict are skipped silently.
    """
    total = len(nodes)
    for idx, node in enumerate(nodes, 1):
        template = _PROMPTS.get(node.kind, "")
        if not template:
            continue

        if _should_skip(node, exclusions or {}):
            if verbose:
                print(f"  [{idx}/{total}] skipping {node.kind}: {node.label} (excluded)", file=sys.stderr)
            continue

        prompt = template.format(
            label=node.label,
            file=getattr(node, "file", ""),
            line=getattr(node, "line", 0),
            snippet=node.source_snippet or "(not available)",
            docstring=node.docstring or "(none)",
        )

        if verbose:
            print(f"  [{idx}/{total}] enriching {node.kind}: {node.label}", file=sys.stderr)

        try:
            node.summary = call_llm(config, prompt, _SYSTEM)
        except Exception as exc:
            node.summary = ""
            node.enrich_error = str(exc)          # stored separately, not polluting summary
            if verbose:
                print(f"    ⚠ enrichment failed for {node.label}: {exc}", file=sys.stderr)
