"""Load LLM config from jarvis-graphify-in/settings.json (or legacy cursor_gate_config.json)."""
from __future__ import annotations
import json
from pathlib import Path

# Primary: new standard location
_SETTINGS_DIR  = "jarvis-graphify-in"
_SETTINGS_FILE = "settings.json"

# Fallback: legacy IDE config locations (backward compat with existing jarvis users)
_LEGACY_DIRS   = [".claude", ".cursor", ".codex"]
_LEGACY_FILE   = "cursor_gate_config.json"


def load_gate_config(start: Path | None = None) -> dict:
    """Search up from start for jarvis-graphify-in/settings.json.

    Falls back to legacy cursor_gate_config.json in .claude/.cursor/.codex.
    Returns a normalised config dict with top-level 'backend', 'ollama', 'litellm' keys.
    Raises FileNotFoundError if nothing is found.
    """
    root = (start or Path.cwd()).resolve()

    # ── 1. Primary: jarvis-graphify-in/settings.json ──────────────────────
    for candidate in [root, *root.parents]:
        p = candidate / _SETTINGS_DIR / _SETTINGS_FILE
        if p.exists():
            raw = json.loads(p.read_text(encoding="utf-8"))
            # settings.json wraps LLM config under "llm" key
            return raw.get("llm", raw)

    # ── 2. Fallback: legacy cursor_gate_config.json ────────────────────────
    for candidate in [root, *root.parents]:
        for ide_dir in _LEGACY_DIRS:
            p = candidate / ide_dir / _LEGACY_FILE
            if p.exists():
                return json.loads(p.read_text(encoding="utf-8"))
        p = candidate / _LEGACY_FILE
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))

    raise FileNotFoundError(
        "No LLM config found. Run:  jarvis-graphify setup\n"
        f"This creates '{_SETTINGS_DIR}/{_SETTINGS_FILE}' in the current directory."
    )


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
    return {}


def create_settings(target_dir: Path, force: bool = False) -> Path:
    """Create jarvis-graphify-in/settings.json with a template config.

    Returns the path of the created file.
    Raises FileExistsError if it already exists and force=False.
    """
    settings_dir = target_dir / _SETTINGS_DIR
    settings_path = settings_dir / _SETTINGS_FILE
    if settings_path.exists() and not force:
        raise FileExistsError(settings_path)

    settings_dir.mkdir(parents=True, exist_ok=True)
    template = {
        "_readme": (
            "jarvis-graphify LLM config. Set 'backend' to 'ollama', 'litellm', or 'bedrock'.\n"
            "Only the block matching your chosen backend needs to be filled in."
        ),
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

            "ollama": {
                "_comment": (
                    "Local or self-hosted Ollama server. Supports any model available via Ollama "
                    "(qwen3, llama3, mistral, phi3, gemma2, deepseek, etc.). "
                    "Start server: ollama serve  |  Pull model: ollama pull qwen3:4b"
                ),
                "base_url": "http://127.0.0.1:11434",
                "model": "qwen3:4b",
                "ssl_verify": True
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
                "_ssl_note": "Set ssl_verify to false for corporate or self-signed certificates"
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
