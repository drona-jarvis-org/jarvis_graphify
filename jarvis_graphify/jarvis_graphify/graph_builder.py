"""Assemble scanned + enriched nodes/edges into a serialisable graph dict."""
from __future__ import annotations
import json
from collections import defaultdict, deque
from .scanner import ScanResult, NodeKind

_KIND_COLORS: dict[NodeKind, str] = {
    "file":     "#4E79A7",
    "class":    "#F28E2B",
    "function": "#59A14F",
    "method":   "#76B7B2",
    "import":   "#E15759",
}

_KIND_SHAPES: dict[NodeKind, str] = {
    "file":     "box",
    "class":    "ellipse",
    "function": "dot",
    "method":   "dot",
    "import":   "diamond",
}

_ENTRY_POINT_COLOR = "#FFD700"   # gold — entry points stand out
_ENTRY_POINT_SHAPE = "star"

_SENSITIVE_COLOR = "#FF2222"   # all sensitive files — single high-risk red

_EDGE_COLORS: dict[str, str] = {
    "contains": "#555577",
    "imports":  "#E15759",
    "calls":    "#59A14F",
    "inherits": "#F28E2B",
}


# ── Traversal ──────────────────────────────────────────────────────────────

def _build_adjacency(edges: list[dict]) -> dict[str, list[str]]:
    """Build a forward adjacency map from edge dicts (from → to)."""
    adj: dict[str, list[str]] = defaultdict(list)
    for e in edges:
        adj[e["from"]].append(e["to"])
    return adj


def _bfs_traversal(start_id: str, adj: dict[str, list[str]], max_depth: int = 6) -> list[str]:
    """BFS from start_id up to max_depth hops; returns ordered list of node ids."""
    visited: list[str] = []
    seen: set[str] = {start_id}
    queue: deque[tuple[str, int]] = deque([(start_id, 0)])
    while queue:
        nid, depth = queue.popleft()
        visited.append(nid)
        if depth >= max_depth:
            continue
        for nbr in adj.get(nid, []):
            if nbr not in seen:
                seen.add(nbr)
                queue.append((nbr, depth + 1))
    return visited


def compute_traversals(entry_ids: list[str], edges: list[dict]) -> dict[str, list[str]]:
    """Return {entry_id: [ordered node ids reachable from it]}."""
    adj = _build_adjacency(edges)
    return {eid: _bfs_traversal(eid, adj) for eid in entry_ids}


# ── Main builder ───────────────────────────────────────────────────────────

def build_graph(result: ScanResult) -> dict:
    """Return a vis.js-compatible graph dict with nodes, edges, entry points, and traversals."""
    node_ids = {n.id for n in result.nodes}

    vis_nodes = []
    entry_point_ids: list[str] = []

    for n in result.nodes:
        # parse library metadata if present (kept for future vuln enrichment)
        lib_meta: dict = {}
        if n.kind == "import" and n.source_snippet:
            try:
                lib_meta = json.loads(n.source_snippet)
            except Exception:
                pass

        # build tooltip title from summary sections
        title = _format_title(n)

        # sensitive data metadata
        sensitive_meta = getattr(n, "sensitive_meta", {}) or {}
        is_sensitive = bool(sensitive_meta.get("is_sensitive"))
        worst_severity = sensitive_meta.get("worst_severity", "")

        # colour + shape — sensitive overrides kind colour; entry point overrides all
        if n.is_entry_point:
            color = _ENTRY_POINT_COLOR
            shape = _ENTRY_POINT_SHAPE
            entry_point_ids.append(n.id)
        elif is_sensitive:
            color = _SENSITIVE_COLOR
            shape = _KIND_SHAPES.get(n.kind, "dot")
        else:
            color = _KIND_COLORS.get(n.kind, "#BAB0AC")
            shape = _KIND_SHAPES.get(n.kind, "dot")

        vis_nodes.append({
            "id": n.id,
            "label": n.label,
            "kind": n.kind,
            "file": n.file,
            "line": n.line,
            "summary": n.summary,
            "enrich_error": getattr(n, "enrich_error", ""),
            "docstring": n.docstring,
            "color": color,
            "shape": shape,
            "size": 26 if n.is_entry_point else (20 if n.kind == "file" else 14),
            "is_entry_point": n.is_entry_point,
            "entry_point_type": n.entry_point_type,
            "is_sensitive": is_sensitive,
            "sensitive_meta": sensitive_meta,
            "title": title,
            "lib_meta": lib_meta,
        })

    vis_edges = []
    seen_edges: set[tuple] = set()
    for e in result.edges:
        if e.source not in node_ids or e.target not in node_ids:
            continue
        key = (e.source, e.target, e.relation)
        if key in seen_edges:
            continue
        seen_edges.add(key)
        vis_edges.append({
            "from": e.source,
            "to": e.target,
            "relation": e.relation,
            "color": {"color": _EDGE_COLORS.get(e.relation, "#888888"), "opacity": 0.7},
            "arrows": "to",
            "title": e.relation,
        })

    traversals = compute_traversals(entry_point_ids, vis_edges)

    sensitive_ids = [n["id"] for n in vis_nodes if n.get("is_sensitive")]

    return {
        "nodes": vis_nodes,
        "edges": vis_edges,
        "entry_points": entry_point_ids,
        "traversals": traversals,
        "sensitive_files": sensitive_ids,
    }


def _format_title(n) -> str:
    """Build the hover tooltip from structured summary sections."""
    if not n.summary:
        if getattr(n, "enrich_error", ""):
            return f"{n.label}\n⚠ Enrichment failed — check LLM backend"
        return n.label

    # Parse labelled sections (WHAT / WHY / IMPACT / EXTEND / DECAY / VULNERABILITIES)
    sections: list[str] = []
    for line in n.summary.splitlines():
        stripped = line.strip()
        if stripped:
            sections.append(stripped)
    return "\n".join(sections) if sections else n.label
