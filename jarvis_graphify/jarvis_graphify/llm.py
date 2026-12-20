"""LLM backend caller — supports ollama, litellm, and bedrock."""
from __future__ import annotations

import json
import os
import ssl
import urllib.error
import urllib.request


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

    Supported backends:
      ollama   — local or self-hosted Ollama server
      litellm  — LiteLLM proxy, vLLM, TensorRT-LLM, OpenRouter, any OpenAI-compatible API
      bedrock  — AWS Bedrock (Claude, Llama, Mistral, etc.)
    """
    backend = config.get("backend", "ollama")
    if backend == "ollama":
        return _call_ollama(config["ollama"], prompt, system)
    elif backend == "litellm":
        return _call_litellm(config["litellm"], prompt, system)
    elif backend == "jarvis_server":
        return _call_jarvis_server(config["jarvis_server"], prompt, system)
    elif backend == "bedrock":
        return _call_bedrock(config["bedrock"], prompt, system)
    else:
        raise ValueError(
            f"Unknown backend: {backend!r}. Supported: ollama, litellm, jarvis_server, bedrock"
        )


# ── Jarvis server ─────────────────────────────────────────────────────────────

def _call_jarvis_server(cfg: dict, prompt: str, system: str) -> str:
    """Call a Jarvis server's hosted model (OpenAI-compatible chat endpoint).

    The server decides which model to use unless one is set explicitly.
    Config keys:
      url        — Jarvis server base URL (e.g. https://jarvis.example.com)
      api_key    — Jarvis API key (Bearer)
      model      — optional; server default is used when omitted
      ssl_verify — set false for corporate / self-signed certs (default: true)
    """
    base = cfg.get("url", cfg.get("base_url", "")).rstrip("/")
    if not base:
        raise ValueError("jarvis_server backend needs 'url' — run: jarvis-graphify configure")
    try:
        return _call_litellm(
            {
                "base_url": f"{base}/api/v1/llm",
                "model": cfg.get("model") or "jarvis-default",
                "api_key": cfg.get("api_key", ""),
                "ssl_verify": cfg.get("ssl_verify", True),
                "timeout": cfg.get("timeout", 60),
            },
            prompt, system,
        )
    except RuntimeError as exc:
        if "404" in str(exc):
            raise RuntimeError(
                f"Jarvis server at {base} has no LLM endpoint "
                f"({base}/api/v1/llm/chat/completions returned 404).\n"
                f"Check the URL, or switch backend:  jarvis-graphify configure"
            ) from exc
        raise


# ── Ollama ────────────────────────────────────────────────────────────────────

def _call_ollama(cfg: dict, prompt: str, system: str) -> str:
    """Call a local or self-hosted Ollama server.

    Supports any model served by Ollama (qwen, llama, mistral, phi, gemma, etc.)
    Config keys:
      base_url   — Ollama server URL (default: http://127.0.0.1:11434)
      model      — model name as shown in `ollama list`
      ssl_verify — set false for self-signed TLS certs (default: true)
      timeout    — seconds per request (default: 60; raise for slow self-hosted models)
    """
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
    try:
        with urllib.request.urlopen(req, timeout=int(cfg.get("timeout", 60)), context=ssl_ctx) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise RuntimeError(
                f"Ollama returned 404 — model '{model}' is not available on {base_url}.\n"
                f"Pull it first:  ollama pull {model}\n"
                f"Or point at the right model:  jarvis-graphify configure --mode ollama "
                f"--url {base_url} --model_name <model>"
            ) from exc
        body = exc.read().decode(errors="replace")
        raise RuntimeError(f"Ollama HTTP {exc.code}: {body[:200]}") from exc
    if not raw or not raw.strip():
        raise RuntimeError("Ollama returned an empty response — is the model loaded? Run: ollama list")
    data = json.loads(raw)
    return data.get("message", {}).get("content", "").strip()


# ── LiteLLM / OpenAI-compatible ───────────────────────────────────────────────

def _call_litellm(cfg: dict, prompt: str, system: str) -> str:
    """Call any OpenAI-compatible API endpoint.

    Works with:
      - LiteLLM proxy server (self-hosted unified gateway)
      - Self-hosted models via vLLM, TensorRT-LLM, or custom Python OpenAI-style APIs
      - OpenRouter (https://openrouter.ai) — access 100+ models via one API
      - Azure OpenAI, OpenAI, Groq, Together AI, Anyscale, etc.
      - Any server that implements the /chat/completions endpoint

    Config keys:
      base_url    — API base URL (e.g. http://localhost:8000 or https://openrouter.ai/api/v1)
      model       — model name as accepted by the endpoint
      api_key     — API key / bearer token (or set via api_key_env)
      api_key_env — env var name to read the key from (e.g. "OPENROUTER_API_KEY")
      ssl_verify  — set false for self-signed/corporate TLS certs (default: true)
      timeout     — seconds per request (default: 60; raise for slow self-hosted models)
    """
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

    # generous output budget — reasoning models (gpt-oss, o-series, R1) burn tokens
    # on hidden reasoning BEFORE the visible answer; a small cap returns empty content
    payload = json.dumps({"model": model, "messages": messages,
                          "max_tokens": int(cfg.get("max_tokens", 8192))}).encode()
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    url = f"{base_url}/chat/completions" if base_url else "https://api.openai.com/v1/chat/completions"
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=int(cfg.get("timeout", 60)), context=ssl_ctx) as resp:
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
    choice = (data.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    content = (msg.get("content") or msg.get("reasoning_content")
               or choice.get("text") or "")
    content = content.strip()
    if not content:
        raise RuntimeError(f"empty completion from server: {str(data)[:200]}")
    return content


# ── AWS Bedrock ───────────────────────────────────────────────────────────────

def _call_bedrock(cfg: dict, prompt: str, system: str) -> str:
    """Call AWS Bedrock using the Converse API.

    Supports any foundation model available on Bedrock:
      Anthropic Claude  — anthropic.claude-3-5-haiku-20241022-v1:0
      Meta Llama        — meta.llama3-3-70b-instruct-v1:0
      Mistral           — mistral.mistral-large-2402-v1:0
      Amazon Titan      — amazon.titan-text-premier-v1:0
      Cohere Command    — cohere.command-r-plus-v1:0
      AI21 Jamba        — ai21.jamba-1-5-large-v1:0

    Credentials (in priority order):
      1. Explicit keys in settings.json  (aws_access_key_id / aws_secret_access_key)
      2. Environment variables           AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY / AWS_SESSION_TOKEN
      3. AWS profile / ~/.aws/credentials (boto3 default credential chain)
      4. IAM role attached to EC2 / ECS / Lambda (no keys needed)

    Config keys:
      model_id              — Bedrock model ID (required)
      region                — AWS region (default: us-east-1)
      aws_access_key_id     — optional; falls back to env/profile/role
      aws_secret_access_key — optional; falls back to env/profile/role
      aws_session_token     — optional; for temporary STS credentials
    """
    try:
        import boto3
    except ImportError as exc:
        raise RuntimeError(
            "boto3 is required for AWS Bedrock.\n"
            "Install it:  pip install boto3\n"
            "Or add to your venv:  pip install 'jarvis-graphify[bedrock]'"
        ) from exc

    region   = cfg.get("region") or os.environ.get("AWS_DEFAULT_REGION", "us-east-1")
    model_id = cfg["model_id"]

    # Explicit credentials in config override env/profile chain
    kwargs: dict = {"region_name": region}
    if cfg.get("aws_access_key_id"):
        kwargs["aws_access_key_id"]     = cfg["aws_access_key_id"]
        kwargs["aws_secret_access_key"] = cfg["aws_secret_access_key"]
        if cfg.get("aws_session_token"):
            kwargs["aws_session_token"] = cfg["aws_session_token"]

    client = boto3.client("bedrock-runtime", **kwargs)

    # Build Converse API request (unified format across all Bedrock models)
    converse_kwargs: dict = {
        "modelId": model_id,
        "messages": [{"role": "user", "content": [{"text": prompt}]}],
        "inferenceConfig": {"maxTokens": 1024},
    }
    if system:
        converse_kwargs["system"] = [{"text": system}]

    try:
        resp = client.converse(**converse_kwargs)
    except Exception as exc:
        raise RuntimeError(f"Bedrock call failed: {exc}") from exc

    content = resp.get("output", {}).get("message", {}).get("content", [])
    if not content:
        raise RuntimeError("Bedrock returned an empty response — check model_id and region")
    return content[0].get("text", "").strip()
