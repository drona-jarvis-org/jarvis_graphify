# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 1.3.x | ✅ |
| 1.2.x | security fixes only |
| < 1.2 | ❌ |

## Reporting a vulnerability

**Please do not open a public issue.**

Report privately through GitHub's
[private vulnerability reporting](https://github.com/drona-jarvis-org/jarvis_graphify/security/advisories/new)
— it creates a draft advisory visible only to the maintainers.

Please include what an attacker can do, the steps to reproduce, the version
and platform, and anything you have already tried. You can expect an
acknowledgement within a few days and an assessment within two weeks. If a
fix is warranted it ships in the next release, and you will be credited in the
advisory unless you would rather not be.

## What this tool does with your code and credentials

Knowing the data flow makes it easier to judge whether a finding matters.

**Your source code is read, and excerpts are sent to the LLM you configure.**
Enrichment works by sending each function, class and method — with a little
neighbouring context — to the backend named in your settings. If that backend
is a hosted API, your code reaches a third party under that provider's terms.
Two ways to avoid it: run Ollama locally so nothing leaves the machine, or
scan with `--no-enrich` for a structural graph with no LLM calls at all.

**Credentials are read from config and environment, never transmitted
anywhere except the backend they belong to.** `settings.json` can hold an API
key in plaintext, which is why `JARVIS_GRAPHIFY_API_KEY` exists — in CI and
containers, prefer the environment variable so no key is written to disk.
`cursor_gate_config.json`, `.env`, `*.pem` and `*.key` are gitignored.

**Generated output can contain sensitive strings.** `sensitive.py` scans for
hardcoded secrets and PII and records what it finds in `graph.json` and
`graph_understanding.md` so you can act on it — which means those files may
themselves contain fragments of the secrets they flagged. `jarvis-graphify-out/`
is gitignored by default. Review it before publishing or attaching it to an
issue.

**Outbound network calls go to three public endpoints**, for dependency
metadata only: `pypi.org`, `registry.npmjs.org`, and `api.osv.dev`. Only
package *names* are sent — never code, never file contents. Point them at an
internal mirror with `JARVIS_GRAPHIFY_PYPI_URL` / `_NPM_URL` / `_OSV_URL`, or
turn the whole stage off with `JARVIS_GRAPHIFY_OFFLINE=true` or `--offline`.

**`ssl_verify: false` disables certificate verification** for the configured
backend. It exists for corporate TLS-inspecting proxies and self-signed
internal certificates. It makes you vulnerable to interception; do not set it
against an endpoint on the public internet.

**The library-intelligence lookup retries once without verification** if the
first attempt fails with a certificate error, because TLS-inspecting proxies
are common in the environments this tool runs in. Only read-only public
registry data is involved and nothing is sent, but if that trade-off is wrong
for your threat model, disable the stage with `JARVIS_GRAPHIFY_OFFLINE=true`.

## Scope

In scope: anything that leaks credentials or source code to an unintended
destination, executes attacker-controlled code during a scan, writes outside
the project and output directories, or lets a crafted repository compromise
the machine scanning it.

Out of scope: the `ssl_verify: false` option and the registry-lookup
certificate fallback, both documented above and both opt-in or disableable;
vulnerabilities in a configured third-party LLM backend; and the content of
summaries, which is model output and not a security boundary.
