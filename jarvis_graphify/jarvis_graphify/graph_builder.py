"""Assemble scanned + enriched nodes/edges into a serialisable graph dict."""
from __future__ import annotations
import json
from collections import defaultdict, deque
from .scanner import ScanResult, NodeKind

_KIND_COLORS: dict = {
    "project":  "#B07AA1",
    "package":  "#9C755F",
    "file":     "#4E79A7",
    "class":    "#F28E2B",
    "function": "#59A14F",
    "method":   "#76B7B2",
    "import":   "#E15759",
}

_KIND_SHAPES: dict = {
    "project":  "hexagon",
    "package":  "hexagon",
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


# ── Edge reasons ───────────────────────────────────────────────────────────

def _edge_reason(relation: str, src_label: str, dst_label: str,
                 dst_kind: str = "") -> str:
    """Human-readable reason why two nodes are connected."""
    if relation == "contains":
        return f"`{dst_label}` is defined inside `{src_label}` — structural ownership"
    if relation == "calls":
        if dst_kind == "class":
            return f"`{src_label}` instantiates/uses class `{dst_label}` as part of its logic"
        if dst_kind == "import":
            return f"`{src_label}` invokes the `{dst_label}` library to delegate work to it"
        return f"`{src_label}` calls `{dst_label}` during execution — it depends on `{dst_label}`'s result or side effects"
    if relation == "imports":
        return f"`{src_label}` imports the `{dst_label}` library to use its capabilities"
    if relation == "inherits":
        return f"`{src_label}` subclasses `{dst_label}` — it extends or overrides its behaviour"
    return f"`{src_label}` is connected to `{dst_label}` ({relation})"


# ── Structural impact ──────────────────────────────────────────────────────

def compute_impact_pct(nodes, edges) -> dict[str, int]:
    """% of code entities that transitively depend on each node.

    Dependency edges: A calls/imports/inherits B  ⇒  A depends on B.
    impact(B) = |transitive dependents of B| / |code nodes| × 100.
    Used both in enrichment prompts and rendered as the blast-radius badge."""
    rev: dict[str, list[str]] = defaultdict(list)
    for e in edges:
        src = e.source if hasattr(e, "source") else e["from"]
        dst = e.target if hasattr(e, "target") else e["to"]
        rel = e.relation if hasattr(e, "relation") else e["relation"]
        if rel in ("calls", "imports", "inherits"):
            rev[dst].append(src)          # dst ← depended on by src

    code_ids = [getattr(n, "id", None) or n["id"] for n in nodes
                if (getattr(n, "kind", None) or n.get("kind")) in
                ("file", "class", "function", "method")]
    total = max(len(code_ids), 1)

    impact: dict[str, int] = {}
    for n in nodes:
        nid = getattr(n, "id", None) or n["id"]
        seen: set[str] = set()
        stack = list(rev.get(nid, []))
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            stack.extend(rev.get(cur, []))
        impact[nid] = round(len(seen & set(code_ids)) * 100 / total)
    return impact


# ── Package hierarchy ──────────────────────────────────────────────────────

def _package_nodes_and_edges(result: ScanResult, project_name: str):
    """Synthesize project/package (folder) nodes so the graph mirrors the
    real directory structure: project → packages → subfolders → files."""
    pkg_nodes: list[dict] = []
    pkg_edges: list[tuple[str, str]] = []   # (parent_id, child_id)
    seen_pkgs: set[str] = set()

    root_id = "__project__"
    pkg_nodes.append({"id": root_id, "label": project_name, "kind": "project",
                      "file": "", "line": 0, "path": ""})

    file_nodes = [n for n in result.nodes if n.kind == "file"]
    for fn in file_nodes:
        parts = fn.file.split("/")
        parent = root_id
        for depth in range(len(parts) - 1):
            pkg_path = "/".join(parts[:depth + 1])
            pkg_id = "__pkg__" + pkg_path.replace("/", "_").replace(".", "_").lower()
            if pkg_id not in seen_pkgs:
                seen_pkgs.add(pkg_id)
                pkg_nodes.append({"id": pkg_id, "label": parts[depth] + "/",
                                  "kind": "package", "file": pkg_path, "line": 0,
                                  "path": pkg_path})
            pkg_edges.append((parent, pkg_id))
            parent = pkg_id
        pkg_edges.append((parent, fn.id))

    return pkg_nodes, pkg_edges


# ── Main builder ───────────────────────────────────────────────────────────

def build_graph(result: ScanResult, project_name: str = "project") -> dict:
    """Return a vis.js-compatible graph dict with nodes, edges, package
    hierarchy, entry/exit points, per-node connection reasons, and traversals."""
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

    # ── Package / folder hierarchy nodes (graph mirrors the project tree) ──
    pkg_nodes, pkg_edges = _package_nodes_and_edges(result, project_name)
    for p in pkg_nodes:
        vis_nodes.append({
            "id": p["id"], "label": p["label"], "kind": p["kind"],
            "file": p["file"], "line": 0, "summary": "", "enrich_error": "",
            "docstring": "", "color": _KIND_COLORS[p["kind"]],
            "shape": _KIND_SHAPES[p["kind"]],
            "size": 30 if p["kind"] == "project" else 22,
            "is_entry_point": False, "entry_point_type": "",
            "is_sensitive": False, "sensitive_meta": {},
            "title": (f"{p['kind']}: {p['label']}"), "lib_meta": {},
        })
    all_ids = {n["id"] for n in vis_nodes}

    vis_edges = []
    seen_edges: set[tuple] = set()

    def _add_edge(src: str, dst: str, relation: str):
        if src not in all_ids or dst not in all_ids:
            return
        key = (src, dst, relation)
        if key in seen_edges:
            return
        seen_edges.add(key)
        vis_edges.append({
            "from": src, "to": dst, "relation": relation,
            "color": {"color": _EDGE_COLORS.get(relation, "#888888"), "opacity": 0.7},
            "arrows": "to",
            "title": relation,
        })

    for parent, child in pkg_edges:
        _add_edge(parent, child, "contains")
    for e in result.edges:
        _add_edge(e.source, e.target, e.relation)

    node_map = {n["id"]: n for n in vis_nodes}

    # ── Per-node connections with reasons (both directions) ────────────────
    for n in vis_nodes:
        n["incoming"] = []   # who calls / contains / imports this node, and why
        n["outgoing"] = []   # what this node calls / contains / imports, and why
    for e in vis_edges:
        src, dst = node_map.get(e["from"]), node_map.get(e["to"])
        if not src or not dst:
            continue
        reason = _edge_reason(e["relation"], src["label"], dst["label"], dst.get("kind", ""))
        src["outgoing"].append({"id": dst["id"], "label": dst["label"],
                                "kind": dst["kind"], "relation": e["relation"],
                                "reason": reason})
        dst["incoming"].append({"id": src["id"], "label": src["label"],
                                "kind": src["kind"], "relation": e["relation"],
                                "reason": reason})

    # ── Traversals + exit points (execution flow, imports excluded) ────────
    flow_edges = [e for e in vis_edges
                  if e["relation"] in ("calls", "contains")
                  and not e["from"].startswith(("__pkg__", "__project__"))
                  and not e["to"].startswith(("__pkg__", "__project__"))]
    traversals = compute_traversals(entry_point_ids, flow_edges)

    call_out = {e["from"] for e in vis_edges if e["relation"] == "calls"
                and node_map.get(e["to"], {}).get("kind") != "import"}
    reachable: set = set()
    for path in traversals.values():
        reachable.update(path)
    exit_point_ids = [
        nid for nid in reachable
        if node_map.get(nid, {}).get("kind") in ("function", "method")
        and nid not in call_out
    ]
    for nid in exit_point_ids:
        node_map[nid]["is_exit_point"] = True
    for n in vis_nodes:
        n.setdefault("is_exit_point", False)

    # ── Structural impact % (blast radius) ──────────────────────────────────
    impact = compute_impact_pct(vis_nodes, vis_edges)
    for n in vis_nodes:
        n["impact_pct"] = impact.get(n["id"], 0)

    # ── Package/project auto-summaries + traversal starting point ──────────
    contains_kids: dict[str, list[str]] = defaultdict(list)
    for e in vis_edges:
        if e["relation"] == "contains":
            contains_kids[e["from"]].append(e["to"])

    def _subtree(nid: str) -> list[str]:
        out, stack = [], list(contains_kids.get(nid, []))
        while stack:
            cur = stack.pop()
            out.append(cur)
            stack.extend(contains_kids.get(cur, []))
        return out

    for n in vis_nodes:
        if n["kind"] not in ("project", "package"):
            continue
        desc = [node_map[d] for d in _subtree(n["id"]) if d in node_map]
        kinds = defaultdict(int)
        for d in desc:
            kinds[d["kind"]] += 1
        entries = [d for d in desc if d.get("is_entry_point")]
        entries.sort(key=lambda d: (d["kind"] != "function", d["label"]))
        parts = []
        if kinds.get("package"):
            parts.append(f"{kinds['package']} subfolder(s)")
        if kinds.get("file"):
            parts.append(f"{kinds['file']} file(s)")
        n_ent = kinds.get("class", 0) + kinds.get("function", 0) + kinds.get("method", 0)
        if n_ent:
            parts.append(f"{n_ent} code entities")
        label = "Project root" if n["kind"] == "project" else "Folder"
        auto = f"{label} with " + (", ".join(parts) if parts else "no scanned content") + "."
        if entries:
            n["start_here"] = {"id": entries[0]["id"], "label": entries[0]["label"],
                               "file": entries[0].get("file", "")}
            auto += f" Start traversing at ⭐ {entries[0]['label']}."
        if not n.get("summary"):
            n["summary"] = auto

    sensitive_ids = [n["id"] for n in vis_nodes if n.get("is_sensitive")]

    return {
        "nodes": vis_nodes,
        "edges": vis_edges,
        "entry_points": entry_point_ids,
        "exit_points": exit_point_ids,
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
