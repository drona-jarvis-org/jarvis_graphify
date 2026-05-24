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
        "_readme": "jarvis-graphify LLM config. Set 'backend' to 'ollama' or 'litellm'.",
        "llm": {
            "backend": "ollama",
            "ollama": {
                "base_url": "http://127.0.0.1:11434",
                "model": "qwen3:4b"
            },
            "litellm": {
                "_comment": "Use this block for any OpenAI-compatible API (LiteLLM, Azure, corporate endpoints)",
                "base_url": "https://your-litellm-server.example.com",
                "model": "gpt-4o",
                "api_key": "sk-YOUR-KEY-HERE",
                "ssl_verify": True,
                "_ssl_note": "Set ssl_verify to false for corporate/self-signed certificates"
            }
        }
    }
    settings_path.write_text(json.dumps(template, indent=2), encoding="utf-8")
    return settings_path
