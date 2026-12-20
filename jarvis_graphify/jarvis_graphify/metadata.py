"""Project identity + versioned scan history — jarvis-graphify-out/project_meta.json.

Every scan appends an entry with an incremented version tag (<project>_v<N>) plus
who/where/when details: machine user, machine IP, project path, scan datetime.
"""
from __future__ import annotations

import getpass
import json
import re
import shutil
import socket
import uuid
from datetime import datetime, timezone
from pathlib import Path

META_FILE = "project_meta.json"
HISTORY_DIR = "history"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _machine_user() -> str:
    try:
        return getpass.getuser()
    except Exception:
        return "unknown"


def _machine_ip() -> str:
    """Outbound-interface IP. The UDP connect sends no packets — it only
    resolves which local address would be used to reach the internet."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
        finally:
            s.close()
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"


def safe_project_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name).strip("_") or "project"


def load_project_meta(root: Path, out_dir: Path) -> dict:
    """Load project_meta.json, creating stable identity fields on first scan.

    project_uuid is generated once and never changes; per-machine fields
    (path, user, ip) are refreshed on every load so the latest scan reflects
    where it actually ran.
    """
    meta_path = out_dir / META_FILE
    meta: dict = {}
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            meta = {}

    meta.setdefault("project_name", safe_project_name(root.name))
    meta.setdefault("project_uuid", str(uuid.uuid4()))
    meta.setdefault("created_at", _now())
    meta["project_path"] = str(root)
    meta["machine_user"] = _machine_user()
    meta["machine_ip"] = _machine_ip()
    meta.setdefault("scans", [])
    return meta


def record_scan(meta: dict, out_dir: Path, graph: dict, scan_type: str = "scan") -> dict:
    """Append a scan entry with the next version number, persist project_meta.json,
    and return the new entry."""
    version = max((s.get("version", 0) for s in meta["scans"]), default=0) + 1
    entry = {
        "version": version,
        "version_tag": f"{meta['project_name']}_v{version}",
        "scan_type": scan_type,
        "scanned_at": _now(),
        "project_path": meta["project_path"],
        "machine_user": meta["machine_user"],
        "machine_ip": meta["machine_ip"],
        "nodes": len(graph.get("nodes", [])),
        "edges": len(graph.get("edges", [])),
        "entry_points": len(graph.get("entry_points", [])),
        "sensitive_files": len(graph.get("sensitive_files", [])),
    }
    meta["scans"].append(entry)
    meta["last_scan_at"] = entry["scanned_at"]
    meta["last_version"] = version
    meta["last_version_tag"] = entry["version_tag"]

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / META_FILE).write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return entry


def scan_meta_block(meta: dict, entry: dict) -> dict:
    """Compact metadata block embedded into graph.json (identity + this scan,
    without the full scan history)."""
    return {
        "project_name": meta["project_name"],
        "project_uuid": meta["project_uuid"],
        "created_at": meta["created_at"],
        "project_path": meta["project_path"],
        "machine_user": meta["machine_user"],
        "machine_ip": meta["machine_ip"],
        **entry,
    }


def snapshot_outputs(out_dir: Path, version_tag: str, files: list[Path]) -> Path:
    """Copy this scan's outputs into history/<project>_v<N>/ so every version
    stays browsable after later scans overwrite the top-level files."""
    hist = out_dir / HISTORY_DIR / version_tag
    hist.mkdir(parents=True, exist_ok=True)
    for f in files:
        if f.exists():
            shutil.copy2(f, hist / f.name)
    return hist
