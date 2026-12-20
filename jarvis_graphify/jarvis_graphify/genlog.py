"""Generation logging — records every draft_code generation.

Active ONLY in jarvis_server backend mode (the managed/enterprise path). Each
generation appends an entry with token counts, machine user, machine IP, the
calling copilot/client, timestamp and verification result to:

  jarvis-graphify-out/generation_log.jsonl   (append-only source of truth)
  jarvis-graphify-out/generation_log.html    (human-readable page, re-rendered)

and — when a Jarvis server push target is configured — POSTs the entry to the
server so generations are auditable centrally.
"""
from __future__ import annotations

import json
from pathlib import Path

from .metadata import _machine_ip, _machine_user, _now
from .server import _request, load_server_config

LOG_JSONL = "generation_log.jsonl"
LOG_HTML = "generation_log.html"


def is_logging_enabled(backend: str) -> bool:
    """Log to the Jarvis server when EITHER the backend is jarvis_server, OR a
    Jarvis server push target is configured (server-config). Both mean there is
    a Jarvis server to send audit records to — covers users on the litellm
    backend pointed at their Jarvis-hosted model who also set server-config."""
    if backend == "jarvis_server":
        return True
    return load_server_config() is not None


LOG_UTIL_JSONL = "utilization_log.jsonl"


def log_utilization(out_dir: Path, project_meta: dict, event: dict) -> None:
    """Record a graph QUERY / tool call (find_symbol, who_calls, impact_of, …)
    so utilization is visible on the Jarvis server, not just generations.
    Append-only + pushed; best-effort, never raises."""
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        entry = {
            "logged_at": _now(),
            "machine_user": _machine_user(),
            "machine_ip": _machine_ip(),
            "project_name": project_meta.get("project_name", ""),
            "project_uuid": project_meta.get("project_uuid", ""),
            **event,
        }
        with (out_dir / LOG_UTIL_JSONL).open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        cfg = load_server_config()
        if cfg:
            payload = json.dumps({"project_uuid": entry["project_uuid"],
                                  "utilization": entry}, ensure_ascii=False).encode()
            _request(cfg, "POST",
                     f"/api/v1/projects/{entry['project_uuid'] or 'unknown'}/utilization",
                     payload, "application/json")
    except Exception:
        pass


def log_generation(out_dir: Path, project_meta: dict, entry_extra: dict) -> dict:
    """Append one generation record and re-render the HTML page.
    entry_extra carries: client, plan_summary, targets, generation_tokens_est,
    attempts, verified, unknown_symbols."""
    out_dir.mkdir(parents=True, exist_ok=True)
    entry = {
        "logged_at": _now(),
        "machine_user": _machine_user(),
        "machine_ip": _machine_ip(),
        "project_name": project_meta.get("project_name", ""),
        "project_uuid": project_meta.get("project_uuid", ""),
        **entry_extra,
    }
    with (out_dir / LOG_JSONL).open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    _render_html(out_dir)
    _push(project_meta, entry)
    return entry


def _read_all(out_dir: Path) -> list[dict]:
    p = out_dir / LOG_JSONL
    if not p.exists():
        return []
    rows = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                rows.append(json.loads(line))
            except Exception:
                pass
    return rows


def _push(project_meta: dict, entry: dict) -> None:
    cfg = load_server_config()
    if not cfg:
        return
    try:
        payload = json.dumps({"project_uuid": project_meta.get("project_uuid", ""),
                              "generation": entry}, ensure_ascii=False).encode()
        _request(cfg, "POST",
                 f"/api/v1/projects/{project_meta.get('project_uuid','unknown')}/generations",
                 payload, "application/json")
    except Exception:
        pass  # logging must never break generation


def _render_html(out_dir: Path) -> None:
    rows = _read_all(out_dir)
    total_tokens = sum(r.get("generation_tokens_est", 0) for r in rows)
    verified = sum(1 for r in rows if r.get("verified"))
    trs = "\n".join(
        f"<tr class='{'ok' if r.get('verified') else 'bad'}'>"
        f"<td>{_esc(r.get('logged_at',''))}</td>"
        f"<td>{_esc(r.get('client','?'))}</td>"
        f"<td>{_esc(r.get('machine_user',''))}</td>"
        f"<td>{_esc(r.get('machine_ip',''))}</td>"
        f"<td>{_esc(str(r.get('generation_tokens_est',0)))}</td>"
        f"<td>{_esc(str(r.get('attempts',1)))}</td>"
        f"<td>{'✓' if r.get('verified') else '✗ '+_esc(', '.join(r.get('unknown_symbols',[])))}</td>"
        f"<td title='{_esc(r.get('plan_summary',''))}'>{_esc(r.get('plan_summary','')[:60])}</td>"
        "</tr>"
        for r in reversed(rows))
    html = _HTML.replace("__ROWS__", trs).replace("__TOTAL__", str(len(rows))) \
        .replace("__TOKENS__", f"{total_tokens:,}").replace("__VERIFIED__", str(verified))
    (out_dir / LOG_HTML).write_text(html, encoding="utf-8")


def _esc(s: str) -> str:
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


_HTML = """<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8">
<title>jarvis-graphify — generation log</title><style>
body{background:#0b0e17;color:#dde3f0;font-family:-apple-system,Segoe UI,sans-serif;margin:0;padding:20px}
h1{font-size:18px}h1 span{color:#5B8DEF}
.stat{display:inline-block;background:#121627;border:1px solid #262c49;border-radius:8px;padding:8px 14px;margin:6px 8px 14px 0;font-size:13px}
.stat b{color:#5B8DEF;font-size:16px}
table{width:100%;border-collapse:collapse;font-size:12px}
th,td{text-align:left;padding:6px 9px;border-bottom:1px solid #1c2138;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:340px}
th{color:#8a92ad;text-transform:uppercase;font-size:10px;letter-spacing:.06em}
tr.ok td:nth-child(7){color:#59A14F}tr.bad td:nth-child(7){color:#FF5252}
tr:hover{background:#121627}
</style></head><body>
<h1>🗺 jarvis-<span>graphify</span> · generation log <span style="color:#565e7d;font-size:12px">(jarvis_server mode)</span></h1>
<div class="stat">Generations <b>__TOTAL__</b></div>
<div class="stat">Est. generation tokens <b>__TOKENS__</b></div>
<div class="stat">Verified clean <b>__VERIFIED__</b></div>
<table><thead><tr>
<th>Time (UTC)</th><th>Copilot</th><th>User</th><th>Machine IP</th>
<th>Gen tokens</th><th>Attempts</th><th>Verified</th><th>Plan</th>
</tr></thead><tbody>
__ROWS__
</tbody></table></body></html>"""
