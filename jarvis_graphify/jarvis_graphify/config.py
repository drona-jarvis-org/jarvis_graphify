"""Load LLM config from jarvis-graphify-in/settings.json (or legacy cursor_gate_config.json).

Resolution order for every value, highest first:
  1. JARVIS_GRAPHIFY_* environment variable   (see env.py)
  2. <project>/jarvis-graphify-in/settings.json
  3. ~/.jarvis-graphify/settings.json
  4. built-in default
"""
from __future__ import annotations

import json
from pathlib import Path

from . import env

# Primary: new standard location. The directory name is overridable so a scan
# can keep its config somewhere other than the repo it is scanning.
_SETTINGS_DIR  = env.in_dir_name()
_SETTINGS_FILE = "settings.json"

# Fallback: legacy IDE config locations (backward compat with existing jarvis users)
_LEGACY_DIRS   = [".claude", ".cursor", ".codex"]
_LEGACY_FILE   = "cursor_gate_config.json"

# Machine-wide config — written by `jarvis-graphify configure --global`
# (the installer offers this). Any project without its own settings uses it.
GLOBAL_SETTINGS = Path.home() / ".jarvis-graphify" / "settings.json"


def _read_json(p: Path) -> dict | None:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_gate_config(start: Path | None = None) -> dict:
    """Search up from start for jarvis-graphify-in/settings.json.

    Falls back to legacy cursor_gate_config.json in .claude/.cursor/.codex.
    Returns a normalised config dict with top-level 'backend', 'ollama', 'litellm' keys.
    Raises FileNotFoundError if nothing is found.
    """
    root = (start or Path.cwd()).resolve()

    # ── 0. Explicit path: JARVIS_GRAPHIFY_SETTINGS ────────────────────────
    explicit = env.settings_file()
    if explicit is not None:
        if not explicit.exists():
            raise FileNotFoundError(
                f"JARVIS_GRAPHIFY_SETTINGS points at {explicit}, which does not exist."
            )
        raw = json.loads(explicit.read_text(encoding="utf-8"))
        return env.apply_llm_overrides(raw.get("llm", raw))

    # ── 1. Primary: jarvis-graphify-in/settings.json ──────────────────────
    for candidate in [root, *root.parents]:
        p = candidate / _SETTINGS_DIR / _SETTINGS_FILE
        if p.exists():
            raw = json.loads(p.read_text(encoding="utf-8"))
            # settings.json wraps LLM config under "llm" key
            return env.apply_llm_overrides(raw.get("llm", raw))

    # ── 2. Fallback: legacy cursor_gate_config.json ────────────────────────
    for candidate in [root, *root.parents]:
        for ide_dir in _LEGACY_DIRS:
            p = candidate / ide_dir / _LEGACY_FILE
            if p.exists():
                return env.apply_llm_overrides(json.loads(p.read_text(encoding="utf-8")))
        p = candidate / _LEGACY_FILE
        if p.exists():
            return env.apply_llm_overrides(json.loads(p.read_text(encoding="utf-8")))

    # ── 3. Global fallback: ~/.jarvis-graphify/settings.json ──────────────
    if GLOBAL_SETTINGS.exists():
        raw = _read_json(GLOBAL_SETTINGS)
        if raw is not None:
            return env.apply_llm_overrides(raw.get("llm", raw))

    # ── 4. No file anywhere: env vars alone can still describe a backend ──
    # This is what makes a containerised or CI run possible with no config
    # file and no credentials written to disk.
    if env.has_llm_env():
        return env.llm_config_from_env()

    raise FileNotFoundError(
        "No LLM config found. Run:  jarvis-graphify configure           (this project)\n"
        "                or:  jarvis-graphify configure --global  (all projects)\n"
        "                or set JARVIS_GRAPHIFY_BACKEND and friends "
        "(jarvis-graphify env)"
    )


def load_settings_mode(start: Path | None = None) -> str:
    """Return the configured mode (custom_intelligence / claude / cursor / codex).
    Defaults to custom_intelligence when unset or unreadable."""
    override = env.env_str("MODE")
    if override:
        return override

    root = (start or Path.cwd()).resolve()
    for candidate in [root, *root.parents]:
        p = candidate / _SETTINGS_DIR / _SETTINGS_FILE
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8")).get("mode", env.DEFAULT_MODE)
            except Exception:
                return env.DEFAULT_MODE
    if GLOBAL_SETTINGS.exists():
        raw = _read_json(GLOBAL_SETTINGS) or {}
        return raw.get("mode", env.DEFAULT_MODE)
    return env.DEFAULT_MODE


_DEFAULT_CONCURRENCY = env.DEFAULT_CONCURRENCY


def load_scan_settings(start: Path | None = None) -> dict:
    """Load the 'scan' section from settings.json (project first, then global).

    JARVIS_GRAPHIFY_CONCURRENCY overrides both. Never raises — a bad value
    anywhere falls back to the default rather than aborting a scan.
    """
    override = env.env_int("CONCURRENCY")
    if override is not None:
        return {"concurrency": max(1, override)}

    def _concurrency_of(raw: dict) -> dict:
        try:
            scan = raw.get("scan", {})
            return {"concurrency": max(1, int(scan.get("concurrency", _DEFAULT_CONCURRENCY)))}
        except Exception:
            return {"concurrency": _DEFAULT_CONCURRENCY}

    root = (start or Path.cwd()).resolve()
    for candidate in [root, *root.parents]:
        p = candidate / _SETTINGS_DIR / _SETTINGS_FILE
        if p.exists():
            try:
                return _concurrency_of(json.loads(p.read_text(encoding="utf-8")))
            except Exception:
                return {"concurrency": _DEFAULT_CONCURRENCY}
    if GLOBAL_SETTINGS.exists():
        return _concurrency_of(_read_json(GLOBAL_SETTINGS) or {})
    return {"concurrency": _DEFAULT_CONCURRENCY}


def set_scan_concurrency(target_dir: Path, concurrency: int, global_scope: bool = False) -> Path:
    """Set how many nodes/libraries are enriched in parallel (thread pool size).
    Creates settings.json first if it doesn't exist. Default: 10."""
    settings_path = settings_path_for(target_dir, global_scope)
    if not settings_path.exists():
        create_settings(target_dir, global_scope=global_scope)
    raw = json.loads(settings_path.read_text(encoding="utf-8"))
    scan = raw.setdefault("scan", {})
    scan["concurrency"] = max(1, int(concurrency))
    settings_path.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    return settings_path


def load_exclusions(start: Path | None = None) -> dict:
    """Load the 'exclude' section from settings.json. Returns {} if not found."""
    root = (start or Path.cwd()).resolve()
    for candidate in [root, *root.parents]:
        p = candidate / _SETTINGS_DIR / _SETTINGS_FILE
        if p.exists():
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                return raw.get("exclude", {})
            except Exception:
                return {}
    if GLOBAL_SETTINGS.exists():
        raw = _read_json(GLOBAL_SETTINGS) or {}
        return raw.get("exclude", {})
    return {}


def update_llm_settings(target_dir: Path, backend: str,
                        url: str | None = None, api_key: str | None = None,
                        model: str | None = None,
                        global_scope: bool = False) -> Path:
    """Set the active LLM backend + its connection details in settings.json.
    Creates the settings file first if it doesn't exist."""
    settings_path = settings_path_for(target_dir, global_scope)
    if not settings_path.exists():
        create_settings(target_dir, global_scope=global_scope)
    raw = json.loads(settings_path.read_text(encoding="utf-8"))

    llm = raw.setdefault("llm", {})
    llm["backend"] = backend
    block = llm.setdefault(backend, {})
    if url is not None:
        # ollama/litellm use 'base_url'; jarvis_server uses 'url'
        block["base_url" if backend in ("ollama", "litellm") else "url"] = url
    if api_key is not None:
        block["api_key"] = api_key
    if model is not None:
        block["model"] = model

    settings_path.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    return settings_path


def update_embeddings_settings(target_dir: Path, provider: str, model: str,
                               url: str | None = None, api_key: str | None = None,
                               global_scope: bool = False) -> Path:
    """Write the dedicated `llm.embeddings` block so semantic search can use a
    separate (often local Ollama) provider, independent of the chat backend."""
    settings_path = settings_path_for(target_dir, global_scope)
    if not settings_path.exists():
        create_settings(target_dir, global_scope=global_scope)
    raw = json.loads(settings_path.read_text(encoding="utf-8"))
    llm = raw.setdefault("llm", {})
    emb = llm.setdefault("embeddings", {})
    emb["provider"] = provider
    emb["model"] = model
    if url is not None:
        emb["url"] = url
    elif provider == "ollama" and not emb.get("url"):
        emb["url"] = "http://127.0.0.1:11434"
    if api_key is not None:
        emb["api_key"] = api_key
    settings_path.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    return settings_path


def settings_path_for(target_dir: Path | None, global_scope: bool) -> Path:
    """Project settings live in <dir>/jarvis-graphify-in/settings.json;
    global settings in ~/.jarvis-graphify/settings.json."""
    if global_scope:
        return GLOBAL_SETTINGS
    return (target_dir or Path.cwd()) / _SETTINGS_DIR / _SETTINGS_FILE


def set_settings_mode(target_dir: Path, mode: str, global_scope: bool = False) -> Path | None:
    """Record the chosen scan mode in an existing settings.json (no-op if missing)."""
    settings_path = settings_path_for(target_dir, global_scope)
    if not settings_path.exists():
        return None
    try:
        raw = json.loads(settings_path.read_text(encoding="utf-8"))
    except Exception:
        return None
    raw["mode"] = mode
    settings_path.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    return settings_path


def create_settings(target_dir: Path, force: bool = False,
                    mode: str = "custom_intelligence",
                    global_scope: bool = False) -> Path:
    """Create jarvis-graphify-in/settings.json with a template config.

    Returns the path of the created file.
    Raises FileExistsError if it already exists and force=False.
    """
    settings_path = settings_path_for(target_dir, global_scope)
    if settings_path.exists() and not force:
        raise FileExistsError(settings_path)

    settings_path.parent.mkdir(parents=True, exist_ok=True)
    template = {
        "_readme": (
            "jarvis-graphify LLM config. Set 'backend' to 'ollama', 'litellm', or 'bedrock'.\n"
            "Only the block matching your chosen backend needs to be filled in.\n"
            "'mode' is set by 'jarvis-graphify setup': custom_intelligence (your own LLM "
            "does the enrichment) or claude / cursor / codex (the AI assistant does it)."
        ),
        "mode": mode,
        "scan": {
            "_comment": (
                "How many nodes / libraries are enriched in parallel (thread pool size). "
                "Higher = faster scans, more concurrent load on your LLM backend / registries. "
                "Configure with:  jarvis-graphify configure --concurrency 20"
            ),
            "concurrency": _DEFAULT_CONCURRENCY
        },
        "exclude": {
            "_readme": (
                "Optional. Control what gets LLM summaries and what gets sensitivity scanning.\n"
                "sensitivity_files: glob patterns for files to skip when scanning for secrets.\n"
                "  .env, .env.local, .yaml, .json, .pem etc. are always scanned — add patterns\n"
                "  here to suppress false positives (e.g. test fixtures, generated configs)."
            ),
            "libraries": ["os", "sys", "re", "json", "typing", "abc", "pathlib",
                          "collections", "itertools", "functools"],
            "methods": ["__init__", "__str__", "__repr__", "__eq__", "__hash__",
                        "__len__", "__iter__", "__next__"],
            "_enrich_note": (
                "Docs and lockfiles (README*, CHANGELOG*, LICENSE*, docs/**, *.md, "
                "package-lock.json, poetry.lock, …) are ALWAYS skipped for LLM "
                "enrichment to save tokens — no need to list them here."
            ),
            "enrich_files": [],
            "sensitivity_files": [
                "tests/**",
                "**/*.example",
                "**/*.sample",
                "**/*.test.*",
                "**/fixtures/**",
                "**/testdata/**"
            ]
        },
        "llm": {
            "backend": "ollama",

            "jarvis_server": {
                "_comment": (
                    "Your Jarvis server hosts the model (OpenAI-compatible endpoint at "
                    "<url>/api/v1/llm/chat/completions). The server picks the model unless "
                    "'model' is set. The same url + api_key are also used to push scan "
                    "results to the server."
                ),
                "url": "https://jarvis.example.com",
                "api_key": "",
                "model": "",
                "ssl_verify": True
            },

            "ollama": {
                "_comment": (
                    "Local or self-hosted Ollama server. Supports any model available via Ollama "
                    "(qwen3, llama3, mistral, phi3, gemma2, deepseek, etc.). "
                    "Start server: ollama serve  |  Pull model: ollama pull qwen3:4b"
                ),
                "base_url": "http://127.0.0.1:11434",
                "model": "qwen3:4b",
                "ssl_verify": True,
                "timeout": 60,
                "_timeout_note": "Seconds per request. Raise for slow self-hosted models."
            },

            "litellm": {
                "_comment": (
                    "Any OpenAI-compatible API. Works with: "
                    "LiteLLM proxy (self-hosted unified gateway), "
                    "self-hosted models via vLLM / TensorRT-LLM / custom Python OpenAI-style APIs, "
                    "OpenRouter (https://openrouter.ai — 100+ models, one API key), "
                    "Azure OpenAI, OpenAI, Groq, Together AI, Anyscale, and more."
                ),
                "base_url": "https://your-litellm-server.example.com",
                "model": "gpt-4o",
                "api_key": "sk-YOUR-KEY-HERE",
                "api_key_env": "LITELLM_API_KEY",
                "ssl_verify": True,
                "_ssl_note": "Set ssl_verify to false for corporate or self-signed certificates",
                "timeout": 60,
                "_timeout_note": "Seconds per request. Raise for slow self-hosted models."
            },

            "bedrock": {
                "_comment": (
                    "AWS Bedrock — managed foundation models (Claude, Llama, Mistral, Titan, etc.). "
                    "Credentials are read in order: (1) explicit keys below, "
                    "(2) env vars AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY / AWS_SESSION_TOKEN, "
                    "(3) ~/.aws/credentials profile, (4) attached IAM role (EC2/ECS/Lambda)."
                ),
                "region": "us-east-1",
                "model_id": "anthropic.claude-3-5-haiku-20241022-v1:0",
                "aws_access_key_id": "",
                "aws_secret_access_key": "",
                "aws_session_token": "",
                "_model_examples": {
                    "claude_haiku":  "anthropic.claude-3-5-haiku-20241022-v1:0",
                    "claude_sonnet": "anthropic.claude-3-5-sonnet-20241022-v2:0",
                    "llama3_70b":    "meta.llama3-3-70b-instruct-v1:0",
                    "mistral_large": "mistral.mistral-large-2402-v1:0",
                    "titan_premier": "amazon.titan-text-premier-v1:0"
                }
            }
        }
    }
    settings_path.write_text(json.dumps(template, indent=2), encoding="utf-8")
    return settings_path
