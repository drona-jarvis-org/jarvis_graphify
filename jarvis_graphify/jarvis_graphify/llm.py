"""LLM backend caller — supports ollama and litellm (OpenAI-compat)."""
from __future__ import annotations
import json
import os
import ssl
import urllib.request
import urllib.error


def _make_ssl_context(verify: bool) -> ssl.SSLContext | None:
    """Return a permissive SSL context when verify=False (corporate / self-signed certs)."""
    if verify:
        return None  # urllib default — full verification
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def call_llm(config: dict, prompt: str, system: str = "") -> str:
    """Call the configured LLM backend and return the response text.

    config is the parsed cursor_gate_config.json dict.
    Set  "ssl_verify": false  in the backend block to skip cert verification
    (useful for corporate/self-signed endpoints).
    """
    backend = config.get("backend", "ollama")
    if backend == "ollama":
        return _call_ollama(config["ollama"], prompt, system)
    elif backend == "litellm":
        return _call_litellm(config["litellm"], prompt, system)
    else:
        raise ValueError(f"Unknown backend: {backend!r}. Supported: ollama, litellm")


def _call_ollama(cfg: dict, prompt: str, system: str) -> str:
    base_url = cfg.get("base_url", "http://127.0.0.1:11434").rstrip("/")
    model = cfg["model"]
    ssl_ctx = _make_ssl_context(cfg.get("ssl_verify", True))

    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload = json.dumps({"model": model, "messages": messages, "stream": False}).encode()
    req = urllib.request.Request(
        f"{base_url}/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120, context=ssl_ctx) as resp:
        raw = resp.read()
    if not raw or not raw.strip():
        raise RuntimeError("Ollama returned an empty response — is the model loaded? Run: ollama list")
    data = json.loads(raw)
    return data.get("message", {}).get("content", "").strip()


def _call_litellm(cfg: dict, prompt: str, system: str) -> str:
    base_url = cfg.get("base_url", "").rstrip("/")
    model = cfg["model"]
    ssl_ctx = _make_ssl_context(cfg.get("ssl_verify", True))

    api_key = cfg.get("api_key") or ""
    if not api_key and cfg.get("api_key_env"):
        api_key = os.environ.get(cfg["api_key_env"], "")

    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload = json.dumps({"model": model, "messages": messages, "max_tokens": 1024}).encode()
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    url = f"{base_url}/chat/completions" if base_url else "https://api.openai.com/v1/chat/completions"
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120, context=ssl_ctx) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")
        raise RuntimeError(f"LLM request failed HTTP {exc.code}: {body[:300]}") from exc
    if not raw or not raw.strip():
        raise RuntimeError("LiteLLM returned an empty response body — check your endpoint and model name")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"LLM returned non-JSON: {raw[:200].decode(errors='replace')}") from exc
    return data["choices"][0]["message"]["content"].strip()
