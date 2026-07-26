"""Incremental graph update — only re-enrich nodes in new or modified files."""
from __future__ import annotations
import json
from pathlib import Path
from .scanner import scan_directory, _CODE_EXTENSIONS, _IGNORE_DIRS
from .enricher import enrich_nodes
from .graph_builder import build_graph
from .renderer import write_graph_json, write_graph_html, write_graph_understanding

OUT_DIR = "jarvis-graphify-out"


def get_changed_files(root: Path, graph_json_path: Path) -> set[str] | None:
    """Return set of relative file paths modified after graph.json, or None if no graph exists."""
    if not graph_json_path.exists():
        return None
    graph_mtime = graph_json_path.stat().st_mtime
    changed: set[str] = set()
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() not in _CODE_EXTENSIONS:
            continue
        if any(part in _IGNORE_DIRS or part.endswith(".egg-info") for part in path.parts):
            continue
        if path.stat().st_mtime > graph_mtime:
            try:
                rel = str(path.relative_to(root))
            except ValueError:
                rel = str(path)
            changed.add(rel)
    return changed


def update_graph(root: Path, out_dir: Path, config: dict, exclusions: dict,
                 verbose: bool = False, force_libraries: bool = False,
                 enrich: bool = True, concurrency: int = 10) -> tuple[object, set[str], int]:
    """Incrementally update the graph — only re-enrich new/modified nodes.

    With enrich=False (AI-assisted modes) existing summaries are still reused,
    but new/changed nodes are left empty for the AI assistant to fill in.
    Returns (ScanResult, changed_files_set, n_enriched).
    """
    graph_json_path = out_dir / "graph.json"

    # Load existing node summaries
    existing_map: dict[str, dict] = {}
    if graph_json_path.exists():
        try:
            existing = json.loads(graph_json_path.read_text(encoding="utf-8"))
            existing_map = {n["id"]: n for n in existing.get("nodes", [])}
        except Exception:
            pass

    # Detect changed files
    changed_files = get_changed_files(root, graph_json_path)
    if changed_files is None:
        changed_files = set()  # No existing graph — treat everything as new

    # Full structural scan (fast, no LLM calls)
    result = scan_directory(root, exclusions=exclusions)

    # Decide which nodes need enrichment
    nodes_to_enrich = []
    for node in result.nodes:
        existing_node = existing_map.get(node.id)
        if existing_node and existing_node.get("summary"):
            # Library nodes: re-use unless --force-libraries
            if node.kind == "import" and not force_libraries:
                node.summary = existing_node["summary"]
                node.enrich_error = existing_node.get("enrich_error", "")
                continue
            # Code nodes: re-use if file is unchanged
            if node.kind != "import" and node.file not in changed_files:
                node.summary = existing_node["summary"]
                node.enrich_error = existing_node.get("enrich_error", "")
                continue
        nodes_to_enrich.append(node)

    # Enrich only new / changed nodes
    if enrich:
        enrich_nodes(nodes_to_enrich, config, verbose=verbose, exclusions=exclusions,
                    concurrency=concurrency)

    return result, changed_files, len(nodes_to_enrich)
