"""Environment-variable configuration layer.

Every tunable in jarvis-graphify can be set three ways. Highest priority wins:

    1. environment variable        JARVIS_GRAPHIFY_*     (this module)
    2. project settings.json       <project>/jarvis-graphify-in/settings.json
    3. global settings.json        ~/.jarvis-graphify/settings.json
    4. built-in default

Environment variables exist so the tool can run with **no settings file at
all** — in CI, in a container, or against a private registry mirror — without
writing credentials to disk. A single `JARVIS_GRAPHIFY_BACKEND` plus the
matching url/key/model is enough for a complete scan.

This module is the one authoritative list of those variables. `docs/
CONFIGURATION.md` is generated from the same table, so adding a variable here
means adding it in exactly one place.
"""
from __future__ import annotations

import os
from pathlib import Path

PREFIX = "JARVIS_GRAPHIFY_"

# ── Built-in defaults ─────────────────────────────────────────────────────────
# Kept here rather than scattered across modules so that "what is the default?"
# has a single answer, and so the docs can be checked against the code.

DEFAULT_OUT_DIR = "jarvis-graphify-out"
DEFAULT_IN_DIR = "jarvis-graphify-in"
DEFAULT_CONCURRENCY = 10
DEFAULT_TIMEOUT = 60
DEFAULT_MODE = "custom_intelligence"

DEFAULT_PYPI_URL = "https://pypi.org/pypi"
DEFAULT_NPM_URL = "https://registry.npmjs.org"
DEFAULT_OSV_URL = "https://api.osv.dev/v1/query"

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_EMBED_MODEL = "nomic-embed-text"


# ── Typed readers ─────────────────────────────────────────────────────────────
# Each returns None when the variable is unset or blank, so callers can tell
# "not configured" from "configured to empty", and fall through to settings.json.

def _raw(name: str) -> str | None:
    val = os.environ.get(PREFIX + name)
    if val is None:
        return None
    val = val.strip()
    return val or None


def env_str(name: str) -> str | None:
    """Read JARVIS_GRAPHIFY_<name> as a string, or None if unset/blank."""
    return _raw(name)


def env_int(name: str) -> int | None:
    """Read JARVIS_GRAPHIFY_<name> as an int.

    A non-numeric value is ignored rather than fatal: a typo in a CI env var
    should degrade to the configured default, not abort a long scan.
    """
    val = _raw(name)
    if val is None:
        return None
    try:
        return int(val)
    except ValueError:
        return None


def env_bool(name: str) -> bool | None:
    """Read JARVIS_GRAPHIFY_<name> as a bool.

    Accepts 1/true/yes/on and 0/false/no/off, case-insensitively. Anything
    else is ignored (returns None) for the same reason as env_int.
    """
    val = _raw(name)
    if val is None:
        return None
    lowered = val.lower()
    if lowered in ("1", "true", "yes", "on"):
        return True
    if lowered in ("0", "false", "no", "off"):
        return False
    return None


def env_path(name: str) -> Path | None:
    """Read JARVIS_GRAPHIFY_<name> as a filesystem path, expanding ~."""
    val = _raw(name)
    return Path(val).expanduser() if val else None


# ── Named accessors ───────────────────────────────────────────────────────────
# Thin wrappers so call sites read as intent ("where does output go?") rather
# than as string lookups, and so renaming a variable touches only this file.

def out_dir_name() -> str:
    """Directory name for generated graphs. JARVIS_GRAPHIFY_OUT_DIR."""
    return env_str("OUT_DIR") or DEFAULT_OUT_DIR


def in_dir_name() -> str:
    """Directory name holding settings.json. JARVIS_GRAPHIFY_IN_DIR."""
    return env_str("IN_DIR") or DEFAULT_IN_DIR


def settings_file() -> Path | None:
    """Explicit settings.json path, bypassing the upward search entirely.

    JARVIS_GRAPHIFY_SETTINGS. Useful when the config lives outside the repo
    being scanned — a mounted secret in CI, for instance.
    """
    return env_path("SETTINGS")


def pypi_url() -> str:
    """PyPI JSON API base. JARVIS_GRAPHIFY_PYPI_URL — point at a mirror."""
    return (env_str("PYPI_URL") or DEFAULT_PYPI_URL).rstrip("/")


def npm_url() -> str:
    """npm registry base. JARVIS_GRAPHIFY_NPM_URL — point at a mirror."""
    return (env_str("NPM_URL") or DEFAULT_NPM_URL).rstrip("/")


def osv_url() -> str:
    """OSV vulnerability query endpoint. JARVIS_GRAPHIFY_OSV_URL."""
    return env_str("OSV_URL") or DEFAULT_OSV_URL


def offline() -> bool:
    """Skip every outbound registry/vulnerability lookup. JARVIS_GRAPHIFY_OFFLINE.

    Air-gapped builds set this so a scan never blocks on a network call that
    cannot succeed. Library nodes are still created; they just carry no
    registry metadata.
    """
    return env_bool("OFFLINE") or False


# ── Overrides applied to a loaded config dict ─────────────────────────────────

# Which settings.json key each backend uses for its endpoint. jarvis_server
# says "url"; the OpenAI-compatible backends say "base_url".
_URL_KEY = {
    "ollama": "base_url",
    "litellm": "base_url",
    "jarvis_server": "url",
}


def apply_llm_overrides(cfg: dict) -> dict:
    """Layer JARVIS_GRAPHIFY_* variables over a loaded `llm` config block.

    Mutates and returns `cfg`. The backend may itself be chosen by env var, in
    which case url/key/model land on that backend's block — so a CI job can
    switch from the committed ollama default to a hosted endpoint with four
    variables and no file edits.
    """
    backend = env_str("BACKEND")
    if backend:
        cfg["backend"] = backend
    active = cfg.get("backend", "ollama")

    block = cfg.setdefault(active, {})

    url = env_str("URL")
    if url:
        block[_URL_KEY.get(active, "base_url")] = url

    api_key = env_str("API_KEY")
    if api_key:
        block["api_key"] = api_key

    model = env_str("MODEL")
    if model:
        # Bedrock identifies models by model_id, not model.
        block["model_id" if active == "bedrock" else "model"] = model

    timeout = env_int("TIMEOUT")
    if timeout is not None:
        block["timeout"] = timeout

    ssl_verify = env_bool("SSL_VERIFY")
    if ssl_verify is not None:
        block["ssl_verify"] = ssl_verify

    # Bedrock-specific
    region = env_str("AWS_REGION")
    if region and active == "bedrock":
        block["region"] = region

    _apply_embedding_overrides(cfg)
    return cfg


def _apply_embedding_overrides(cfg: dict) -> None:
    """Semantic-search vectors are configured independently of the chat model.

    Embeddings commonly run on a local Ollama even when chat goes to a hosted
    API, so these variables are deliberately separate from MODEL/URL/API_KEY.
    """
    provider = env_str("EMBEDDING_PROVIDER")
    model = env_str("EMBEDDING_MODEL")
    url = env_str("EMBEDDING_URL")
    api_key = env_str("EMBEDDING_API_KEY")
    if not any((provider, model, url, api_key)):
        return

    emb = cfg.setdefault("embeddings", {})
    if provider:
        emb["provider"] = provider
    if model:
        emb["model"] = model
    if url:
        emb["url"] = url
    if api_key:
        emb["api_key"] = api_key


def has_llm_env() -> bool:
    """True when env vars alone describe a usable backend.

    Lets config loading succeed with no settings.json present — the difference
    between "runs in a container" and "must write a file first".
    """
    return bool(env_str("BACKEND"))


def llm_config_from_env() -> dict:
    """Build a complete `llm` config block from environment variables only."""
    backend = env_str("BACKEND") or "ollama"
    cfg: dict = {"backend": backend, backend: {}}
    if backend == "ollama":
        cfg[backend]["base_url"] = DEFAULT_OLLAMA_URL
    apply_llm_overrides(cfg)
    return cfg


# ── Documentation table ───────────────────────────────────────────────────────
# (variable, what it sets, default) — rendered by `jarvis-graphify env` and
# kept beside the code it describes so the two cannot drift apart.

VARIABLES: list[tuple[str, str, str]] = [
    ("JARVIS_GRAPHIFY_BACKEND", "LLM backend: ollama | litellm | jarvis_server | bedrock", "from settings.json"),
    ("JARVIS_GRAPHIFY_URL", "Endpoint for the active backend", "per backend"),
    ("JARVIS_GRAPHIFY_API_KEY", "API key / bearer token for the active backend", "(none)"),
    ("JARVIS_GRAPHIFY_MODEL", "Model name (model_id on bedrock)", "per backend"),
    ("JARVIS_GRAPHIFY_TIMEOUT", "Seconds per LLM request", str(DEFAULT_TIMEOUT)),
    ("JARVIS_GRAPHIFY_SSL_VERIFY", "Verify TLS certificates (false for self-signed)", "true"),
    ("JARVIS_GRAPHIFY_AWS_REGION", "AWS region, bedrock backend only", "us-east-1"),
    ("JARVIS_GRAPHIFY_MODE", "Scan mode: custom_intelligence | claude | cursor | codex", DEFAULT_MODE),
    ("JARVIS_GRAPHIFY_CONCURRENCY", "Nodes/libraries enriched in parallel", str(DEFAULT_CONCURRENCY)),
    ("JARVIS_GRAPHIFY_OUT_DIR", "Directory name for generated graphs", DEFAULT_OUT_DIR),
    ("JARVIS_GRAPHIFY_IN_DIR", "Directory name holding settings.json", DEFAULT_IN_DIR),
    ("JARVIS_GRAPHIFY_SETTINGS", "Explicit settings.json path (skips the upward search)", "(search)"),
    ("JARVIS_GRAPHIFY_EMBEDDING_PROVIDER", "Embedding provider for semantic search", "ollama"),
    ("JARVIS_GRAPHIFY_EMBEDDING_MODEL", "Embedding model", DEFAULT_EMBED_MODEL),
    ("JARVIS_GRAPHIFY_EMBEDDING_URL", "Embedding endpoint", DEFAULT_OLLAMA_URL),
    ("JARVIS_GRAPHIFY_EMBEDDING_API_KEY", "Embedding API key", "(none)"),
    ("JARVIS_GRAPHIFY_PYPI_URL", "PyPI JSON API base — set to a mirror", DEFAULT_PYPI_URL),
    ("JARVIS_GRAPHIFY_NPM_URL", "npm registry base — set to a mirror", DEFAULT_NPM_URL),
    ("JARVIS_GRAPHIFY_OSV_URL", "OSV vulnerability query endpoint", DEFAULT_OSV_URL),
    ("JARVIS_GRAPHIFY_OFFLINE", "Skip all registry/vulnerability lookups", "false"),
    ("JARVIS_GRAPHIFY_CLI_BATCH", "Nodes per batch in AI-assisted modes", "8"),
]


def describe() -> str:
    """Render VARIABLES as an aligned table for `jarvis-graphify env`."""
    width = max(len(name) for name, _, _ in VARIABLES)
    lines = ["Environment variables (override settings.json):", ""]
    for name, what, default in VARIABLES:
        marker = "*" if os.environ.get(name) else " "
        lines.append(f" {marker} {name.ljust(width)}  {what}")
        lines.append(f"   {' ' * width}  default: {default}")
    lines.append("")
    lines.append(" * = currently set in this shell")
    return "\n".join(lines)
