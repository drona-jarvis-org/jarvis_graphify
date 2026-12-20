"""Draft-code gateway + hybrid drift detection — the brain/hands split.

The copilot (the "brain": Claude/Cursor/Codex) does the planning and calls these
as MCP tools. The heavy, output-token-expensive code generation is delegated to
the configured custom model (the "hands": jarvis_server / litellm / ollama),
wrapped in graphify's grounding + verification so a cheaper generator is safe:

  assess_plan(intent, steps)   → is the plan drifting from the query?
                                  graph signals + a short LLM verdict
  draft_code(plan, targets)    → generate code from a plan, grounded with real
                                  signatures, verified against the graph, with
                                  cheap delta-retries on failure

Both LLM calls run ONLY in custom_intelligence mode (there is a model to call).
In claude/cursor/codex modes they return graph-only signals and defer generation
to the brain itself. Generation logging happens only when backend == jarvis_server.
"""
from __future__ import annotations

import ast
import json
import re

from .llm import call_llm
from .query import GraphIndex

_PY_BUILTINS = set(dir(__import__("builtins"))) | {
    "self", "cls", "print", "len", "range", "open", "super", "isinstance",
}


# ── context assembly (INPUT optimization) ─────────────────────────────────────

def assemble_context(index: GraphIndex, targets: list[str], budget_chars: int = 6000) -> dict:
    """Build the SMALLEST grounded context for generation: the target nodes, and
    the exact signatures of everything they connect to — so the model is handed
    the truth and cannot hallucinate a call. Never sends whole files."""
    seen: set[str] = set()
    ctx_nodes: list[dict] = []
    signatures: dict[str, str] = {}

    def add_sig(nid: str):
        n = index.nodes.get(nid)
        if n and n.get("label") and n["kind"] in ("function", "method", "class"):
            signatures[n["label"]] = n.get("source_snippet", "") or n["label"]

    for t in targets:
        for nid in index.resolve(t)[:3]:
            if nid in seen:
                continue
            seen.add(nid)
            n = index.nodes[nid]
            ctx_nodes.append({
                "label": n["label"], "kind": n["kind"],
                "file": n.get("file", ""), "line": n.get("line", 0),
                "signature": n.get("source_snippet", ""),
                "what": (n.get("sections") or {}).get("what", "")[:300],
            })
            for edge in n.get("outgoing", []):
                add_sig(edge["id"])

    blob = {"targets": ctx_nodes, "known_signatures": signatures}
    s = json.dumps(blob)
    if len(s) > budget_chars:                       # drop signatures first, then whats
        blob["known_signatures"] = dict(list(signatures.items())[:15])
        for c in blob["targets"]:
            c["what"] = c["what"][:120]
    return blob


# ── drift detection (graph + LLM) ─────────────────────────────────────────────

def assess_plan(index: GraphIndex, config: dict, mode: str,
                intent: str, steps: list[str]) -> dict:
    """Detect drift between the user's query (intent) and the planned steps.

    Graph signal: are the touched targets semantically/structurally related to
    the intent, and is the blast radius proportionate?
    LLM signal: a SHORT prompt asking the model to judge alignment — only in
    custom_intelligence mode (jarvis_server sends to jarvis; litellm/ollama to
    whatever custom model is connected)."""
    touched = []
    max_impact = 0
    for s in steps:
        for nid in index.resolve(s)[:2]:
            n = index.nodes[nid]
            touched.append({"label": n["label"], "kind": n["kind"],
                            "impact_pct": n.get("impact_pct", 0),
                            "what": (n.get("sections") or {}).get("what", "")[:120]})
            max_impact = max(max_impact, n.get("impact_pct", 0))
    unresolved = [s for s in steps if not index.resolve(s)]

    graph_signal = {
        "touched_nodes": touched,
        "unresolved_targets": unresolved,      # named but not in the graph → likely hallucinated
        "max_blast_radius_pct": max_impact,
        "graph_flag": bool(unresolved) or max_impact >= 50,
    }

    llm_verdict = None
    if mode == "custom_intelligence" and config:
        prompt = (
            "You are a drift auditor. Decide if the PLANNED STEPS actually serve the USER INTENT, "
            "or drift away from it. Reply with STRICT JSON only:\n"
            '{"aligned": true|false, "risk": "low|medium|high", "reason": "<one sentence>"}\n\n'
            f"USER INTENT: {intent}\n"
            f"PLANNED STEPS: {json.dumps(steps)}\n"
            f"GRAPH CONTEXT (real nodes these steps touch): {json.dumps(touched)[:1500]}\n"
            f"TARGETS NOT FOUND IN CODEBASE: {json.dumps(unresolved)}"
        )
        try:
            raw = call_llm(config, prompt, "Return only the JSON object.")
            llm_verdict = _extract_json(raw)
        except Exception as exc:
            llm_verdict = {"error": f"llm drift check unavailable: {str(exc)[:120]}"}

    drift = bool(graph_signal["graph_flag"]) or (
        isinstance(llm_verdict, dict) and llm_verdict.get("aligned") is False)
    return {"drift_detected": drift, "graph": graph_signal, "llm": llm_verdict,
            "recommendation": ("STOP — re-plan; steps diverge from the query or touch "
                               "unknown/high-blast symbols." if drift else
                               "OK — plan aligns with the query.")}


# ── draft code generation (brain plans, hands generate, graph verifies) ────────

def draft_code(index: GraphIndex, config: dict, mode: str,
               plan: str, targets: list[str], language: str = "python",
               max_retries: int = 2) -> dict:
    """Generate code from a plan using the configured custom model, grounded with
    real signatures and verified against the graph. Cheap delta-retry on failure.
    Returns {code, verified, unknown_symbols, attempts, generation_tokens_est}."""
    if mode != "custom_intelligence" or not config:
        return {"error": "draft_code needs custom_intelligence mode with a configured model "
                         "(jarvis_server / litellm / ollama). In claude/cursor/codex mode the "
                         "brain generates directly.",
                "context": assemble_context(index, targets)}

    ctx = assemble_context(index, targets)
    system = (
        f"You are a precise {language} code generator. Implement EXACTLY the plan. "
        "Use ONLY the signatures provided in known_signatures when calling existing "
        "code — do not invent functions, methods, or arguments. Output only code, no prose."
    )
    base_prompt = (
        f"PLAN:\n{plan}\n\n"
        f"GROUNDED CONTEXT (real symbols + exact signatures you may call):\n"
        f"{json.dumps(ctx, indent=1)}\n\n"
        f"Generate the {language} code implementing the plan."
    )

    attempts = []
    prompt = base_prompt
    code = ""
    for attempt in range(max_retries + 1):
        try:
            out = call_llm(config, prompt, system)
        except Exception as exc:
            return {"error": f"generation failed: {str(exc)[:200]}", "attempts": attempts}
        code = _strip_fences(out)
        verdict = verify_code(index, code, language)
        attempts.append({"attempt": attempt + 1, "unknown_symbols": verdict["unknown_symbols"],
                         "tokens_est": _tok(out)})
        if verdict["verified"]:
            break
        # delta-retry: resend ONLY the violation, not the whole context (token saver)
        prompt = (
            f"Your previous code referenced symbols that DO NOT EXIST in this codebase: "
            f"{verdict['unknown_symbols']}. Fix ONLY those — replace them with real symbols "
            f"from known_signatures or define them. Return the corrected full {language} code.\n\n"
            f"PREVIOUS CODE:\n{code}"
        )

    verdict = verify_code(index, code, language)
    return {
        "code": code,
        "verified": verdict["verified"],
        "unknown_symbols": verdict["unknown_symbols"],
        "attempts": len(attempts),
        "attempt_detail": attempts,
        "generation_tokens_est": sum(a["tokens_est"] for a in attempts),
    }


# ── verification (deterministic, free) ─────────────────────────────────────────

def verify_code(index: GraphIndex, code: str, language: str = "python") -> dict:
    """Check every symbol the generated code CALLS resolves to a real graph node,
    a local definition, or a language builtin. Unknown → likely hallucination."""
    called = _extract_calls(code, language)
    defined = _extract_defs(code, language)
    unknown = []
    for name in called:
        if name in defined or name in _PY_BUILTINS:
            continue
        if index.resolve(name):
            continue
        unknown.append(name)
    return {"verified": not unknown, "unknown_symbols": sorted(set(unknown)),
            "called": sorted(called), "defined": sorted(defined)}


def _extract_calls(code: str, language: str) -> list[str]:
    if language == "python":
        try:
            names = []
            for node in ast.walk(ast.parse(code)):
                if isinstance(node, ast.Call):
                    f = node.func
                    if isinstance(f, ast.Name):
                        names.append(f.id)
                    elif isinstance(f, ast.Attribute):
                        names.append(f.attr)
            return names
        except SyntaxError:
            pass
    return re.findall(r"([A-Za-z_][A-Za-z0-9_]*)\s*\(", code)


def _extract_defs(code: str, language: str) -> set[str]:
    if language == "python":
        try:
            out = set()
            for node in ast.walk(ast.parse(code)):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    out.add(node.name)
                elif isinstance(node, ast.Assign):
                    for t in node.targets:
                        if isinstance(t, ast.Name):
                            out.add(t.id)
            return out
        except SyntaxError:
            pass
    return set(re.findall(r"(?:function|const|let|var|def|class)\s+([A-Za-z_][A-Za-z0-9_]*)", code))


# ── helpers ────────────────────────────────────────────────────────────────────

def _strip_fences(text: str) -> str:
    m = re.search(r"```[a-zA-Z]*\n(.*?)```", text, re.DOTALL)
    return (m.group(1) if m else text).strip()


def _extract_json(text: str) -> dict:
    text = re.sub(r"```(?:json)?", "", text)
    s, e = text.find("{"), text.rfind("}")
    if s == -1 or e <= s:
        return {"raw": text[:200]}
    try:
        return json.loads(text[s:e + 1])
    except Exception:
        return {"raw": text[:200]}


def _tok(text: str) -> int:
    """Rough token estimate (~4 chars/token) — for logging without a tokenizer dep."""
    return max(1, len(text) // 4)
