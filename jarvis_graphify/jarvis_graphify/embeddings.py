"""Semantic index — embed node summaries so search works by MEANING, not keywords.

Build phase (during scan/render): each node's summary → a vector, saved to
graph_embeddings.json next to graph.json.
Query phase (ask / find / MCP): embed the query → cosine vs node vectors.

Embeddings use an OpenAI-compatible /embeddings endpoint derived from the
configured LLM backend (litellm / jarvis_server / ollama). If no embedding
endpoint is reachable, the index is simply not built and callers fall back to
keyword search — semantic is a bonus, never a hard dependency.
"""
from __future__ import annotations

import json
import ssl
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import env

EMB_FILE = "graph_embeddings.json"
DEFAULT_CONCURRENCY = env.DEFAULT_CONCURRENCY  # nodes embedded in parallel; see config.load_scan_settings

# Small, fast, local default for the Ollama embeddings provider.
DEFAULT_OLLAMA_EMBED_MODEL = env.DEFAULT_EMBED_MODEL  # 274MB, 768-dim; tiny alt: all-minilm
DEFAULT_OLLAMA_URL = env.DEFAULT_OLLAMA_URL


def _endpoint_and_model(config: dict) -> tuple[str, str, str, bool]:
    """Return (embeddings_url, model, api_key, ssl_verify).

    Priority:
      1. A dedicated `embeddings` block (llm.embeddings) — lets embeddings run on a
         different provider than chat (e.g. chat on jarvis_server/litellm, embeddings
         on a small LOCAL ollama model). provider: ollama | jarvis_server | litellm/openai.
      2. Otherwise derive from the chat backend (ollama/litellm/jarvis_server).
    Returns ('', ...) when no usable embeddings endpoint is configured.
    """
    emb = config.get("embeddings") or {}
    if emb.get("provider") or emb.get("url") or emb.get("base_url"):
        provider = emb.get("provider", "ollama")
        model = emb.get("model", "") or (DEFAULT_OLLAMA_EMBED_MODEL if provider == "ollama"
                                         else "text-embedding-3-small")
        key = emb.get("api_key", "") or ""
        ssl_verify = emb.get("ssl_verify", True)
        if provider == "ollama":
            base = (emb.get("url") or emb.get("base_url") or DEFAULT_OLLAMA_URL).rstrip("/")
            return f"{base}/api/embeddings", model, key, ssl_verify
        if provider == "jarvis_server":
            base = (emb.get("url") or emb.get("base_url") or "").rstrip("/")
            return (f"{base}/api/v1/llm/embeddings" if base else "", model, key, ssl_verify)
        # litellm / openai style
        base = (emb.get("url") or emb.get("base_url") or "").rstrip("/")
        return (f"{base}/embeddings" if base else "", model, key, ssl_verify)

    # ── fall back to the chat backend ──
    backend = config.get("backend", "")
    block = config.get(backend, {}) if backend else {}
    ssl_verify = block.get("ssl_verify", True)
    api_key = block.get("api_key", "") or ""
    model = block.get("embedding_model", "")

    if backend == "ollama":
        base = block.get("base_url", DEFAULT_OLLAMA_URL).rstrip("/")
        return f"{base}/api/embeddings", model or DEFAULT_OLLAMA_EMBED_MODEL, api_key, ssl_verify
    if backend == "litellm":
        base = block.get("base_url", "").rstrip("/")
        return (f"{base}/embeddings" if base else "", model or "text-embedding-3-small",
                api_key, ssl_verify)
    if backend == "jarvis_server":
        base = block.get("url", block.get("base_url", "")).rstrip("/")
        return (f"{base}/api/v1/llm/embeddings" if base else "",
                model or "jarvis-embed", api_key, ssl_verify)
    return "", "", "", True


# ── Ollama provisioning (download + ready the small embedding model) ───────────

def ensure_ollama_ready(model: str = DEFAULT_OLLAMA_EMBED_MODEL,
                        base_url: str = DEFAULT_OLLAMA_URL) -> tuple[bool, str]:
    """Make a local Ollama embedding model READY: verify the server is up and pull
    the model if missing. Returns (ok, message). Best-effort, never raises."""
    import shutil
    import subprocess
    base = base_url.rstrip("/")

    # 1. Is the ollama server reachable?
    try:
        req = urllib.request.Request(f"{base}/api/tags")
        with urllib.request.urlopen(req, timeout=5) as resp:
            tags = json.loads(resp.read())
        have = {m.get("name", "").split(":")[0] for m in tags.get("models", [])}
    except Exception:
        if not shutil.which("ollama"):
            return False, ("Ollama is not installed. Install from https://ollama.com/download, "
                           "then re-run:  jarvis-graphify configure --embedding-model " + model)
        # server not running — try to start it in the background
        try:
            subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        except Exception:
            pass
        have = set()

    short = model.split(":")[0]
    if short in have:
        return True, f"Ollama embedding model '{model}' is ready."

    # 2. Pull the model (downloads it, makes it ready)
    if not shutil.which("ollama"):
        return False, ("Ollama CLI not found to pull the model. Install Ollama, then: "
                       f"ollama pull {model}")
    try:
        print(f"  Downloading Ollama embedding model '{model}' (one-time)…")
        r = subprocess.run(["ollama", "pull", model], timeout=1800)
        if r.returncode == 0:
            return True, f"Ollama embedding model '{model}' downloaded and ready."
        return False, f"`ollama pull {model}` failed (exit {r.returncode})."
    except Exception as exc:
        return False, f"Could not pull '{model}': {exc}"


def _ctx(verify: bool) -> ssl.SSLContext | None:
    if verify:
        return None
    c = ssl.create_default_context()
    c.check_hostname = False
    c.verify_mode = ssl.CERT_NONE
    return c


def _embed_one(url: str, model: str, api_key: str, text: str, verify: bool) -> list | None:
    """One embedding request. Handles both OpenAI ({data:[{embedding}]}) and
    Ollama ({embedding:[...]}) response shapes. Returns None on any failure."""
    ollama = url.endswith("/api/embeddings")
    payload = json.dumps({"model": model, "prompt": text} if ollama
                         else {"model": model, "input": text}).encode()
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    for ctx in (_ctx(verify), _ctx(False)):   # 2nd pass tolerates corp MITM certs
        try:
            with urllib.request.urlopen(req, timeout=30, context=ctx) as resp:
                data = json.loads(resp.read())
            if ollama:
                return data.get("embedding")
            return data["data"][0]["embedding"]
        except urllib.error.URLError as exc:
            if "CERTIFICATE_VERIFY_FAILED" in str(exc):
                continue
            return None
        except Exception:
            return None
    return None


def embed_text(config: dict, text: str) -> list | None:
    """Public: embed a single query string (used by ask/find/MCP at query time)."""
    url, model, api_key, verify = _endpoint_and_model(config)
    if not url:
        return None
    return _embed_one(url, model, api_key, text[:4000], verify)


def build_embeddings(nodes: list, config: dict, out_dir: Path,
                     verbose: bool = False, concurrency: int = DEFAULT_CONCURRENCY) -> int:
    """Embed every node that has a summary. Writes graph_embeddings.json.
    Returns the number of vectors written (0 = no endpoint / all failed).

    Each node is an independent embedding HTTP call, so they run in a thread pool
    of `concurrency` workers (default 10, configurable via
    `jarvis-graphify configure --concurrency N`) instead of one at a time.
    """
    url, model, api_key, verify = _endpoint_and_model(config)
    if not url:
        return 0

    # probe once — if the endpoint is dead, skip silently (keyword search still works)
    if _embed_one(url, model, api_key, "healthcheck", verify) is None:
        if verbose:
            import sys
            print(f"    ~ embeddings endpoint unreachable ({url}) — semantic search skipped",
                  file=sys.stderr)
        return 0

    concurrency = max(1, int(concurrency or DEFAULT_CONCURRENCY))
    targets = [n for n in nodes if _node_text(n)]

    vectors: dict[str, list] = {}
    lock = threading.Lock()
    done = 0

    def _one(n):
        return n, _embed_one(url, model, api_key, _node_text(n), verify)

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(_one, n) for n in targets]
        for future in as_completed(futures):
            n, vec = future.result()
            if vec:
                with lock:
                    vectors[n["id"] if isinstance(n, dict) else n.id] = vec
            if verbose:
                with lock:
                    done += 1
                    d = done
                if d % 25 == 0:
                    print(f"    …embedded {d}/{len(targets)} nodes")

    if not vectors:
        return 0
    (out_dir / EMB_FILE).write_text(
        json.dumps({"model": model, "dim": len(next(iter(vectors.values()))),
                    "vectors": vectors}, ensure_ascii=False),
        encoding="utf-8")
    return len(vectors)


def _node_text(n) -> str:
    """Text to embed: label + file + all summary sections."""
    d = n if isinstance(n, dict) else None
    if d is None:
        label = getattr(n, "label", "")
        file = getattr(n, "file", "")
        summary = getattr(n, "summary", "")
        sections = {}
    else:
        label, file, summary = d.get("label", ""), d.get("file", ""), d.get("summary", "")
        sections = d.get("sections", {})
    body = summary or " ".join(f"{k}: {v}" for k, v in (sections or {}).items())
    if not body:
        return ""
    return f"{label} ({file})\n{body}"
