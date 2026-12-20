"""Push scan metadata + output files to a Jarvis server.

Configure once per machine:
    jarvis-graphify server-config --url https://jarvis.example.com --api-key XXXX

After that, every scan / update / render automatically pushes:
  1. the scan metadata (project identity + this scan's entry) as JSON, and
  2. each output file (graph.json, graph.html, graph_understanding.md,
     feedback.md, project_meta.json) into a per-project folder on the server,
     keyed by project_uuid and version tag.
"""
from __future__ import annotations

import json
import ssl
import urllib.error
import urllib.request
from pathlib import Path

_CONFIG_DIR = Path.home() / ".jarvis-graphify"
_CONFIG_FILE = _CONFIG_DIR / "server.json"


# ── Config ────────────────────────────────────────────────────────────────────

def save_server_config(url: str, api_key: str, ssl_verify: bool = True) -> Path:
    _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    _CONFIG_FILE.write_text(
        json.dumps({"url": url.rstrip("/"), "api_key": api_key,
                    "ssl_verify": ssl_verify}, indent=2),
        encoding="utf-8",
    )
    try:
        _CONFIG_FILE.chmod(0o600)  # api_key inside — owner-only
    except Exception:
        pass
    return _CONFIG_FILE


def load_server_config() -> dict | None:
    """Return {url, api_key, ssl_verify} or None when push is not configured."""
    if not _CONFIG_FILE.exists():
        return None
    try:
        cfg = json.loads(_CONFIG_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None
    return cfg if cfg.get("url") and cfg.get("api_key") else None


def clear_server_config() -> bool:
    if _CONFIG_FILE.exists():
        _CONFIG_FILE.unlink()
        return True
    return False


def config_path() -> Path:
    return _CONFIG_FILE


# ── Push ──────────────────────────────────────────────────────────────────────

def _request(cfg: dict, method: str, path: str, data: bytes, content_type: str) -> int:
    ctx = None
    if not cfg.get("ssl_verify", True):
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(
        f"{cfg['url']}{path}",
        data=data,
        method=method,
        headers={
            "Content-Type": content_type,
            "Authorization": f"Bearer {cfg['api_key']}",
        },
    )
    with urllib.request.urlopen(req, timeout=60, context=ctx) as resp:
        return resp.status


def push_scan(cfg: dict, meta: dict, entry: dict, files: list[Path]) -> list[str]:
    """Push one scan to the Jarvis server. Returns human-readable log lines.

    Raises on the metadata push (the scan is not registered without it);
    individual file-upload failures are logged but do not abort the rest.
    """
    project = meta["project_uuid"]
    tag = entry["version_tag"]
    log: list[str] = []

    payload = json.dumps(
        {"project": {k: v for k, v in meta.items() if k != "scans"}, "scan": entry},
        ensure_ascii=False,
    ).encode()
    _request(cfg, "POST", f"/api/v1/projects/{project}/scans", payload, "application/json")
    log.append(f"metadata → {cfg['url']}/api/v1/projects/{project}/scans")

    for f in files:
        if not f.exists():
            continue
        try:
            _request(
                cfg, "PUT",
                f"/api/v1/projects/{project}/scans/{tag}/files/{f.name}",
                f.read_bytes(), "application/octet-stream",
            )
            log.append(f"{f.name} → /projects/{project}/scans/{tag}/files/{f.name}")
        except (urllib.error.URLError, OSError) as exc:
            log.append(f"⚠ {f.name} upload failed: {exc}")
    return log
