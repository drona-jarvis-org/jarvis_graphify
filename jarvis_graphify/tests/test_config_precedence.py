"""Config resolution: env var > project settings.json > global settings.json > default.

These tests exist because the precedence chain is the one piece of behaviour a
user cannot debug by reading a single file — a scan that silently talks to the
wrong endpoint looks identical to one that is configured correctly until the
bill arrives. Each layer is asserted both on its own and against the layer
below it.
"""
from __future__ import annotations

import json

import pytest

from jarvis_graphify import config, env


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    """Strip inherited JARVIS_GRAPHIFY_* so a developer's own shell cannot
    change the result of a test run."""
    for name, _, _ in env.VARIABLES:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A project directory with no settings file, and no global one either."""
    monkeypatch.setattr(config, "GLOBAL_SETTINGS", tmp_path / "nonexistent" / "settings.json")
    return tmp_path


def _write_settings(root, payload):
    d = root / "jarvis-graphify-in"
    d.mkdir(parents=True, exist_ok=True)
    (d / "settings.json").write_text(json.dumps(payload), encoding="utf-8")


# ── typed readers ─────────────────────────────────────────────────────────────

def test_env_int_ignores_garbage(monkeypatch):
    """A typo in CI must not abort a long scan — it falls through to default."""
    monkeypatch.setenv("JARVIS_GRAPHIFY_CONCURRENCY", "not-a-number")
    assert env.env_int("CONCURRENCY") is None


@pytest.mark.parametrize("raw,expected", [
    ("1", True), ("true", True), ("TRUE", True), ("yes", True), ("on", True),
    ("0", False), ("false", False), ("No", False), ("off", False),
])
def test_env_bool_accepts_common_spellings(monkeypatch, raw, expected):
    monkeypatch.setenv("JARVIS_GRAPHIFY_SSL_VERIFY", raw)
    assert env.env_bool("SSL_VERIFY") is expected


def test_env_bool_rejects_nonsense(monkeypatch):
    monkeypatch.setenv("JARVIS_GRAPHIFY_SSL_VERIFY", "maybe")
    assert env.env_bool("SSL_VERIFY") is None


def test_blank_is_treated_as_unset(monkeypatch):
    """An empty var in a CI matrix means "not configured", not "set to empty"."""
    monkeypatch.setenv("JARVIS_GRAPHIFY_MODEL", "   ")
    assert env.env_str("MODEL") is None


# ── precedence ────────────────────────────────────────────────────────────────

def test_project_settings_beat_defaults(project):
    _write_settings(project, {"llm": {"backend": "ollama",
                                      "ollama": {"base_url": "http://from-file:11434",
                                                 "model": "file-model"}}})
    cfg = config.load_gate_config(project)
    assert cfg["backend"] == "ollama"
    assert cfg["ollama"]["base_url"] == "http://from-file:11434"


def test_env_beats_project_settings(project, monkeypatch):
    _write_settings(project, {"llm": {"backend": "ollama",
                                      "ollama": {"base_url": "http://from-file:11434",
                                                 "model": "file-model"}}})
    monkeypatch.setenv("JARVIS_GRAPHIFY_URL", "http://from-env:9999")
    monkeypatch.setenv("JARVIS_GRAPHIFY_MODEL", "env-model")
    cfg = config.load_gate_config(project)
    assert cfg["ollama"]["base_url"] == "http://from-env:9999"
    assert cfg["ollama"]["model"] == "env-model"


def test_env_can_switch_backend_and_target_the_new_block(project, monkeypatch):
    """Switching backend by env must land url/key on the *new* backend, not the
    one the file names — otherwise a CI override half-applies."""
    _write_settings(project, {"llm": {"backend": "ollama",
                                      "ollama": {"base_url": "http://local:11434"}}})
    monkeypatch.setenv("JARVIS_GRAPHIFY_BACKEND", "litellm")
    monkeypatch.setenv("JARVIS_GRAPHIFY_URL", "https://api.example.com/v1")
    monkeypatch.setenv("JARVIS_GRAPHIFY_API_KEY", "test-key")
    cfg = config.load_gate_config(project)
    assert cfg["backend"] == "litellm"
    assert cfg["litellm"]["base_url"] == "https://api.example.com/v1"
    assert cfg["litellm"]["api_key"] == "test-key"
    assert cfg["ollama"]["base_url"] == "http://local:11434"  # untouched


def test_jarvis_server_uses_url_key_not_base_url(project, monkeypatch):
    """jarvis_server reads 'url'; the OpenAI-compatible backends read
    'base_url'. Writing the wrong key is a silent misconfiguration."""
    monkeypatch.setenv("JARVIS_GRAPHIFY_BACKEND", "jarvis_server")
    monkeypatch.setenv("JARVIS_GRAPHIFY_URL", "https://jarvis.example.com")
    cfg = config.load_gate_config(project)
    assert cfg["jarvis_server"]["url"] == "https://jarvis.example.com"
    assert "base_url" not in cfg["jarvis_server"]


def test_bedrock_model_maps_to_model_id(project, monkeypatch):
    monkeypatch.setenv("JARVIS_GRAPHIFY_BACKEND", "bedrock")
    monkeypatch.setenv("JARVIS_GRAPHIFY_MODEL", "anthropic.claude-3-5-haiku-20241022-v1:0")
    monkeypatch.setenv("JARVIS_GRAPHIFY_AWS_REGION", "eu-west-1")
    cfg = config.load_gate_config(project)
    assert cfg["bedrock"]["model_id"] == "anthropic.claude-3-5-haiku-20241022-v1:0"
    assert cfg["bedrock"]["region"] == "eu-west-1"


def test_env_alone_works_with_no_settings_file(project, monkeypatch):
    """The container / CI case: no file on disk, no credentials written."""
    monkeypatch.setenv("JARVIS_GRAPHIFY_BACKEND", "litellm")
    monkeypatch.setenv("JARVIS_GRAPHIFY_URL", "https://api.example.com/v1")
    monkeypatch.setenv("JARVIS_GRAPHIFY_API_KEY", "ci-key")
    cfg = config.load_gate_config(project)
    assert cfg["backend"] == "litellm"
    assert cfg["litellm"]["api_key"] == "ci-key"


def test_no_config_anywhere_raises_with_actionable_message(project):
    with pytest.raises(FileNotFoundError) as exc:
        config.load_gate_config(project)
    assert "jarvis-graphify configure" in str(exc.value)


def test_explicit_settings_path_skips_the_upward_search(tmp_path, project, monkeypatch):
    """JARVIS_GRAPHIFY_SETTINGS must win even when the project has its own
    file — that is the point of mounting a config in CI."""
    _write_settings(project, {"llm": {"backend": "ollama", "ollama": {"model": "ignored"}}})
    external = tmp_path / "mounted.json"
    external.write_text(json.dumps(
        {"llm": {"backend": "ollama", "ollama": {"model": "mounted-model"}}}), encoding="utf-8")
    monkeypatch.setenv("JARVIS_GRAPHIFY_SETTINGS", str(external))
    cfg = config.load_gate_config(project)
    assert cfg["ollama"]["model"] == "mounted-model"


def test_explicit_settings_path_that_is_missing_fails_loudly(project, monkeypatch):
    """Silently falling back would run the scan against the wrong backend."""
    monkeypatch.setenv("JARVIS_GRAPHIFY_SETTINGS", "/no/such/settings.json")
    with pytest.raises(FileNotFoundError) as exc:
        config.load_gate_config(project)
    assert "JARVIS_GRAPHIFY_SETTINGS" in str(exc.value)


# ── scan settings ─────────────────────────────────────────────────────────────

def test_concurrency_default(project):
    assert config.load_scan_settings(project)["concurrency"] == env.DEFAULT_CONCURRENCY


def test_concurrency_from_file(project):
    _write_settings(project, {"scan": {"concurrency": 25}})
    assert config.load_scan_settings(project)["concurrency"] == 25


def test_concurrency_env_overrides_file(project, monkeypatch):
    _write_settings(project, {"scan": {"concurrency": 25}})
    monkeypatch.setenv("JARVIS_GRAPHIFY_CONCURRENCY", "4")
    assert config.load_scan_settings(project)["concurrency"] == 4


def test_concurrency_is_floored_at_one(project, monkeypatch):
    """Zero or negative would create an invalid ThreadPoolExecutor and the
    traceback would point at the pool, not at the config that caused it."""
    monkeypatch.setenv("JARVIS_GRAPHIFY_CONCURRENCY", "0")
    assert config.load_scan_settings(project)["concurrency"] == 1


def test_mode_env_overrides_file(project, monkeypatch):
    _write_settings(project, {"mode": "claude"})
    assert config.load_settings_mode(project) == "claude"
    monkeypatch.setenv("JARVIS_GRAPHIFY_MODE", "custom_intelligence")
    assert config.load_settings_mode(project) == "custom_intelligence"


# ── registry endpoints ────────────────────────────────────────────────────────

def test_registry_urls_default_to_public(project):
    assert env.pypi_url() == env.DEFAULT_PYPI_URL
    assert env.npm_url() == env.DEFAULT_NPM_URL
    assert env.osv_url() == env.DEFAULT_OSV_URL


def test_registry_urls_can_point_at_a_mirror(monkeypatch):
    monkeypatch.setenv("JARVIS_GRAPHIFY_PYPI_URL", "https://pypi.internal/pypi/")
    assert env.pypi_url() == "https://pypi.internal/pypi"  # trailing slash normalised


def test_offline_short_circuits_registry_lookups(monkeypatch):
    from jarvis_graphify import lib_intel
    monkeypatch.setenv("JARVIS_GRAPHIFY_OFFLINE", "true")

    def _explode(*a, **k):  # pragma: no cover — must never be reached
        raise AssertionError("network call attempted while offline")

    monkeypatch.setattr(lib_intel.urllib.request, "urlopen", _explode)
    assert lib_intel._get_json("https://pypi.org/pypi/requests/json") is None


# ── documentation stays in step with the code ─────────────────────────────────

def test_every_documented_variable_uses_the_prefix():
    for name, _, _ in env.VARIABLES:
        assert name.startswith(env.PREFIX), name


def test_describe_renders_every_variable():
    out = env.describe()
    for name, _, _ in env.VARIABLES:
        assert name in out
