"""jarvis-graphify MCP server — exposes the knowledge graph as callable tools.

Speaks MCP (JSON-RPC 2.0 over stdio) with zero third-party deps, so any MCP
client — Claude Code, Cursor, Codex — can query the graph structurally instead
of grepping source. Each tool returns compact JSON derived from graph.json:
the agent spends ~200 tokens and gets a provably-correct answer.

Register (Claude Code example, in the project or user mcp config):
  { "mcpServers": { "jarvis-graphify": {
      "command": "jarvis-graphify", "args": ["serve-mcp", "."] } } }
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .config import load_gate_config, load_settings_mode
from .embeddings import embed_text
from .gateway import assess_plan, draft_code
from .genlog import is_logging_enabled, log_generation, log_utilization
from .metadata import load_project_meta
from .query import GraphIndex

PROTOCOL_VERSION = "2024-11-05"

# name → (description, {param: description})
_TOOLS = {
    "find_symbol":     ("Search the codebase by meaning or keyword; returns the most "
                        "relevant nodes with their WHAT summary.", {"query": "what to look for"}),
    "who_calls":       ("Who calls / references a symbol (direct callers + transitive count).",
                        {"symbol": "function/method/class/file name"}),
    "calls":           ("What a symbol calls or uses (its outgoing dependencies).",
                        {"symbol": "function/method/class/file name"}),
    "impact_of":       ("Blast radius of a symbol: % of code depending on it, dependents, "
                        "reachable entry points, and whether it reaches sensitive files.",
                        {"symbol": "function/method/class/file name"}),
    "flow_from":       ("Execution flow from an entry point to its exit points, step by step.",
                        {"entry": "entry-point name (e.g. main)"}),
    "node_detail":     ("Full record for a node: WHAT/WHY/IMPACT/VULNERABILITIES sections, "
                        "connections, impact %, and library intel.",
                        {"symbol": "function/method/class/file/library name"}),
    "security_report": ("All sensitive files and libraries with known vulnerabilities.", {}),
    "lib_risk":        ("Live risk profile for a library: latest version, age, OSV vulns "
                        "and their fixed-in versions.", {"name": "library name"}),
    "assess_plan":     ("Drift check BEFORE coding: does the plan actually serve the query? "
                        "Graph signals (unknown targets, blast radius) + a short LLM verdict. "
                        "Call this before draft_code or before writing code yourself.",
                        {"intent": "the user's request", "steps": "planned steps/targets, comma-separated"}),
    "draft_code":      ("Delegate output-heavy code generation to the configured custom model "
                        "(jarvis_server/litellm/ollama), grounded with real signatures and "
                        "verified against the graph (hallucinated symbols rejected + retried). "
                        "Use for mechanical/bulk code; keep hard logic in your own model.",
                        {"plan": "precise implementation plan", "targets": "symbols/files it touches, comma-separated",
                         "language": "python|js|… (default python)"}),
}

# tools that call the LLM — only usable in custom_intelligence mode
_LLM_TOOLS = {"assess_plan", "draft_code"}


def _schema(params: dict) -> dict:
    return {"type": "object",
            "properties": {k: {"type": "string", "description": v} for k, v in params.items()},
            "required": list(params.keys())}


class _Server:
    def __init__(self, out_dir: Path, root: Path):
        self.out_dir = out_dir
        self.root = root
        self.index: GraphIndex | None = None
        self.llm_cfg: dict | None = None

    def _load(self) -> GraphIndex:
        # reload each call is cheap and keeps answers fresh across rescans
        self.index = GraphIndex.load(self.out_dir)
        if self.llm_cfg is None:
            try:
                self.llm_cfg = load_gate_config(self.root)
            except Exception:
                self.llm_cfg = {}
        return self.index

    def _log_util(self, name: str, args: dict, result: dict) -> None:
        """Log this tool call to the Jarvis server (utilization audit) when a
        server target is configured. draft_code already logs its own generation
        record, so skip it here to avoid double-counting."""
        if name == "draft_code":
            return
        backend = (self.llm_cfg or {}).get("backend", "")
        if not is_logging_enabled(backend):
            return
        try:
            meta = load_project_meta(self.root, self.out_dir)
            n_matches = len(result.get("matches", [])) if isinstance(result, dict) else 0
            log_utilization(self.out_dir, meta, {
                "kind": "query",
                "tool": name,
                "query": args.get("query") or args.get("symbol") or args.get("entry")
                         or args.get("name") or args.get("intent") or "",
                "client": args.get("_client", "mcp"),
                "result_count": n_matches,
                "error": bool(isinstance(result, dict) and result.get("error")),
            })
        except Exception:
            pass

    @staticmethod
    def _split(v) -> list[str]:
        if isinstance(v, list):
            return [str(x).strip() for x in v if str(x).strip()]
        return [p.strip() for p in str(v or "").split(",") if p.strip()]

    def dispatch(self, name: str, args: dict) -> dict:
        idx = self._load()
        if name == "find_symbol":
            q = args.get("query", "")
            qvec = embed_text(self.llm_cfg, q) if self.llm_cfg else None
            return idx.find_symbol(q, query_vector=qvec)
        if name == "who_calls":       return idx.who_calls(args.get("symbol", ""))
        if name == "calls":           return idx.calls(args.get("symbol", ""))
        if name == "impact_of":       return idx.impact_of(args.get("symbol", ""))
        if name == "flow_from":       return idx.flow_from(args.get("entry", ""))
        if name == "node_detail":     return idx.node_detail(args.get("symbol", ""))
        if name == "security_report": return idx.security_report()
        if name == "lib_risk":        return idx.lib_risk(args.get("name", ""))

        # ── LLM gateway tools (custom_intelligence only) ──────────────────────
        mode = load_settings_mode(self.root)
        backend = (self.llm_cfg or {}).get("backend", "")
        if name == "assess_plan":
            return assess_plan(idx, self.llm_cfg, mode,
                               args.get("intent", ""), self._split(args.get("steps")))
        if name == "draft_code":
            targets = self._split(args.get("targets"))
            result = draft_code(idx, self.llm_cfg, mode, args.get("plan", ""),
                                targets, language=args.get("language", "python"))
            # generation logging — jarvis_server mode only
            if is_logging_enabled(backend) and "code" in result:
                try:
                    meta = load_project_meta(self.root, self.out_dir)
                    log_generation(self.out_dir, meta, {
                        "client": args.get("_client", "mcp"),
                        "plan_summary": args.get("plan", "")[:200],
                        "targets": targets,
                        "generation_tokens_est": result.get("generation_tokens_est", 0),
                        "attempts": result.get("attempts", 1),
                        "verified": result.get("verified", False),
                        "unknown_symbols": result.get("unknown_symbols", []),
                    })
                    result["logged"] = True
                except Exception:
                    pass
            return result
        return {"error": f"unknown tool {name!r}"}

    # ── JSON-RPC plumbing ──────────────────────────────────────────────────
    def handle(self, msg: dict) -> dict | None:
        mid = msg.get("id")
        method = msg.get("method", "")
        if method == "initialize":
            return _ok(mid, {
                "protocolVersion": PROTOCOL_VERSION,
                "serverInfo": {"name": "jarvis-graphify", "version": _version()},
                "capabilities": {"tools": {}},
            })
        if method in ("notifications/initialized", "initialized"):
            return None  # notification — no response
        if method == "tools/list":
            return _ok(mid, {"tools": [
                {"name": n, "description": d, "inputSchema": _schema(p)}
                for n, (d, p) in _TOOLS.items()]})
        if method == "tools/call":
            params = msg.get("params", {})
            name = params.get("name", "")
            if name not in _TOOLS:
                return _err(mid, -32602, f"unknown tool {name!r}")
            try:
                args = params.get("arguments", {})
                result = self.dispatch(name, args)
                self._log_util(name, args, result)   # utilization audit → Jarvis server
                return _ok(mid, {"content": [
                    {"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=1)}]})
            except Exception as exc:
                return _err(mid, -32603, f"{type(exc).__name__}: {exc}")
        if method == "ping":
            return _ok(mid, {})
        return _err(mid, -32601, f"method not found: {method}")


def _ok(mid, result):  return {"jsonrpc": "2.0", "id": mid, "result": result}
def _err(mid, code, m): return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": m}}


def _version() -> str:
    from . import __version__
    return __version__


def serve(out_dir: Path, root: Path) -> int:
    """Blocking stdio loop: read one JSON-RPC message per line, write one reply."""
    if not (out_dir / "graph.json").exists():
        print(f"error: {out_dir/'graph.json'} not found — run a scan first: jarvis-graphify .",
              file=sys.stderr)
        return 1
    srv = _Server(out_dir, root)
    print(f"jarvis-graphify MCP server ready ({out_dir/'graph.json'}) — {len(_TOOLS)} tools",
          file=sys.stderr)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        reply = srv.handle(msg)
        if reply is not None:
            sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0
