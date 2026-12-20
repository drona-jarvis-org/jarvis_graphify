"""EXPERIMENTAL — live library intelligence fetched from the internet.

For every library node the scanner found, query public registries:
  · PyPI  (pypi.org)          — latest version + release dates  (Python imports)
  · npm   (registry.npmjs.org) — latest version + release dates  (JS/TS imports)
  · OSV   (api.osv.dev)        — known vulnerabilities and the version they are fixed in

All three endpoints are overridable (JARVIS_GRAPHIFY_PYPI_URL / _NPM_URL /
_OSV_URL) so the scan can be pointed at an internal mirror, and
JARVIS_GRAPHIFY_OFFLINE turns the whole stage off.

Results are stored on each import node as `lib_meta` and rendered in graph.html
and graph_understanding.md. Fully optional: short timeouts, silent per-library
fallback when offline, and `--offline` disables it entirely.
"""
from __future__ import annotations

import json
import ssl
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

from . import env

_TIMEOUT = env.env_int("REGISTRY_TIMEOUT") or 6  # seconds per request — never let a registry stall the scan
DEFAULT_CONCURRENCY = env.DEFAULT_CONCURRENCY  # libraries looked up in parallel; see config.load_scan_settings

_ECOSYSTEM_BY_EXT = {
    ".py": "PyPI",
    ".js": "npm", ".ts": "npm", ".tsx": "npm", ".jsx": "npm",
    ".go": "Go",
    ".java": "Maven", ".kt": "Maven",
    ".rs": "crates.io",
    ".rb": "RubyGems",
    ".php": "Packagist",
}


def _unverified_ctx() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _get_json(url: str, payload: dict | None = None) -> dict | None:
    # JARVIS_GRAPHIFY_OFFLINE short-circuits every lookup. On an air-gapped
    # build each call would otherwise burn the full timeout before failing.
    if env.offline():
        return None
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        url, data=data, method="POST" if data else "GET",
        headers={"Content-Type": "application/json",
                 "User-Agent": "jarvis-graphify"},
    )
    for ctx in (ssl.create_default_context(), _unverified_ctx()):
        # Second pass tolerates corporate MITM proxies (self-signed chains).
        # Acceptable here: read-only public registry data, nothing sent.
        try:
            with urllib.request.urlopen(req, timeout=_TIMEOUT, context=ctx) as resp:
                return json.loads(resp.read())
        except urllib.error.URLError as exc:
            if "CERTIFICATE_VERIFY_FAILED" in str(exc):
                continue
            return None
        except Exception:
            return None
    return None


def _age_years(iso: str) -> float | None:
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return round((datetime.now(timezone.utc) - dt).days / 365.25, 1)
    except Exception:
        return None


# ── Registry lookups ──────────────────────────────────────────────────────────

def _pypi(name: str) -> dict:
    data = _get_json(f"{env.pypi_url()}/{name}/json")
    if not data:
        return {}
    info = data.get("info", {})
    releases = data.get("releases", {})
    dates = [f["upload_time_iso_8601"] for files in releases.values()
             for f in files if f.get("upload_time_iso_8601")]
    out = {"registry": "PyPI", "latest_version": info.get("version", "")}
    if dates:
        first, last = min(dates), max(dates)
        out["first_released"] = first[:10]
        out["latest_released"] = last[:10]
        age = _age_years(first)
        if age is not None:
            out["age_years"] = age
    return out


def _npm(name: str) -> dict:
    data = _get_json(f"{env.npm_url()}/{name}")
    if not data:
        return {}
    latest = (data.get("dist-tags") or {}).get("latest", "")
    times = data.get("time", {})
    out = {"registry": "npm", "latest_version": latest}
    if times.get("created"):
        out["first_released"] = times["created"][:10]
        age = _age_years(times["created"])
        if age is not None:
            out["age_years"] = age
    if latest and times.get(latest):
        out["latest_released"] = times[latest][:10]
    return out


def _osv(name: str, ecosystem: str) -> dict:
    data = _get_json(env.osv_url(),
                     {"package": {"name": name, "ecosystem": ecosystem}})
    if not data or not data.get("vulns"):
        return {"osv_vuln_count": 0, "osv_vulns": []}
    vulns = []
    for v in data["vulns"][:8]:
        fixed = ""
        for aff in v.get("affected", []):
            for rng in aff.get("ranges", []):
                for ev in rng.get("events", []):
                    if ev.get("fixed"):
                        fixed = ev["fixed"]
        vulns.append({
            "id": v.get("id", ""),
            "summary": (v.get("summary") or v.get("details", ""))[:140],
            "fixed_in": fixed,   # empty ⇒ not fixed / no fix version published
        })
    return {"osv_vuln_count": len(data["vulns"]), "osv_vulns": vulns}


# ── Public API ────────────────────────────────────────────────────────────────

def fetch_lib_intel(name: str, ecosystem: str) -> dict:
    """One library: registry facts + OSV vulnerabilities. {} when unreachable."""
    intel: dict = {}
    if ecosystem == "PyPI":
        intel.update(_pypi(name))
    elif ecosystem == "npm":
        intel.update(_npm(name))
    if ecosystem in ("PyPI", "npm", "Go", "Maven", "crates.io", "RubyGems", "Packagist"):
        intel.update(_osv(name, ecosystem))
    if intel:
        intel["ecosystem"] = ecosystem
        intel["fetched_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        intel["experimental"] = True
    return intel


def ecosystem_for(node) -> str:
    file = getattr(node, "file", None) or (node.get("file") if isinstance(node, dict) else "")
    ext = "." + file.rsplit(".", 1)[-1].lower() if file and "." in file else ""
    return _ECOSYSTEM_BY_EXT.get(ext, "")


def enrich_libraries_online(nodes, verbose: bool = False,
                            concurrency: int = DEFAULT_CONCURRENCY) -> int:
    """Fetch live intel for every import node (ScanResult nodes or graph dicts).
    Returns how many libraries got data. Never raises — offline just yields 0.

    Each library requires 1-2 blocking HTTP calls (PyPI/npm + OSV.dev); these are
    independent per library, so they run in a thread pool of `concurrency` workers
    (default 10, configurable via `jarvis-graphify configure --concurrency N`)
    instead of one registry request at a time.
    """
    imports = [n for n in nodes
               if (getattr(n, "kind", None) or (isinstance(n, dict) and n.get("kind"))) == "import"]
    concurrency = max(1, int(concurrency or DEFAULT_CONCURRENCY))

    def _lookup(n):
        name = getattr(n, "label", None) or n["label"]
        eco = ecosystem_for(n)
        if not eco:
            return None
        intel = fetch_lib_intel(name, eco)
        return (n, name, intel)

    done = 0
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(_lookup, n) for n in imports]
        for future in as_completed(futures):
            result = future.result()
            if result is None:
                continue
            n, name, intel = result
            if not intel:
                if verbose:
                    print(f"    ~ {name}: registry unreachable (offline?)", file=sys.stderr)
                continue
            if isinstance(n, dict):
                n["lib_meta"] = intel
            else:
                # ScanResult path: graph_builder parses source_snippet JSON → lib_meta
                n.source_snippet = json.dumps(intel)
            done += 1
            if verbose:
                v = intel.get("latest_version", "?")
                c = intel.get("osv_vuln_count", 0)
                print(f"    ✓ {name}: latest {v} · {c} known vuln(s)", file=sys.stderr)
    return done
