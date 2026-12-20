"""Guided configuration — `jarvis-graphify configure` (also run at install time).

Flow:
  1. Pick a mode: custom_intelligence | claude | cursor | codex
  2. custom_intelligence → pick a backend:
       jarvis_server — Jarvis server hosts the model      → asks url + key
       litellm       — any OpenAI-style API (local/remote) → asks url + key + model
       ollama        — local Ollama server                 → asks url + key + model
  3. Answers are written to jarvis-graphify-in/settings.json.
     jarvis_server additionally saves the url + key as the push target
     (~/.jarvis-graphify/server.json) so scan results upload to the same server.

Everything can be supplied non-interactively:
  jarvis-graphify configure --mode ollama --url http://127.0.0.1:11434 --model qwen3:4b
  jarvis-graphify configure --mode jarvis_server --url https://jarvis.example.com --key XXXX
  jarvis-graphify configure --mode claude --yes
"""
from __future__ import annotations

import sys
from pathlib import Path

from .config import (
    create_settings,
    set_scan_concurrency,
    set_settings_mode,
    update_embeddings_settings,
    update_llm_settings,
)
from .embeddings import DEFAULT_OLLAMA_EMBED_MODEL, DEFAULT_OLLAMA_URL, ensure_ollama_ready
from .modes import MODES, confirm_ai_mode, install_mode
from .server import save_server_config


def setup_embeddings(root: Path, model: str | None, provider: str = "ollama",
                     url: str | None = None, key: str | None = None,
                     global_scope: bool = False) -> None:
    """Configure semantic-search embeddings and, for the local Ollama provider,
    download + ready the small model. Called from `configure --embedding-model`
    and (optionally) at install time for global setup."""
    model = model or DEFAULT_OLLAMA_EMBED_MODEL
    if provider == "ollama":
        url = url or DEFAULT_OLLAMA_URL
        print(f"\nSetting up local semantic-search embeddings (ollama · {model})…")
        ok, msg = ensure_ollama_ready(model, url)
        print(("  ✓ " if ok else "  ⚠ ") + msg)
    p = update_embeddings_settings(root, provider, model, url=url, api_key=key,
                                   global_scope=global_scope)
    print(f"  ✓ embeddings config saved: {p}")
    print("  Vectors build on the next  jarvis-graphify .  /  render  — or now:  jarvis-graphify embed")

BACKENDS = ("jarvis_server", "litellm", "ollama")

_MODE_MENU = """\
Choose how the knowledge graph gets its intelligence:

  1. custom_intelligence  — jarvis-graphify enriches with YOUR model
                            (jarvis_server / litellm / ollama)
  2. claude               — installs Claude Code skills; Claude performs the scan
                            and update.  ⚠ project data (incl. any sensitive
                            content) goes to Anthropic.
  3. cursor               — installs Cursor rules; Cursor's AI performs the scan
                            and update.  ⚠ project data goes to Cursor.
  4. codex                — injects an AGENTS.md workflow; Codex performs the scan
                            and update.  ⚠ project data goes to OpenAI.
"""

_BACKEND_MENU = """\
custom_intelligence — pick where the model runs:

  1. jarvis_server  — your Jarvis server hosts the model (also becomes the
                      push target for scan results)          → needs url + key
  2. litellm        — any model hosted OpenAI-style, local or remote
                      (vLLM, LM Studio, LiteLLM proxy, OpenRouter, Azure…)
                                                              → needs url + key + model
  3. ollama         — local Ollama server                     → needs url + key + model
"""


def _ask(prompt: str, default: str = "", required: bool = True, secret_hint: bool = False) -> str:
    suffix = f" [{default}]" if default else (" (enter to skip)" if not required else "")
    while True:
        val = input(f"  {prompt}{suffix}: ").strip()
        if not val:
            val = default
        if val or not required:
            return val
        print("    required — please enter a value.")


def _pick(menu: str, options: tuple, prompt: str) -> str:
    print(menu)
    while True:
        raw = input(prompt).strip().lower()
        if not raw:
            return options[0]
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1]
        if raw in options:
            return raw
        print(f"  Please enter 1-{len(options)} or one of: {', '.join(options)}")


def _fail_non_interactive(missing: list[str]) -> int:
    print("error: non-interactive session and missing values: " + ", ".join(missing),
          file=sys.stderr)
    print("Provide them as flags, e.g.:", file=sys.stderr)
    print("  jarvis-graphify configure --mode ollama "
          "--url http://127.0.0.1:11434 --key '' --model_name qwen3:4b", file=sys.stderr)
    print("  jarvis-graphify configure --mode jarvis_server "
          "--url https://jarvis.example.com --key <KEY>", file=sys.stderr)
    return 1


def run_configure(root: Path, mode: str | None = None, backend: str | None = None,
                  url: str | None = None, key: str | None = None,
                  model: str | None = None, assume_yes: bool = False,
                  force: bool = False, global_scope: bool = False,
                  embedding_model: str | None = None,
                  embedding_provider: str = "ollama",
                  embedding_url: str | None = None,
                  embedding_key: str | None = None,
                  concurrency: int | None = None) -> int:
    """The full configure flow (interactive where values are missing)."""
    tty = sys.stdin.isatty()

    # --concurrency: set the scan thread-pool size and return (standalone) unless
    # combined with other configure flags in the same invocation.
    if concurrency is not None:
        p = set_scan_concurrency(root, concurrency, global_scope=global_scope)
        print(f"✓ scan concurrency set to {max(1, int(concurrency))} → {p}"
              + ("   (GLOBAL — applies to every project without its own config)"
                 if global_scope else ""))
        if mode is None and backend is None and embedding_model is None:
            return 0

    # --embedding-model: set up semantic-search embeddings and return (standalone).
    if embedding_model is not None:
        setup_embeddings(root, embedding_model or DEFAULT_OLLAMA_EMBED_MODEL,
                         provider=embedding_provider, url=embedding_url,
                         key=embedding_key, global_scope=global_scope)
        # if only embeddings were requested (no mode/backend), we're done
        if mode is None and backend is None:
            return 0

    # Backend name given as --mode is shorthand for custom_intelligence + backend
    if mode in BACKENDS:
        backend, mode = mode, "custom_intelligence"
    if mode == "custom":
        mode = "custom_intelligence"

    if not mode:
        if not tty:
            mode = MODES[0]
        else:
            mode = _pick(_MODE_MENU, MODES, "Mode [1-4, default 1]: ")

    # ── AI-assisted modes ────────────────────────────────────────────────────
    if mode != "custom_intelligence":
        if not confirm_ai_mode(mode, assume_yes=assume_yes):
            print("Aborted — no files written.")
            return 1
        try:
            written = install_mode(root, mode, force=force, global_scope=global_scope)
        except FileExistsError as exc:
            print(f"Config already exists: {exc}")
            print("Use --force to overwrite.")
            return 1
        print(f"\n✓ Mode: {mode}")
        for p in written:
            try:
                print(f"  ✓ {p.relative_to(root)}")
            except ValueError:
                print(f"  ✓ {p}")
        _print_next_steps(mode)
        return 0

    # ── custom_intelligence → backend + connection details ──────────────────
    if not backend:
        if not tty:
            return _fail_non_interactive(["--mode <jarvis_server|litellm|ollama>"])
        backend = _pick(_BACKEND_MENU, BACKENDS, "Backend [1-3, default 1]: ")

    if backend not in BACKENDS:
        print(f"error: unknown backend {backend!r} — choose from: {', '.join(BACKENDS)}",
              file=sys.stderr)
        return 1

    needs_model = backend in ("litellm", "ollama")
    missing = []
    if url is None:
        missing.append("--url")
    if key is None:
        missing.append("--key")
    if needs_model and model is None:
        missing.append("--model_name")
    if missing and not tty:
        return _fail_non_interactive(missing)

    print(f"\nConfiguring backend: {backend}")
    if url is None:
        default_url = "http://127.0.0.1:11434" if backend == "ollama" else ""
        url = _ask("url", default=default_url)
    if key is None:
        # Ollama usually runs without auth — key is optional there
        key = _ask("key", required=(backend != "ollama"))
    if needs_model and model is None:
        default_model = "qwen3:4b" if backend == "ollama" else ""
        model = _ask("model", default=default_model)

    try:
        create_settings(root, force=force, mode="custom_intelligence",
                        global_scope=global_scope)
    except FileExistsError:
        set_settings_mode(root, "custom_intelligence", global_scope=global_scope)

    settings_path = update_llm_settings(root, backend, url=url, api_key=key,
                                        model=model, global_scope=global_scope)

    print("\n✓ Mode    : custom_intelligence")
    print(f"✓ Backend : {backend}")
    print(f"✓ Saved   : {settings_path}"
          + ("   (GLOBAL — applies to every project without its own config)"
             if global_scope else ""))

    if backend == "jarvis_server":
        p = save_server_config(url, key)
        print(f"✓ Push    : scan results will upload to {url}  ({p})")

    _print_next_steps("custom_intelligence")
    return 0


def _print_next_steps(mode: str) -> None:
    print("\nNext steps:")
    if mode == "custom_intelligence":
        print("  1. Run a scan:          jarvis-graphify .")
        print("  2. Open the graph:      open jarvis-graphify-out/graph.html")
        print("  3. After code changes:  jarvis-graphify update")
    elif mode == "claude":
        print("  1. In Claude Code run:  /jarvis-graphify-scan")
        print("     (first run = full scan; later runs auto-update only changed files)")
    elif mode == "cursor":
        print("  1. In Cursor ask: “scan this project with jarvis-graphify”")
        print("     (rule: .cursor/rules/jarvis-graphify-scan.mdc)")
    else:
        print("  1. In Codex ask it to run the jarvis-graphify scan workflow")
        print("     (workflow injected into AGENTS.md)")
    print("\nPush results to a Jarvis server (if not already set):")
    print("  jarvis-graphify server-config --url https://jarvis.example.com --api-key <KEY>")
