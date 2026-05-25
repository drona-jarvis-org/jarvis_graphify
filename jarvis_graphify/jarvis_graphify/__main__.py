"""jarvis-graphify CLI"""
from __future__ import annotations
import argparse
import sys
from pathlib import Path

from . import __version__
from .config import load_gate_config, create_settings
from .scanner import scan_directory
from .enricher import enrich_nodes
from .graph_builder import build_graph
from .renderer import write_graph_json, write_graph_html, write_graph_understanding
from .integrator import run_integrate

OUT_DIR = "jarvis-graphify-out"


def _cmd_setup(args) -> int:
    """Create jarvis-graphify-in/settings.json in the current (or given) directory."""
    target = Path(args.path).resolve() if hasattr(args, "path") and args.path else Path.cwd()
    force  = getattr(args, "force", False)
    try:
        p = create_settings(target, force=force)
        print(f"✓ Created: {p}")
        print()
        print("Next steps:")
        print(f"  1. Edit {p}")
        print('     • Set "backend" to "ollama" or "litellm"')
        print('     • Fill in your model name and endpoint / API key')
        print(f"  2. Run:  jarvis-graphify .")
    except FileExistsError as exc:
        print(f"Config already exists: {exc}")
        print("Use --force to overwrite:  jarvis-graphify setup --force")
        return 1
    return 0


def _cmd_integrate(args) -> int:
    """Create/update IDE rules that deep-integrate graph outputs into Cursor, Claude Code, Codex."""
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
    labels = {"cursor": "Cursor (.cursor/rules/jarvis-graphify.mdc)",
              "claude": "Claude Code (CLAUDE.md)",
              "codex":  "Codex / OpenAI Agents (AGENTS.md)"}
    for tool, path in results:
        print(f"  ✓ {labels.get(tool, tool)}")
        print(f"    → {path}")
    print()
    print("Each AI tool will now always consult the jarvis-graphify knowledge graph")
    print("before reading raw source — lower token cost, richer project context.")
    print()
    print("Regenerate graph then re-run integrate after code changes:")
    print("  jarvis-graphify .  &&  jarvis-graphify integrate")
    return 0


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

    # ── 1. Scan ──────────────────────────────────────────────────────────────
    print("\n[1/3] Scanning codebase…")
    result = scan_directory(root)
    n_code  = sum(1 for n in result.nodes if n.kind != "import")
    n_libs  = sum(1 for n in result.nodes if n.kind == "import")
    n_eps   = sum(1 for n in result.nodes if n.is_entry_point)
    print(f"  {len(result.nodes)} nodes ({n_code} code, {n_libs} libraries) · "
          f"{len(result.edges)} edges · {n_eps} entry points detected")

    # ── 2. Enrich via LLM ────────────────────────────────────────────────────
    if not args.no_enrich:
        config: dict = {}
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
            elif backend == "bedrock":
                model_id = config.get("bedrock", {}).get("model_id", "?")
                region   = config.get("bedrock", {}).get("region", "us-east-1")
                detail   = f"bedrock  model={model_id}  region={region}"
            else:
                detail = backend
            print(f"\n[2/3] Enriching {len(result.nodes)} nodes via {detail}…")
            enrich_nodes(result.nodes, config, verbose=args.verbose)
            failed = sum(1 for n in result.nodes if getattr(n, "enrich_error", ""))
            ok     = len(result.nodes) - failed
            print(f"  enriched {ok} nodes" + (f" · {failed} failed" if failed else ""))
        except FileNotFoundError as exc:
            print(f"\n[2/3] Skipping enrichment — {exc}", file=sys.stderr)
    else:
        print("\n[2/3] Skipping LLM enrichment (--no-enrich)")

    # ── 3. Build + render ────────────────────────────────────────────────────
    print("\n[3/3] Building graph and writing outputs…")
    graph = build_graph(result)

    json_path = write_graph_json(graph, out_dir)
    html_path = write_graph_html(graph, out_dir, title=root.name)
    md_path   = write_graph_understanding(graph, out_dir, project_path=str(root))

    n_sensitive = len(graph.get("sensitive_files", []))
    print(f"\n  graph.json             → {json_path}")
    print(f"  graph.html             → {html_path}")
    print(f"  graph_understanding.md → {md_path}")
    print(f"\n  nodes        : {len(graph['nodes'])}")
    print(f"  edges        : {len(graph['edges'])}")
    print(f"  entry points : {len(graph.get('entry_points', []))}")
    if n_sensitive:
        print(f"  ⚠ sensitive  : {n_sensitive} file(s) with hardcoded credentials / PII detected")
    else:
        print(f"  sensitive    : 0 ✓")
    print("\nDone. Open graph.html in your browser to explore.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="jarvis-graphify",
        description="Enriched code knowledge graph — summaries, entry points, sensitive data detection.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"jarvis-graphify {__version__}")
    sub = parser.add_subparsers(dest="command")

    # ── setup ────────────────────────────────────────────────────────────────
    p_setup = sub.add_parser("setup", help="Create jarvis-graphify-in/settings.json config")
    p_setup.add_argument("path", nargs="?", default=".", help="Directory to create config in (default: .)")
    p_setup.add_argument("--force", action="store_true", help="Overwrite existing config")

    # ── scan (default) ───────────────────────────────────────────────────────
    p_scan = sub.add_parser("scan", help="Scan and analyse a codebase (default command)")
    _add_scan_args(p_scan)

    # ── integrate ────────────────────────────────────────────────────────────
    p_integrate = sub.add_parser(
        "integrate",
        help="Create IDE rules so Cursor / Claude Code / Codex always use the knowledge graph",
    )
    p_integrate.add_argument(
        "path", nargs="?", default=".", help="Project directory (default: .)"
    )
    p_integrate.add_argument(
        "--cursor", action="store_true",
        help="Create .cursor/rules/jarvis-graphify.mdc (Cursor)",
    )
    p_integrate.add_argument(
        "--claude", action="store_true",
        help="Append/update jarvis-graphify section in CLAUDE.md (Claude Code)",
    )
    p_integrate.add_argument(
        "--codex", action="store_true",
        help="Create/update AGENTS.md (OpenAI Codex / Agents SDK)",
    )

    # If the first meaningful argument isn't a known subcommand, default to "scan"
    # But let top-level flags (--version, --help) pass through to the main parser first.
    _SUBCOMMANDS = {"setup", "scan", "integrate"}
    _TOP_FLAGS   = {"--version", "--help", "-h"}
    argv_list = list(argv) if argv is not None else sys.argv[1:]
    first = next((a for a in argv_list if not a.startswith("-")), None)
    has_top_flag = bool(set(argv_list) & _TOP_FLAGS)
    if not has_top_flag and (first is None or first not in _SUBCOMMANDS):
        argv_list = ["scan"] + argv_list

    args = parser.parse_args(argv_list)

    if args.command is None:
        parser.print_help()
        return 0

    if args.command == "setup":
        return _cmd_setup(args)
    if args.command == "scan":
        return _cmd_scan(args)
    if args.command == "integrate":
        return _cmd_integrate(args)

    parser.print_help()
    return 0


def _add_scan_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("path", nargs="?", default=".", help="Directory to analyse (default: .)")
    p.add_argument("--out", default=None, help="Output directory (default: <path>/jarvis-graphify-out)")
    p.add_argument("--no-enrich", action="store_true", help="Skip LLM enrichment")
    p.add_argument("--verbose", "-v", action="store_true", help="Show per-node progress")


if __name__ == "__main__":
    sys.exit(main())
