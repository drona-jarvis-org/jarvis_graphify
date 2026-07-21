"""Assemble scanned + enriched nodes/edges into a serialisable graph dict."""
from __future__ import annotations
import json
import re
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

    # Folders / project inherit the highest impact inside their subtree —
    # a folder is at least as critical as the most depended-on thing in it.
    kids: dict[str, list[str]] = defaultdict(list)
    for e in edges:
        src = e.source if hasattr(e, "source") else e["from"]
        dst = e.target if hasattr(e, "target") else e["to"]
        rel = e.relation if hasattr(e, "relation") else e["relation"]
        if rel == "contains":
            kids[src].append(dst)

    def _subtree_max(nid: str, seen: set) -> int:
        best = impact.get(nid, 0)
        for c in kids.get(nid, []):
            if c not in seen:
                seen.add(c)
                best = max(best, _subtree_max(c, seen))
        return best

    for n in nodes:
        kind = getattr(n, "kind", None) or (n.get("kind") if isinstance(n, dict) else None)
        if kind in ("package", "project"):
            nid = getattr(n, "id", None) or n["id"]
            impact[nid] = _subtree_max(nid, {nid})
    return impact


# ── Summary sections ────────────────────────────────────────────────────────

SECTION_KEYS = ("WHAT", "WHY", "IMPACT", "VULNERABILITIES", "EXTEND", "DECAY")
_SECTION_RE = re.compile(
    r"^(WHAT|WHY|IMPACT|VULNERABILITIES|EXTEND|DECAY):\s*(.*)", re.IGNORECASE)


def dedup_text(text: str) -> str:
    """Collapse repeated sentences/clauses a model sometimes emits (e.g. the same
    paragraph 3x). Keeps first occurrence + order; matches on normalized text so
    trivial whitespace differences still dedup. Conservative: only drops EXACT
    repeats of non-trivial (>25 char) sentences."""
    if not text or len(text) < 40:
        return text
    # split into sentences while keeping delimiters
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    seen, out = set(), []
    for p in parts:
        key = re.sub(r"\s+", " ", p.strip().lower())
        if len(key) > 25 and key in seen:
            continue
        if len(key) > 25:
            seen.add(key)
        out.append(p.strip())
    result = " ".join(out)
    # also catch whole-string N-times repetition (no sentence delimiters)
    n = len(result)
    for k in (2, 3, 4):
        if n % k == 0:
            chunk = result[: n // k]
            if chunk * k == result and len(chunk) > 25:
                return chunk.strip()
    return result


def dedup_node(n: dict) -> None:
    """Apply dedup_text to a node's summary + every section value, in place."""
    if n.get("summary"):
        n["summary"] = dedup_text(n["summary"])
    secs = n.get("sections")
    if isinstance(secs, dict):
        n["sections"] = {k: dedup_text(v) if isinstance(v, str) else v
                         for k, v in secs.items()}


def parse_sections(text: str) -> dict[str, str]:
    """Split a summary into its labelled sections (lower-case keys)."""
    if not text:
        return {}
    sections: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        stripped = line.strip()
        m = _SECTION_RE.match(stripped)
        if m:
            current = m.group(1).lower()
            sections[current] = [m.group(2)] if m.group(2) else []
        elif current and stripped:
            sections[current].append(stripped)
    if not sections and text.strip():
        return {"what": text.strip()}
    return {k: " ".join(v).strip() for k, v in sections.items() if v}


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
            "size": (30 if n.kind == "project" else 22 if n.kind == "package"
                     else 26 if n.is_entry_point else 20 if n.kind == "file" else 14),
            "is_entry_point": n.is_entry_point,
            "entry_point_type": n.entry_point_type,
            "is_sensitive": is_sensitive,
            "sensitive_meta": sensitive_meta,
            "title": title,
            "lib_meta": lib_meta,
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
        if entries:
            n["start_here"] = {"id": entries[0]["id"], "label": entries[0]["label"],
                               "file": entries[0].get("file", "")}
        n["_desc_stats"] = {
            "kinds": dict(kinds),
            "files": [d["label"] for d in desc if d["kind"] == "file"][:8],
            "sensitive": [d["label"] for d in desc if d.get("is_sensitive")],
            "vuln_libs": [d["label"] for d in desc if d["kind"] == "import"
                          and (d.get("lib_meta") or {}).get("osv_vuln_count")],
        }

    # ── Structured sections on EVERY node (also stored in graph.json) ───────
    # what / why / impact / vulnerabilities (+ extend / decay) as separate
    # fields, with the measured impact % guaranteed inside IMPACT, and
    # deterministic fallbacks so folders/files always have all four sections.
    for n in vis_nodes:
        secs = parse_sections(n.get("summary", ""))
        pct = n.get("impact_pct", 0)
        stats = n.pop("_desc_stats", None)

        if n["kind"] in ("project", "package") and stats:
            k = stats["kinds"]
            n_ent = k.get("class", 0) + k.get("function", 0) + k.get("method", 0)
            label = "the project root" if n["kind"] == "project" else f"the `{n['file']}/` folder"
            contents = ", ".join(x for x in (
                f"{k['package']} subfolder(s)" if k.get("package") else "",
                f"{k['file']} file(s)" if k.get("file") else "",
                f"{n_ent} code entities" if n_ent else "") if x) or "no scanned content"
            key_files = ", ".join(stats["files"]) if stats["files"] else ""
            secs.setdefault("what",
                            f"Contains {contents}" + (f" — key files: {key_files}." if key_files else "."))
            secs.setdefault("why",
                            f"Groups this part of the codebase as {label}, keeping related "
                            "modules together in the project structure.")
            secs.setdefault("impact",
                            "Removing or breaking this folder takes down everything defined inside it"
                            + (f", including entry point ⭐ {n['start_here']['label']}" if n.get("start_here") else "") + ".")
            vuln_bits = []
            if stats["sensitive"]:
                vuln_bits.append("contains sensitive file(s): " + ", ".join(stats["sensitive"]))
            if stats["vuln_libs"]:
                vuln_bits.append("uses libraries with known OSV vulnerabilities: " + ", ".join(stats["vuln_libs"]))
            secs.setdefault("vulnerabilities",
                            ("⚠ " + "; ".join(vuln_bits) + ".") if vuln_bits
                            else "No sensitive files or vulnerable libraries detected inside this folder.")
            if n.get("start_here") and "Start traversing" not in secs.get("what", ""):
                secs["what"] += f" Start traversing at ⭐ {n['start_here']['label']}."

        if n["kind"] == "file" and n.get("is_sensitive"):
            if not secs.get("vulnerabilities"):
                finds = (n.get("sensitive_meta") or {}).get("findings", [])
                secs["vulnerabilities"] = "⚠ Sensitive content detected: " + \
                    "; ".join(f["description"] for f in finds[:4])
            secs.setdefault("what", "Non-code configuration/credential file tracked "
                                    "for sensitive-data protection.")
            secs.setdefault("why", "Holds runtime configuration or secrets the "
                                   "application needs; kept out of source logic.")
            secs.setdefault("impact", "Leaking or corrupting this file compromises "
                                      "credentials/config for every flow that uses them.")

        # Guarantee the measured % inside IMPACT for every node that has one
        if pct > 0 and n["kind"] not in ("project",):
            impact_note = f"Roughly ~{pct}% of the codebase depends on this node."
            if "impact" not in secs:
                secs["impact"] = impact_note
            elif "%" not in secs["impact"]:
                secs["impact"] = secs["impact"].rstrip(".") + f". {impact_note}"

        n["sections"] = secs
        # keep `summary` in sync so search/snippets/older tooling keep working
        if secs and not n.get("summary"):
            n["summary"] = "\n".join(f"{k.upper()}: {v}" for k, v in secs.items())
        dedup_node(n)   # collapse any repeated sentences the model emitted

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
