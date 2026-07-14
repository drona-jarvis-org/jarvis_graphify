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

from .query import GraphIndex
from .config import load_gate_config
from .embeddings import embed_text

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
}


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
                result = self.dispatch(name, params.get("arguments", {}))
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
