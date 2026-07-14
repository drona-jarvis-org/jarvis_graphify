"""GraphIndex — the shared query engine over graph.json.

Backs the MCP server, the `ask` / `find` CLI commands, and any future consumer.
Loads graph.json once, indexes it in memory, and answers both:

  • STRUCTURAL queries — who_calls, impact_of, flow_from, security_report,
    lib_risk, node_detail  (walk the graph edges — exact, deterministic)
  • MEANING queries — find_symbol  (cosine over graph_embeddings.json when
    present, else keyword fallback)

Every answer is small and JSON-serialisable so an AI agent spends ~200 tokens,
not 20k, and gets a provably-correct result instead of a grep guess.
"""
from __future__ import annotations
import json
import math
from pathlib import Path

_SYNTH = ("__pkg__", "__project__")


class GraphIndex:
    def __init__(self, graph: dict, embeddings: dict | None = None):
        self.graph = graph
        self.nodes: dict[str, dict] = {n["id"]: n for n in graph.get("nodes", [])}
        self.embeddings = embeddings or {}

        # name → [ids]  (bare symbol name, e.g. get_user → UserService.get_user())
        self.by_name: dict[str, list[str]] = {}
        for n in graph.get("nodes", []):
            for key in self._name_keys(n):
                self.by_name.setdefault(key.lower(), []).append(n["id"])

        self.entry_points = graph.get("entry_points", [])
        self.exit_points = graph.get("exit_points", [])
        self.traversals = graph.get("traversals", {})

    # ── loading ────────────────────────────────────────────────────────────
    @classmethod
    def load(cls, out_dir: Path) -> "GraphIndex":
        graph = json.loads((out_dir / "graph.json").read_text(encoding="utf-8"))
        emb_path = out_dir / "graph_embeddings.json"
        emb = None
        if emb_path.exists():
            try:
                emb = json.loads(emb_path.read_text(encoding="utf-8")).get("vectors")
            except Exception:
                emb = None
        return cls(graph, emb)

    @staticmethod
    def _name_keys(n: dict) -> list[str]:
        keys = [n["label"]]
        bare = n["label"].rstrip("()").split(".")[-1]
        keys.append(bare)
        if n.get("file"):
            keys.append(n["file"])
            keys.append(n["file"].split("/")[-1])
        return keys

    # ── resolution ───────────────────────────────────────────────────────────
    def resolve(self, symbol: str) -> list[str]:
        """Symbol name / label / file → matching node ids."""
        s = symbol.strip().lower()
        if s in self.nodes:
            return [s]
        if s in self.by_name:
            return self.by_name[s]
        # substring fallback
        return [n["id"] for n in self.nodes.values()
                if s in n["label"].lower() or s in (n.get("file", "").lower())][:10]

    def _brief(self, nid: str) -> dict:
        n = self.nodes.get(nid, {})
        return {"id": nid, "label": n.get("label", nid), "kind": n.get("kind", ""),
                "file": n.get("file", ""), "line": n.get("line", 0)}

    # ── structural queries ────────────────────────────────────────────────────
    def who_calls(self, symbol: str) -> dict:
        """Direct + transitive callers/referencers of a symbol."""
        ids = self.resolve(symbol)
        if not ids:
            return {"error": f"no node matches {symbol!r}"}
        out = []
        for nid in ids:
            n = self.nodes[nid]
            direct = [{**self._brief(x["id"]), "relation": x["relation"], "reason": x.get("reason", "")}
                      for x in n.get("incoming", []) if not x["id"].startswith(_SYNTH)]
            out.append({**self._brief(nid),
                        "direct_callers": direct,
                        "transitive_dependent_count": len(self._transitive(nid, "incoming"))})
        return {"matches": out}

    def calls(self, symbol: str) -> dict:
        """What a symbol calls / uses (outgoing)."""
        ids = self.resolve(symbol)
        if not ids:
            return {"error": f"no node matches {symbol!r}"}
        out = []
        for nid in ids:
            n = self.nodes[nid]
            outgoing = [{**self._brief(x["id"]), "relation": x["relation"], "reason": x.get("reason", "")}
                        for x in n.get("outgoing", []) if not x["id"].startswith(_SYNTH)]
            out.append({**self._brief(nid), "calls": outgoing})
        return {"matches": out}

    def _transitive(self, nid: str, direction: str) -> set[str]:
        seen: set[str] = set()
        stack = [x["id"] for x in self.nodes.get(nid, {}).get(direction, [])
                 if not x["id"].startswith(_SYNTH)]
        while stack:
            cur = stack.pop()
            if cur in seen or cur.startswith(_SYNTH):
                continue
            seen.add(cur)
            stack += [x["id"] for x in self.nodes.get(cur, {}).get(direction, [])]
        return seen

    def impact_of(self, symbol: str) -> dict:
        """Blast radius: % of code depending on this, dependents, sensitive reach."""
        ids = self.resolve(symbol)
        if not ids:
            return {"error": f"no node matches {symbol!r}"}
        out = []
        for nid in ids:
            n = self.nodes[nid]
            deps = self._transitive(nid, "incoming")
            reaches = self._transitive(nid, "outgoing")
            sensitive = [self.nodes[d]["label"] for d in reaches
                         if self.nodes.get(d, {}).get("is_sensitive")]
            entry_hits = [self.nodes[d]["label"] for d in deps
                          if self.nodes.get(d, {}).get("is_entry_point")]
            out.append({
                **self._brief(nid),
                "impact_pct": n.get("impact_pct", 0),
                "direct_caller_count": len([x for x in n.get("incoming", [])
                                            if not x["id"].startswith(_SYNTH)]),
                "transitive_dependents": sorted(self.nodes[d]["label"] for d in deps)[:20],
                "reachable_entry_points": entry_hits,
                "reaches_sensitive": sensitive,
                "impact_summary": (self.nodes[nid].get("sections") or {}).get("impact", ""),
            })
        return {"matches": out}

    def flow_from(self, entry: str) -> dict:
        """Execution path from an entry point to its exits."""
        ids = self.resolve(entry)
        eid = next((i for i in ids if i in self.traversals), ids[0] if ids else None)
        if not eid or eid not in self.traversals:
            return {"error": f"{entry!r} is not a known entry point",
                    "available_entry_points": [self.nodes[e]["label"] for e in self.entry_points]}
        path = [self._brief(nid) | {"is_exit": nid in self.exit_points}
                for nid in self.traversals[eid]]
        return {"entry": self._brief(eid), "steps": path}

    def node_detail(self, symbol: str) -> dict:
        """Full record for a node: sections, connections, impact, lib intel."""
        ids = self.resolve(symbol)
        if not ids:
            return {"error": f"no node matches {symbol!r}"}
        out = []
        for nid in ids[:5]:
            n = self.nodes[nid]
            out.append({
                **self._brief(nid),
                "sections": n.get("sections", {}),
                "impact_pct": n.get("impact_pct", 0),
                "is_entry_point": n.get("is_entry_point", False),
                "is_exit_point": n.get("is_exit_point", False),
                "is_sensitive": n.get("is_sensitive", False),
                "incoming": [self._brief(x["id"]) | {"relation": x["relation"]}
                             for x in n.get("incoming", []) if not x["id"].startswith(_SYNTH)][:15],
                "outgoing": [self._brief(x["id"]) | {"relation": x["relation"]}
                             for x in n.get("outgoing", []) if not x["id"].startswith(_SYNTH)][:15],
                "lib_meta": n.get("lib_meta", {}),
            })
        return {"matches": out}

    def security_report(self) -> dict:
        """All sensitive files + libraries with known vulnerabilities."""
        sensitive = [{**self._brief(n["id"]),
                      "findings": (n.get("sensitive_meta") or {}).get("findings", [])}
                     for n in self.nodes.values() if n.get("is_sensitive")]
        vuln_libs = []
        for n in self.nodes.values():
            m = n.get("lib_meta") or {}
            if m.get("osv_vuln_count"):
                vuln_libs.append({
                    "library": n["label"], "latest_version": m.get("latest_version", ""),
                    "vuln_count": m["osv_vuln_count"],
                    "vulns": [{"id": v["id"], "fixed_in": v.get("fixed_in", "")}
                              for v in m.get("osv_vulns", [])[:5]],
                })
        return {"sensitive_files": sensitive, "vulnerable_libraries": vuln_libs,
                "sensitive_count": len(sensitive), "vulnerable_library_count": len(vuln_libs)}

    def lib_risk(self, name: str) -> dict:
        ids = [i for i in self.resolve(name) if self.nodes[i]["kind"] == "import"]
        if not ids:
            return {"error": f"no library node matches {name!r}"}
        n = self.nodes[ids[0]]
        return {**self._brief(n["id"]), "lib_meta": n.get("lib_meta", {}),
                "sections": n.get("sections", {}),
                "used_by": [self._brief(x["id"])["label"] for x in n.get("incoming", [])][:20]}

    # ── semantic / keyword search ──────────────────────────────────────────────
    def find_symbol(self, query: str, top_k: int = 8, query_vector: list | None = None) -> dict:
        """Meaning-based search when embeddings + query_vector are available;
        otherwise keyword scoring over label + summary."""
        if query_vector and self.embeddings:
            scored = []
            for nid, vec in self.embeddings.items():
                if nid in self.nodes:
                    scored.append((self._cosine(query_vector, vec), nid))
            scored.sort(reverse=True)
            hits = [{**self._brief(nid), "score": round(s, 3),
                     "what": (self.nodes[nid].get("sections") or {}).get("what", "")[:200]}
                    for s, nid in scored[:top_k]]
            return {"mode": "semantic", "query": query, "matches": hits}

        # keyword fallback
        q = query.lower()
        terms = [t for t in q.replace("?", " ").split() if len(t) > 2]
        scored = []
        for n in self.nodes.values():
            hay = (n["label"] + " " + n.get("file", "") + " " +
                   json.dumps(n.get("sections", {}))).lower()
            score = sum(hay.count(t) for t in terms) + (5 if q in n["label"].lower() else 0)
            if score:
                scored.append((score, n["id"]))
        scored.sort(reverse=True)
        hits = [{**self._brief(nid), "score": s,
                 "what": (self.nodes[nid].get("sections") or {}).get("what", "")[:200]}
                for s, nid in scored[:top_k]]
        return {"mode": "keyword", "query": query, "matches": hits}

    @staticmethod
    def _cosine(a: list, b: list) -> float:
        if len(a) != len(b):
            return -1.0
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a)) or 1.0
        nb = math.sqrt(sum(y * y for y in b)) or 1.0
        return dot / (na * nb)
