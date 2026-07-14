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
import urllib.error
import urllib.request
from pathlib import Path

EMB_FILE = "graph_embeddings.json"


def _endpoint_and_model(config: dict) -> tuple[str, str, str, bool]:
    """Return (embeddings_url, model, api_key, ssl_verify) from the LLM config,
    or ('', ...) when the backend has no usable embeddings endpoint."""
    backend = config.get("backend", "")
    block = config.get(backend, {}) if backend else {}
    ssl_verify = block.get("ssl_verify", True)
    api_key = block.get("api_key", "") or ""
    # explicit override wins
    model = block.get("embedding_model", "")

    if backend == "ollama":
        base = block.get("base_url", "http://127.0.0.1:11434").rstrip("/")
        return f"{base}/api/embeddings", model or "nomic-embed-text", api_key, ssl_verify
    if backend == "litellm":
        base = block.get("base_url", "").rstrip("/")
        return (f"{base}/embeddings" if base else "", model or "text-embedding-3-small",
                api_key, ssl_verify)
    if backend == "jarvis_server":
        base = block.get("url", block.get("base_url", "")).rstrip("/")
        return (f"{base}/api/v1/llm/embeddings" if base else "",
                model or "jarvis-embed", api_key, ssl_verify)
    return "", "", "", True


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
                     verbose: bool = False) -> int:
    """Embed every node that has a summary. Writes graph_embeddings.json.
    Returns the number of vectors written (0 = no endpoint / all failed)."""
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

    vectors: dict[str, list] = {}
    targets = [n for n in nodes if _node_text(n)]
    for i, n in enumerate(targets, 1):
        vec = _embed_one(url, model, api_key, _node_text(n), verify)
        if vec:
            vectors[n["id"] if isinstance(n, dict) else n.id] = vec
        if verbose and i % 25 == 0:
            print(f"    …embedded {i}/{len(targets)} nodes")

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
        label = getattr(n, "label", ""); file = getattr(n, "file", "")
        summary = getattr(n, "summary", ""); sections = {}
    else:
        label, file, summary = d.get("label", ""), d.get("file", ""), d.get("summary", "")
        sections = d.get("sections", {})
    body = summary or " ".join(f"{k}: {v}" for k, v in (sections or {}).items())
    if not body:
        return ""
    return f"{label} ({file})\n{body}"
