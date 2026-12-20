"""jarvis-graphify CLI"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, env, mcp_server
from .cli_enricher import enrich_nodes_via_cli, find_cli
from .config import load_exclusions, load_gate_config, load_scan_settings, load_settings_mode
from .configure import BACKENDS, run_configure
from .embeddings import EMB_FILE, build_embeddings, embed_text
from .enricher import attach_neighbor_context, enrich_nodes, preflight_llm
from .graph_builder import build_graph
from .integrator import ensure_integrations, run_integrate
from .lib_intel import enrich_libraries_online
from .metadata import (
    META_FILE,
    load_project_meta,
    record_scan,
    scan_meta_block,
    snapshot_outputs,
)
from .modes import MODES, ensure_mode_assets
from .query import GraphIndex
from .renderer import (
    write_feedback_md,
    write_graph_html,
    write_graph_json,
    write_graph_understanding,
)
from .scanner import scan_directory
from .server import (
    clear_server_config,
    config_path,
    load_server_config,
    push_scan,
    save_server_config,
)
from .updater import update_graph

_CLI_HINTS = {"claude": "`claude` CLI", "cursor": "`cursor-agent` CLI", "codex": "`codex` CLI"}

OUT_DIR = env.out_dir_name()  # JARVIS_GRAPHIFY_OUT_DIR

_INTEGRATE_LABELS = {
    "cursor": ".cursor/rules/jarvis-graphify.mdc",
    "claude": "CLAUDE.md",
    "codex":  "AGENTS.md",
}


# ── setup / configure ─────────────────────────────────────────────────────────

def _cmd_configure(args) -> int:
    """Guided config: mode → (custom) backend → url / key / model."""
    target = Path(args.path).resolve() if getattr(args, "path", None) else Path.cwd()
    return run_configure(
        target,
        mode=getattr(args, "mode", None),
        backend=getattr(args, "backend", None),
        url=getattr(args, "url", None),
        key=getattr(args, "key", None),
        model=getattr(args, "model_name", None),
        assume_yes=getattr(args, "yes", False),
        force=getattr(args, "force", False),
        global_scope=getattr(args, "global_scope", False),
        embedding_model=getattr(args, "embedding_model", None),
        embedding_provider=getattr(args, "embedding_provider", "ollama"),
        embedding_url=getattr(args, "embedding_url", None),
        embedding_key=getattr(args, "embedding_key", None),
        concurrency=getattr(args, "concurrency", None),
    )


def _cmd_render_html(args) -> int:
    """Rebuild ONLY graph.html from the existing graph.json (no scan, no version,
    no LLM). Fast, offline — use it to regenerate the viewer after an out-of-band
    edit or to recover from a corrupted/old html."""
    rv = _resolve_out(args)
    if not rv:
        return 1
    root, out_dir = rv
    try:
        graph = json.loads((out_dir / "graph.json").read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"error: graph.json is not valid JSON — {exc}", file=sys.stderr)
        return 1
    p = write_graph_html(graph, out_dir, title=root.name)
    print(f"✓ graph.html rebuilt → {p}")
    print(f"  {len(graph.get('nodes', []))} nodes · open it in any browser")
    return 0


def _cmd_embed(args) -> int:
    """Build semantic embeddings from the EXISTING graph.json in the out dir —
    no re-scan. Optionally set the embeddings provider/model first."""
    rv = _resolve_out(args)
    if not rv:
        return 1
    root, out_dir = rv
    # optional: (re)configure the embeddings provider before building
    if getattr(args, "embedding_model", None) is not None or getattr(args, "embedding_provider", None):
        from .configure import setup_embeddings
        setup_embeddings(root, getattr(args, "embedding_model", None),
                         provider=getattr(args, "embedding_provider", None) or "ollama",
                         url=getattr(args, "embedding_url", None),
                         key=getattr(args, "embedding_key", None))
    try:
        cfg = load_gate_config(root)
    except Exception as exc:
        print(f"error: no LLM config — run 'jarvis-graphify configure --embedding-model' first ({exc})",
              file=sys.stderr)
        return 1
    graph = json.loads((out_dir / "graph.json").read_text(encoding="utf-8"))
    concurrency = load_scan_settings(root)["concurrency"]
    print(f"Embedding {len(graph.get('nodes', []))} nodes from {out_dir/'graph.json'} "
          f"({concurrency} in parallel)…")
    n = build_embeddings(graph.get("nodes", []), cfg, out_dir, verbose=True, concurrency=concurrency)
    if n:
        print(f"✓ {n} vectors → {out_dir/EMB_FILE}  (semantic search is now ON for find/ask/MCP)")
        return 0
    print("⚠ no vectors written — the embeddings endpoint was unreachable or returned nothing.",
          file=sys.stderr)
    print("  Check: jarvis-graphify configure --embedding-model nomic-embed-text  (local ollama)",
          file=sys.stderr)
    return 1


# ── integrate ─────────────────────────────────────────────────────────────────

def _cmd_integrate(args) -> int:
    """Create/update IDE rules — Cursor, Claude Code, Codex."""
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"error: {root} is not a directory", file=sys.stderr)
        return 1

    results = run_integrate(
        project_root=root,
        cursor=getattr(args, "cursor", False),
        claude=getattr(args, "claude", False),
        codex=getattr(args, "codex", False),
    )

    print(f"jarvis-graphify {__version__}  integrate")
    print(f"  project: {root}\n")
    for tool, path in results:
        label = _INTEGRATE_LABELS.get(tool, tool)
        print(f"  ✓ {label}")
        print(f"    → {path}")
    print()
    print("AI tools will now always read the knowledge graph before exploring source.")
    print("Regenerate after code changes:  jarvis-graphify update")
    return 0


def _ensure_mode_assets(root: Path) -> None:
    """Globally-configured AI modes work in ANY project: create the project's
    skill/rule/workflow on first scan if it's missing."""
    mode = load_settings_mode(root)
    if mode in ("claude", "cursor", "codex"):
        try:
            for p in ensure_mode_assets(root, mode):
                try:
                    rel = p.relative_to(root)
                except ValueError:
                    rel = p
                print(f"  ✓ installed {mode}-mode asset → {rel}")
        except Exception as exc:
            print(f"  ⚠ mode asset install skipped: {exc}", file=sys.stderr)


def _run_auto_integrate(root: Path, args) -> None:
    """Auto-inject always-apply rules at the end of every scan / update / render.

    Default: create AND refresh all three (Cursor + Claude Code + Codex).
    With --no-integrate: existing rules are left untouched, but MISSING ones are
    still created — a completed scan must always leave the AI tools wired to
    read the knowledge graph first."""
    _ensure_mode_assets(root)
    if getattr(args, "no_integrate", False):
        try:
            created = ensure_integrations(root)
        except Exception as exc:
            print(f"  ⚠ integrate skipped: {exc}", file=sys.stderr)
            return
        if created:
            print("\n[auto] Created missing always-apply rules "
                  "(--no-integrate only skips refreshing existing ones):")
            for tool, path in created:
                try:
                    rel = path.relative_to(root)
                except ValueError:
                    rel = path
                print(f"  ✓ {_INTEGRATE_LABELS.get(tool, tool)}  → {rel}")
        return
    print("\n[auto] Injecting always-apply rules (Cursor · Claude Code · Codex)…")
    try:
        results = run_integrate(root)
        for tool, path in results:
            try:
                rel = path.relative_to(root)
            except ValueError:
                rel = path
            print(f"  ✓ {_INTEGRATE_LABELS.get(tool, tool)}  → {rel}")
        print("  AI tools will always read the graph before touching source.")
        print("  Skip next time with:  --no-integrate")
    except Exception as exc:
        print(f"  ⚠ integrate skipped: {exc}", file=sys.stderr)



def _run_lib_intel(nodes, args, concurrency: int = 10) -> None:
    """EXPERIMENTAL — fetch latest version / age / OSV vulnerabilities for every
    library from PyPI / npm / OSV.dev. Skipped with --offline; silent when the
    registries are unreachable. Libraries are looked up `concurrency` at a time."""
    if getattr(args, "offline", False):
        return
    print("\n[experimental] Live library intelligence (PyPI · npm · OSV.dev)…")
    try:
        done = enrich_libraries_online(nodes, verbose=getattr(args, "verbose", False),
                                       concurrency=concurrency)
        print(f"  {done} librar{'y' if done == 1 else 'ies'} enriched with latest version + known vulnerabilities"
              if done else "  no registry reachable — skipped (offline?)")
    except Exception as exc:
        print(f"  ⚠ skipped: {exc}", file=sys.stderr)


# ── shared output pipeline ────────────────────────────────────────────────────

def _finalise_outputs(root: Path, out_dir: Path, graph: dict, scan_type: str,
                      no_embedding: bool = False, concurrency: int = 10):
    """Version + metadata + render + snapshot + optional server push.

    Every finalised scan gets an incremented version (<project>_v<N>), its
    metadata appended to project_meta.json, a feedback.md, a snapshot under
    history/<version_tag>/, and — when server-config is set — a push of the
    metadata and every output file to the Jarvis server.
    """
    meta = load_project_meta(root, out_dir)
    entry = record_scan(meta, out_dir, graph, scan_type=scan_type)
    graph["scan_meta"] = scan_meta_block(meta, entry)

    json_path = write_graph_json(graph, out_dir)
    html_path = write_graph_html(graph, out_dir, title=root.name)
    md_path   = write_graph_understanding(graph, out_dir, project_path=str(root))
    fb_path   = write_feedback_md(out_dir, meta, entry)

    # semantic index (best-effort; keyword search is the fallback)
    emb_path = out_dir / EMB_FILE
    if no_embedding:
        print("  embeddings             → skipped (--no-embedding)")
    else:
        try:
            from .config import load_gate_config as _lgc
            _cfg = _lgc(root)
            n_vec = build_embeddings(graph.get("nodes", []), _cfg, out_dir, concurrency=concurrency)
            if n_vec:
                print(f"  embeddings             → {emb_path}  ({n_vec} vectors, semantic search on)")
        except Exception:
            pass

    _snap = [json_path, html_path, md_path, fb_path]
    if emb_path.exists():
        _snap.append(emb_path)
    hist_dir = snapshot_outputs(out_dir, entry["version_tag"], _snap)

    print(f"\n  version                → {entry['version_tag']}")
    print(f"  graph.json             → {json_path}")
    print(f"  graph.html             → {html_path}")
    print(f"  graph_understanding.md → {md_path}")
    print(f"  feedback.md            → {fb_path}")
    print(f"  project_meta.json      → {out_dir / META_FILE}")
    print(f"  snapshot               → {hist_dir}")

    server_cfg = load_server_config()
    if server_cfg:
        print(f"\n[push] Jarvis server: {server_cfg['url']}")
        try:
            lines = push_scan(server_cfg, meta, entry,
                              [json_path, html_path, md_path, fb_path,
                               out_dir / META_FILE])
            for line in lines:
                print(f"  {line}")
        except Exception as exc:
            print(f"  ⚠ push failed (scan kept locally): {exc}", file=sys.stderr)

    return entry


def _write_intermediate(root: Path, out_dir: Path, graph: dict) -> None:
    """--no-enrich structure pass: write outputs without consuming a version.
    The version is assigned when `jarvis-graphify render` finalises the scan."""
    json_path = write_graph_json(graph, out_dir)
    html_path = write_graph_html(graph, out_dir, title=root.name)
    md_path   = write_graph_understanding(graph, out_dir, project_path=str(root))
    print(f"\n  graph.json             → {json_path}")
    print(f"  graph.html             → {html_path}")
    print(f"  graph_understanding.md → {md_path}")
    print("\n  Structure-only pass — no version assigned yet.")
    print("  Fill in summaries (AI mode) then run:  jarvis-graphify render .")


# ── scan ──────────────────────────────────────────────────────────────────────

def _cmd_scan(args) -> int:
    """Main scan + enrich + render pipeline."""
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"error: {root} is not a directory", file=sys.stderr)
        return 1

    out_dir = Path(args.out).resolve() if args.out else root / OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"jarvis-graphify {__version__}")
    print(f"  scanning : {root}")
    print(f"  output   : {out_dir}")

    exclusions = load_exclusions(root)
    concurrency = load_scan_settings(root)["concurrency"]

    # ── 1. Scan ──────────────────────────────────────────────────────────────
    print("\n[1/3] Scanning codebase…")
    result = scan_directory(root, exclusions=exclusions)
    attach_neighbor_context(result)
    _run_lib_intel(result.nodes, args, concurrency=concurrency)
    n_code  = sum(1 for n in result.nodes if n.kind != "import")
    n_libs  = sum(1 for n in result.nodes if n.kind == "import")
    n_eps   = sum(1 for n in result.nodes if n.is_entry_point)
    print(f"  {len(result.nodes)} nodes ({n_code} code, {n_libs} libraries) · "
          f"{len(result.edges)} edges · {n_eps} entry points detected")

    # ── 2. Enrich via LLM ────────────────────────────────────────────────────
    mode = load_settings_mode(root)
    ai_mode = mode in ("claude", "cursor", "codex")
    enriched = False

    if args.no_enrich:
        print("\n[2/3] Skipping LLM enrichment (--no-enrich)")
    elif ai_mode:
        # In claude/cursor/codex mode the summaries come from the AI tool's own
        # model. Preferred path: its headless CLI (claude -p / cursor-agent -p /
        # codex exec) — same logged-in account and model, no API key needed.
        cli = find_cli(mode)
        if cli:
            print(f"\n[2/3] Mode '{mode}' — enriching with {mode}'s own model via {cli}…")
            ok, failed = enrich_nodes_via_cli(result.nodes, mode, cli,
                                              verbose=args.verbose, exclusions=exclusions)
            print(f"  enriched {ok} nodes" + (f" · {failed} failed" if failed else ""))
            enriched = ok > 0
        else:
            print(f"\n[2/3] Mode '{mode}' — {_CLI_HINTS[mode]} not found on PATH; "
                  "summaries must be written inside your AI tool.")
            if mode == "claude":
                print("      Run the /jarvis-graphify-scan skill in Claude Code, or:")
            print("      fill the empty summaries in graph.json, then:  jarvis-graphify render .")
            print("      (install the CLI to make `jarvis-graphify .` fully automatic)")
    else:
        try:
            config = load_gate_config(root)
            backend = config.get("backend", "?")
            if backend == "ollama":
                model = config.get("ollama", {}).get("model", "?")
                detail = f"ollama  ({model})"
            elif backend == "litellm":
                model  = config.get("litellm", {}).get("model", "?")
                url    = config.get("litellm", {}).get("base_url", "")
                detail = f"litellm  model={model}" + (f"  url={url}" if url else "")
            elif backend == "jarvis_server":
                url    = config.get("jarvis_server", {}).get("url", "?")
                detail = f"jarvis_server  url={url}"
            elif backend == "bedrock":
                model_id = config.get("bedrock", {}).get("model_id", "?")
                region   = config.get("bedrock", {}).get("region", "us-east-1")
                detail   = f"bedrock  model={model_id}  region={region}"
            else:
                detail = backend
            print(f"\n[2/3] Checking LLM backend — {detail}…")
            err = preflight_llm(config)
            if err:
                print("  ✗ backend unreachable — enrichment aborted before any node calls:",
                      file=sys.stderr)
                print(f"    {err}", file=sys.stderr)
                print("    Fix with:  jarvis-graphify configure", file=sys.stderr)
            else:
                print(f"  ✓ backend healthy — enriching {len(result.nodes)} nodes "
                      f"({concurrency} in parallel)…")
                enrich_nodes(result.nodes, config, verbose=args.verbose, exclusions=exclusions,
                            concurrency=concurrency)
                failed = sum(1 for n in result.nodes if getattr(n, "enrich_error", ""))
                ok     = len(result.nodes) - failed
                print(f"  enriched {ok} nodes" + (f" · {failed} failed" if failed else ""))
                enriched = True
        except FileNotFoundError as exc:
            print(f"\n[2/3] Skipping enrichment — {exc}", file=sys.stderr)

    # ── 3. Build + render ────────────────────────────────────────────────────
    print("\n[3/3] Building graph and writing outputs…")
    graph = build_graph(result, project_name=root.name)

    n_sensitive = len(graph.get("sensitive_files", []))
    if enriched:
        _finalise_outputs(root, out_dir, graph, scan_type="scan",
                          no_embedding=getattr(args, "no_embedding", False),
                          concurrency=concurrency)
    else:
        _write_intermediate(root, out_dir, graph)

    print(f"\n  nodes        : {len(graph['nodes'])}")
    print(f"  edges        : {len(graph['edges'])}")
    print(f"  entry points : {len(graph.get('entry_points', []))}")
    if n_sensitive:
        print(f"  ⚠ sensitive  : {n_sensitive} file(s) with hardcoded credentials / PII detected")
    else:
        print("  sensitive    : 0 ✓")

    # ── Auto-integrate: inject always-apply rules into Cursor / Claude / Codex ─
    _run_auto_integrate(root, args)

    print("\nDone. Open graph.html in your browser to explore.")
    return 0


# ── update ────────────────────────────────────────────────────────────────────

def _cmd_update(args) -> int:
    """Incremental update — re-enrich only new or modified files."""
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"error: {root} is not a directory", file=sys.stderr)
        return 1

    out_dir = Path(args.out).resolve() if args.out else root / OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    graph_json_path = out_dir / "graph.json"
    first_run = not graph_json_path.exists()

    print(f"jarvis-graphify {__version__}  update (incremental)")
    print(f"  project: {root}")
    print(f"  graph  : {out_dir}")

    if first_run:
        print("\n  No existing graph.json found — performing a full scan instead.")

    # ── 1. Scan ──────────────────────────────────────────────────────────────
    print("\n[1/3] Scanning codebase…")

    mode = load_settings_mode(root)
    ai_mode = mode in ("claude", "cursor", "codex")
    ai_cli = find_cli(mode) if ai_mode else None
    use_cli = bool(ai_mode and not args.no_enrich and ai_cli)
    if ai_mode and not args.no_enrich and not ai_cli:
        # No headless CLI available — run as an incremental structure update
        # and let the assistant fill the summaries itself.
        print(f"\n  Mode '{mode}' — {_CLI_HINTS[mode]} not found; running as --no-enrich.")
        print("  Fill the empty summaries in graph.json, then run:  jarvis-graphify render .")
        args.no_enrich = True

    config: dict = {}
    if not args.no_enrich and not use_cli:
        try:
            config = load_gate_config(root)
        except FileNotFoundError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        err = preflight_llm(config)
        if err:
            print("error: LLM backend unreachable — aborting before enrichment:", file=sys.stderr)
            print(f"  {err}", file=sys.stderr)
            print("  Fix with:  jarvis-graphify configure   (or run with --no-enrich)", file=sys.stderr)
            return 1

    exclusions = load_exclusions(root)
    concurrency = load_scan_settings(root)["concurrency"]

    result, changed_files, n_enriched = update_graph(
        root, out_dir, config, exclusions,
        verbose=args.verbose,
        force_libraries=args.force_libraries,
        enrich=not args.no_enrich and not use_cli,
        concurrency=concurrency,
    )
    attach_neighbor_context(result)
    _run_lib_intel(result.nodes, args, concurrency=concurrency)

    n_reused = len(result.nodes) - n_enriched
    n_eps = sum(1 for n in result.nodes if n.is_entry_point)
    print(f"  {len(result.nodes)} nodes · {len(result.edges)} edges · {n_eps} entry points")

    # ── 2. Report changes ────────────────────────────────────────────────────
    print("\n[2/3] Detecting changes…")
    if first_run:
        print(f"  First run — all {n_enriched} nodes need summaries")
    else:
        print(f"  {len(changed_files)} file(s) changed since last graph")
        for f in sorted(changed_files):
            print(f"    • {f}")
        print(f"  Reusing {n_reused} existing summaries")

    if args.no_enrich:
        print(f"  {n_enriched} node(s) left with empty summaries (--no-enrich)")
    elif use_cli:
        print(f"  Enriching {n_enriched} changed nodes with {mode}'s own model via {ai_cli}…")
        ok, failed = enrich_nodes_via_cli(result.nodes, mode, ai_cli,
                                          verbose=args.verbose, exclusions=exclusions)
        print(f"  enriched {ok} nodes" + (f" · {failed} failed" if failed else ""))
    else:
        backend = config.get("backend", "?")
        if backend == "ollama":
            model = config.get("ollama", {}).get("model", "?")
            detail = f"ollama ({model})"
        elif backend == "litellm":
            model = config.get("litellm", {}).get("model", "?")
            detail = f"litellm model={model}"
        elif backend == "bedrock":
            model_id = config.get("bedrock", {}).get("model_id", "?")
            detail = f"bedrock model={model_id}"
        else:
            detail = backend

        print(f"  Enriching {n_enriched} nodes via {detail}…")
        failed = sum(1 for n in result.nodes if getattr(n, "enrich_error", ""))
        ok = n_enriched - failed
        print(f"  enriched {ok} nodes" + (f" · {failed} failed" if failed else ""))

    # ── 3. Rebuild graph ─────────────────────────────────────────────────────
    print("\n[3/3] Rebuilding graph…")
    graph = build_graph(result, project_name=root.name)

    if args.no_enrich:
        _write_intermediate(root, out_dir, graph)
    else:
        _finalise_outputs(root, out_dir, graph, scan_type="update",
                          no_embedding=getattr(args, "no_embedding", False),
                          concurrency=concurrency)
        print(f"\n  {n_enriched} nodes updated · {n_reused} reused")

    # ── Auto-integrate: inject always-apply rules into Cursor / Claude / Codex ─
    _run_auto_integrate(root, args)

    print("\nDone.")
    return 0


# ── render ────────────────────────────────────────────────────────────────────

def _cmd_render(args) -> int:
    """Re-render outputs from graph.json (used by AI modes after they fill in
    summaries) — assigns the scan version, records metadata, pushes to server."""
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"error: {root} is not a directory", file=sys.stderr)
        return 1

    out_dir = Path(args.out).resolve() if args.out else root / OUT_DIR
    graph_json_path = out_dir / "graph.json"
    if not graph_json_path.exists():
        print(f"error: {graph_json_path} not found — run a scan first:  jarvis-graphify .",
              file=sys.stderr)
        return 1

    print(f"jarvis-graphify {__version__}  render")
    print(f"  project: {root}")
    print(f"  graph  : {graph_json_path}")

    try:
        graph = json.loads(graph_json_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"error: graph.json is not valid JSON — {exc}", file=sys.stderr)
        return 1

    concurrency = load_scan_settings(root)["concurrency"]
    graph.pop("scan_meta", None)  # re-stamped by _finalise_outputs
    _run_lib_intel(graph.get("nodes", []), args, concurrency=concurrency)
    n_empty = sum(1 for n in graph.get("nodes", [])
                  if not n.get("summary") and n.get("kind") not in ("project", "package"))
    if n_empty:
        print(f"  ⚠ {n_empty} node(s) still have empty summaries")

    _finalise_outputs(root, out_dir, graph, scan_type="render",
                      no_embedding=getattr(args, "no_embedding", False),
                      concurrency=concurrency)
    _run_auto_integrate(root, args)

    print("\nDone.")
    return 0


# ── server-config ─────────────────────────────────────────────────────────────

def _cmd_server_config(args) -> int:
    """Configure the Jarvis server (url + api_key) for automatic scan push."""
    if args.clear:
        if clear_server_config():
            print(f"✓ Removed {config_path()}")
        else:
            print("No server config to remove.")
        return 0

    if args.show:
        cfg = load_server_config()
        if not cfg:
            print("No Jarvis server configured.")
            print("Set one:  jarvis-graphify server-config --url <URL> --api-key <KEY>")
            return 0
        key = cfg["api_key"]
        masked = key[:4] + "…" + key[-4:] if len(key) > 8 else "…"
        print(f"  url        : {cfg['url']}")
        print(f"  api_key    : {masked}")
        print(f"  ssl_verify : {cfg.get('ssl_verify', True)}")
        print(f"  file       : {config_path()}")
        return 0

    if not args.url or not args.api_key:
        print("usage: jarvis-graphify server-config --url <URL> --api-key <KEY>",
              file=sys.stderr)
        print("       jarvis-graphify server-config --show | --clear", file=sys.stderr)
        return 1

    p = save_server_config(args.url, args.api_key, ssl_verify=not args.no_ssl_verify)
    print(f"✓ Saved: {p}")
    print("Every scan / update / render now pushes metadata + outputs to the Jarvis server,")
    print("stored in a per-project folder keyed by project_uuid.")
    return 0


# ── entry ─────────────────────────────────────────────────────────────────────

def _force_utf8_output() -> None:
    """Make stdout/stderr UTF-8 so Windows consoles do not crash on output.

    Every human-facing string in this tool uses box drawing, arrows and check
    marks (─ → ✓ ·). A Windows console defaults to cp1252, which cannot encode
    them, so `jarvis-graphify --help` died with UnicodeEncodeError before
    printing anything useful. errors="replace" keeps a legacy console that
    genuinely cannot render a glyph readable instead of fatal.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue  # a redirected or wrapped stream — leave it alone
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass  # already detached or not reconfigurable; not worth failing over


def main(argv: list[str] | None = None) -> int:
    _force_utf8_output()
    parser = argparse.ArgumentParser(
        prog="jarvis-graphify",
        description="Enriched code knowledge graph — summaries, entry points, sensitive data detection.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"jarvis-graphify {__version__}")
    sub = parser.add_subparsers(dest="command")

    # ── setup / configure (same flow) ────────────────────────────────────────
    _mode_choices = list(MODES) + ["custom"] + list(BACKENDS)
    for name, help_text in (
        ("setup", "Choose a mode and create jarvis-graphify-in/settings.json"),
        ("configure", "Guided config: mode → backend (jarvis_server/litellm/ollama) → url/key/model"),
    ):
        p_cfg = sub.add_parser(name, help=help_text)
        p_cfg.add_argument("path", nargs="?", default=".", help="Directory to configure (default: .)")
        p_cfg.add_argument("--mode", choices=_mode_choices,
                           help="custom_intelligence | claude | cursor | codex — or a backend name "
                                "(jarvis_server/litellm/ollama) as shorthand for custom_intelligence")
        p_cfg.add_argument("--backend", choices=BACKENDS,
                           help="Backend for custom_intelligence: jarvis_server | litellm | ollama")
        p_cfg.add_argument("--url", help="Backend / Jarvis server URL")
        p_cfg.add_argument("--key", "--api-key", dest="key", help="API key (use '' for none)")
        p_cfg.add_argument("--model_name", "--model", dest="model_name",
                           help="Model name (litellm / ollama; optional for jarvis_server)")
        p_cfg.add_argument("--yes", action="store_true",
                           help="Accept the sensitive-data caution for claude/cursor/codex modes")
        p_cfg.add_argument("--force", action="store_true", help="Overwrite existing config")
        p_cfg.add_argument("--global", dest="global_scope", action="store_true",
                           help="Configure machine-wide (~/.jarvis-graphify/settings.json) — "
                                "applies to every project that has no local config")
        p_cfg.add_argument("--embedding-model", dest="embedding_model", nargs="?",
                           const="nomic-embed-text", default=None,
                           help="Enable semantic search: set + download a small embedding model "
                                "(default: nomic-embed-text via local ollama). Downloads & readies it.")
        p_cfg.add_argument("--embedding-provider", dest="embedding_provider", default="ollama",
                           choices=("ollama", "jarvis_server", "litellm", "openai"),
                           help="Where embeddings run (default: ollama, local)")
        p_cfg.add_argument("--embedding-url", dest="embedding_url", default=None,
                           help="Embeddings endpoint URL (defaults: ollama http://127.0.0.1:11434)")
        p_cfg.add_argument("--embedding-key", dest="embedding_key", default=None,
                           help="Embeddings API key (for jarvis_server / openai providers)")
        p_cfg.add_argument("--concurrency", dest="concurrency", type=int, default=None,
                           help="Nodes/libraries enriched in parallel per batch (default: 10). "
                                "Higher = faster scans, more concurrent load on your LLM backend.")

    # ── scan (default) ───────────────────────────────────────────────────────
    p_scan = sub.add_parser("scan", help="Scan and analyse a codebase (default command)")
    _add_scan_args(p_scan)

    # ── update ───────────────────────────────────────────────────────────────
    p_update = sub.add_parser(
        "update",
        help="Re-enrich only new or modified files (fast incremental update)",
    )
    p_update.add_argument("path", nargs="?", default=".", help="Project directory (default: .)")
    p_update.add_argument("--out", default=None, help="Output directory (default: <path>/jarvis-graphify-out)")
    p_update.add_argument("--no-enrich", action="store_true",
                          help="Reuse existing summaries; leave changed nodes empty (AI modes)")
    p_update.add_argument("--offline", action="store_true",
                          help="Skip the experimental live library intelligence")
    p_update.add_argument("--force-libraries", action="store_true",
                          help="Re-enrich library summaries even if unchanged")
    p_update.add_argument("--no-integrate", action="store_true",
                          help="Don't refresh existing Cursor / Claude / Codex rules (missing ones are still created)")
    p_update.add_argument("--no-embedding", action="store_true",
                          help="Skip building semantic-search embeddings even if an embedding model is configured "
                               "(build them later, standalone, with:  jarvis-graphify embed)")
    p_update.add_argument("--verbose", "-v", action="store_true", help="Show per-node progress")

    # ── render ───────────────────────────────────────────────────────────────
    p_render = sub.add_parser(
        "render",
        help="Re-render html/md/feedback from graph.json, assign a scan version, push to server",
    )
    p_render.add_argument("path", nargs="?", default=".", help="Project directory (default: .)")
    p_render.add_argument("--out", default=None, help="Output directory (default: <path>/jarvis-graphify-out)")
    p_render.add_argument("--offline", action="store_true",
                          help="Skip the experimental live library intelligence")
    p_render.add_argument("--no-integrate", action="store_true",
                          help="Don't refresh existing Cursor / Claude / Codex rules (missing ones are still created)")
    p_render.add_argument("--no-embedding", action="store_true",
                          help="Skip building semantic-search embeddings even if an embedding model is configured "
                               "(build them later, standalone, with:  jarvis-graphify embed)")

    # ── server-config ────────────────────────────────────────────────────────
    p_srv = sub.add_parser(
        "server-config",
        help="Set the Jarvis server url + api key — scans then auto-push to the server",
    )
    p_srv.add_argument("--url", help="Jarvis server base URL, e.g. https://jarvis.example.com")
    p_srv.add_argument("--api-key", help="API key for the Jarvis server")
    p_srv.add_argument("--no-ssl-verify", action="store_true",
                       help="Skip TLS verification (corporate / self-signed certs)")
    p_srv.add_argument("--show", action="store_true", help="Show current server config (key masked)")
    p_srv.add_argument("--clear", action="store_true", help="Remove the server config")

    # ── integrate ────────────────────────────────────────────────────────────
    p_integrate = sub.add_parser(
        "integrate",
        help="Manually inject always-apply rules into Cursor / Claude Code / Codex",
    )
    p_integrate.add_argument(
        "path", nargs="?", default=".", help="Project directory (default: .)"
    )
    p_integrate.add_argument(
        "--cursor", action="store_true",
        help="Update .cursor/rules/jarvis-graphify.mdc only",
    )
    p_integrate.add_argument(
        "--claude", action="store_true",
        help="Update CLAUDE.md only",
    )
    p_integrate.add_argument(
        "--codex", action="store_true",
        help="Update AGENTS.md only",
    )

    # ── serve-mcp ────────────────────────────────────────────────────────────
    p_mcp = sub.add_parser(
        "serve-mcp",
        help="Run the MCP server — lets AI agents query the graph as structured tools",
    )
    p_mcp.add_argument("path", nargs="?", default=".", help="Project directory (default: .)")
    p_mcp.add_argument("--out", default=None, help="Output directory (default: <path>/jarvis-graphify-out)")

    # ── env ──────────────────────────────────────────────────────────────────
    sub.add_parser(
        "env",
        help="Show every JARVIS_GRAPHIFY_* variable, its meaning and default",
    )

    # ── ask ──────────────────────────────────────────────────────────────────
    p_ask = sub.add_parser(
        "ask", help="Answer a question from the graph — no source reading (semantic + structural)",
    )
    p_ask.add_argument("question", nargs="+", help='e.g. jarvis-graphify ask "how does auth work?"')
    p_ask.add_argument("--path", default=".", help="Project directory (default: .)")
    p_ask.add_argument("--out", default=None, help="Output directory")

    # ── find ─────────────────────────────────────────────────────────────────
    p_find = sub.add_parser(
        "find", help="Semantic/keyword symbol search over the graph (prints JSON)",
    )
    p_find.add_argument("query", nargs="+", help="what to search for")
    p_find.add_argument("--path", default=".", help="Project directory (default: .)")
    p_find.add_argument("--out", default=None, help="Output directory")
    p_find.add_argument("--top-k", type=int, default=8, help="Max results (default: 8)")

    # ── render-html (rebuild only graph.html from existing graph.json) ─────────
    p_html = sub.add_parser(
        "render-html", help="Rebuild only graph.html from the existing graph.json (no scan/LLM)",
    )
    p_html.add_argument("path", nargs="?", default=".", help="Project directory (default: .)")
    p_html.add_argument("--out", default=None, help="Output directory")

    # ── embed (build semantic vectors from existing graph.json) ────────────────
    p_embed = sub.add_parser(
        "embed", help="Build semantic embeddings from the existing graph.json (no re-scan)",
    )
    p_embed.add_argument("path", nargs="?", default=".", help="Project directory (default: .)")
    p_embed.add_argument("--out", default=None, help="Output directory")
    p_embed.add_argument("--embedding-model", dest="embedding_model", nargs="?",
                         const="nomic-embed-text", default=None,
                         help="Set + download the embedding model before building (default nomic-embed-text)")
    p_embed.add_argument("--embedding-provider", dest="embedding_provider", default=None,
                         choices=("ollama", "jarvis_server", "litellm", "openai"))
    p_embed.add_argument("--embedding-url", dest="embedding_url", default=None)
    p_embed.add_argument("--embedding-key", dest="embedding_key", default=None)

    # ── assess (drift check) ───────────────────────────────────────────────────
    p_assess = sub.add_parser(
        "assess", help="Drift check — does a plan serve the query? (graph + LLM)",
    )
    p_assess.add_argument("intent", nargs="+", help="the user's request/query")
    p_assess.add_argument("--steps", default="", help="planned steps/targets, comma-separated")
    p_assess.add_argument("--path", default=".", help="Project directory (default: .)")
    p_assess.add_argument("--out", default=None, help="Output directory")

    # ── draft (delegated code generation) ──────────────────────────────────────
    p_draft = sub.add_parser(
        "draft", help="Generate code from a plan via the custom model — grounded + verified",
    )
    p_draft.add_argument("plan", nargs="+", help="precise implementation plan")
    p_draft.add_argument("--targets", default="", help="symbols/files it touches, comma-separated")
    p_draft.add_argument("--language", default="python", help="target language (default: python)")
    p_draft.add_argument("--path", default=".", help="Project directory (default: .)")
    p_draft.add_argument("--out", default=None, help="Output directory")

    argv_list = list(argv) if argv is not None else sys.argv[1:]
    # Convenience flag forms: --server-config / --configure / --embed work like subcommands
    _FLAG_ALIASES = {"--server-config": "server-config", "--configure": "configure",
                     "--embed": "embed", "--html": "render-html"}
    argv_list = [_FLAG_ALIASES.get(a, a) for a in argv_list]

    # If the first meaningful argument isn't a known subcommand, default to "scan"
    _SUBCOMMANDS = {"setup", "configure", "scan", "integrate", "update", "render",
                    "server-config", "serve-mcp", "ask", "find", "assess", "draft", "embed",
                    "render-html", "env"}
    _TOP_FLAGS   = {"--version", "--help", "-h"}
    first = next((a for a in argv_list if not a.startswith("-")), None)
    has_top_flag = bool(set(argv_list) & _TOP_FLAGS)
    if not has_top_flag and (first is None or first not in _SUBCOMMANDS):
        argv_list = ["scan"] + argv_list

    args = parser.parse_args(argv_list)

    if args.command is None:
        parser.print_help()
        return 0

    if args.command in ("setup", "configure"):
        return _cmd_configure(args)
    if args.command == "scan":
        return _cmd_scan(args)
    if args.command == "update":
        return _cmd_update(args)
    if args.command == "render":
        return _cmd_render(args)
    if args.command == "server-config":
        return _cmd_server_config(args)
    if args.command == "integrate":
        return _cmd_integrate(args)
    if args.command == "serve-mcp":
        return _cmd_serve_mcp(args)
    if args.command == "env":
        print(env.describe())
        return 0
    if args.command == "ask":
        return _cmd_ask(args)
    if args.command == "find":
        return _cmd_find(args)
    if args.command == "embed":
        return _cmd_embed(args)
    if args.command == "render-html":
        return _cmd_render_html(args)
    if args.command == "assess":
        return _cmd_assess(args)
    if args.command == "draft":
        return _cmd_draft(args)

    parser.print_help()
    return 0


def _resolve_out(args) -> tuple[Path, Path] | None:
    root = Path(getattr(args, "path", ".") or ".").resolve()
    out_dir = Path(args.out).resolve() if getattr(args, "out", None) else root / OUT_DIR
    if not (out_dir / "graph.json").exists():
        print(f"error: {out_dir/'graph.json'} not found — run a scan first:  jarvis-graphify .",
              file=sys.stderr)
        return None
    return root, out_dir


# ── serve-mcp ─────────────────────────────────────────────────────────────────

def _cmd_serve_mcp(args) -> int:
    """Run the MCP server so AI agents can query the graph as structured tools."""
    rv = _resolve_out(args)
    if not rv:
        return 1
    root, out_dir = rv
    return mcp_server.serve(out_dir, root)


# ── ask / find ────────────────────────────────────────────────────────────────

def _cmd_ask(args) -> int:
    """Answer a question from the graph (no source reading). Semantic find →
    structural expand → compact JSON the agent/human can act on."""
    rv = _resolve_out(args)
    if not rv:
        return 1
    root, out_dir = rv
    idx = GraphIndex.load(out_dir)
    q = " ".join(args.question).strip()
    if not q:
        print("usage: jarvis-graphify ask \"how does auth work?\"", file=sys.stderr)
        return 1

    qvec = None
    try:
        qvec = embed_text(load_gate_config(root), q)
    except Exception:
        pass
    hits = idx.find_symbol(q, top_k=5, query_vector=qvec)
    matches = hits.get("matches", [])
    print(f"jarvis-graphify ask · {hits.get('mode','keyword')} search")
    print(f"  Q: {q}\n")
    if not matches:
        print("  No matching nodes. Try a scan first, or rephrase.")
        return 0
    for m in matches:
        detail = idx.impact_of(m["id"]).get("matches", [{}])[0]
        print(f"● {m['label']}  [{m['kind']}]  {m.get('file','')}:{m.get('line',0)}"
              + (f"  · score {m['score']}" if m.get("score") is not None else ""))
        if m.get("what"):
            print(f"    {m['what']}")
        if detail.get("impact_pct"):
            print(f"    impact: ~{detail['impact_pct']}% of code depends on this"
                  + (f" · reaches sensitive: {', '.join(detail['reaches_sensitive'])}"
                     if detail.get("reaches_sensitive") else ""))
        print()
    print("  (structured form of these answers is available to agents via: jarvis-graphify serve-mcp)")
    return 0


def _cmd_find(args) -> int:
    """Semantic/keyword symbol search — prints JSON (scriptable)."""
    rv = _resolve_out(args)
    if not rv:
        return 1
    root, out_dir = rv
    idx = GraphIndex.load(out_dir)
    q = " ".join(args.query).strip()
    qvec = None
    try:
        qvec = embed_text(load_gate_config(root), q)
    except Exception:
        pass
    print(json.dumps(idx.find_symbol(q, top_k=args.top_k, query_vector=qvec),
                     ensure_ascii=False, indent=2))
    return 0


def _cmd_assess(args) -> int:
    """Drift check: does the plan serve the query? (graph + LLM)."""
    rv = _resolve_out(args)
    if not rv:
        return 1
    root, out_dir = rv
    from .gateway import assess_plan
    idx = GraphIndex.load(out_dir)
    mode = load_settings_mode(root)
    cfg = {}
    try:
        cfg = load_gate_config(root)
    except Exception:
        pass
    steps = [s.strip() for s in (args.steps or "").split(",") if s.strip()]
    print(json.dumps(assess_plan(idx, cfg, mode, " ".join(args.intent), steps),
                     ensure_ascii=False, indent=2))
    return 0


def _cmd_draft(args) -> int:
    """Generate code from a plan via the custom model, grounded + verified."""
    rv = _resolve_out(args)
    if not rv:
        return 1
    root, out_dir = rv
    from .gateway import draft_code
    from .genlog import is_logging_enabled, log_generation
    idx = GraphIndex.load(out_dir)
    mode = load_settings_mode(root)
    cfg = {}
    try:
        cfg = load_gate_config(root)
    except Exception:
        pass
    targets = [t.strip() for t in (args.targets or "").split(",") if t.strip()]
    result = draft_code(idx, cfg, mode, " ".join(args.plan), targets, language=args.language)
    if is_logging_enabled(cfg.get("backend", "")) and "code" in result:
        try:
            from .metadata import load_project_meta
            meta = load_project_meta(root, out_dir)
            log_generation(out_dir, meta, {
                "client": "cli", "plan_summary": " ".join(args.plan)[:200], "targets": targets,
                "generation_tokens_est": result.get("generation_tokens_est", 0),
                "attempts": result.get("attempts", 1), "verified": result.get("verified", False),
                "unknown_symbols": result.get("unknown_symbols", []),
            })
            print(f"[logged to {out_dir/'generation_log.html'}]", file=sys.stderr)
        except Exception:
            pass
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def _add_scan_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("path", nargs="?", default=".", help="Directory to analyse (default: .)")
    p.add_argument("--out", default=None, help="Output directory (default: <path>/jarvis-graphify-out)")
    p.add_argument("--no-enrich", action="store_true", help="Skip LLM enrichment")
    p.add_argument("--offline", action="store_true",
                   help="Skip the experimental live library intelligence (PyPI/npm/OSV.dev)")
    p.add_argument("--no-integrate", action="store_true",
                   help="Don't refresh existing Cursor / Claude / Codex rules (missing ones are still created)")
    p.add_argument("--no-embedding", action="store_true",
                   help="Skip building semantic-search embeddings even if an embedding model is configured "
                        "(build them later, standalone, with:  jarvis-graphify embed)")
    p.add_argument("--verbose", "-v", action="store_true", help="Show per-node progress")


if __name__ == "__main__":
    sys.exit(main())
