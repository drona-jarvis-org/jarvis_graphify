# jarvis-graphify

> **Enriched code knowledge graph** — point it at any codebase and get an interactive graph where every node has a working summary, every library has a threat profile, and every sensitive file is flagged.

---

## Install — one command

```bash
curl -fsSL https://raw.githubusercontent.com/dronaprod/jarvis_graphify/main/release/install.sh | bash
```

> **Windows?** See [Windows install](#windows) below.

After install, restart your terminal (or run `source ~/.zshrc`), then verify:

```bash
jarvis-graphify --version
```

---

## What it does

```
Your codebase
     │
     ▼
jarvis-graphify .
     │
     ├── graph.html             ← interactive graph (open in any browser)
     ├── graph.json             ← full graph data with summaries
     └── graph_understanding.md ← text report of every entity
```

Every node in the graph gets a **working summary** written by your LLM:

| Node type | Summary sections |
|-----------|-----------------|
| File | WHAT · WHY · IMPACT · EXTEND |
| Class | WHAT · WHY · IMPACT · EXTEND |
| Function / Method | WHAT · WHY · IMPACT · EXTEND |
| Library / Import | WHAT · WHY · IMPACT · DECAY · VULNERABILITIES |

Plus:
- **⭐ Entry point detection** — `main()`, HTTP routes, CLI commands, `__main__` blocks
- **🔴 Sensitive file detection** — hardcoded credentials, tokens, PII, connection strings flagged in red
- **Traversal paths** — click any entry point and walk the graph node-by-node with breadcrumb trail
- **Zero cloud dependency** — works fully offline with a local Ollama model

---

## Quick start

### 1 · Install (macOS / Linux)

```bash
curl -fsSL https://raw.githubusercontent.com/dronaprod/jarvis_graphify/main/release/install.sh | bash
source ~/.zshrc   # or restart your terminal
```

### 2 · Configure your LLM

Run this once per project (or once in your home folder for global config):

```bash
cd /path/to/your-project
jarvis-graphify setup
```

This creates `jarvis-graphify-in/settings.json`. Edit it:

**Option A — Ollama (local, no API key needed)**

```bash
brew install ollama          # macOS
ollama pull qwen3:4b
ollama serve
```

```json
{
  "llm": {
    "backend": "ollama",
    "ollama": {
      "base_url": "http://127.0.0.1:11434",
      "model": "qwen3:4b"
    }
  }
}
```

**Option B — LiteLLM / any OpenAI-compatible API**

```json
{
  "llm": {
    "backend": "litellm",
    "litellm": {
      "base_url": "https://your-litellm-server.example.com",
      "model": "gpt-4o",
      "api_key": "sk-YOUR-KEY-HERE",
      "ssl_verify": false
    }
  }
}
```

> Set `"ssl_verify": false` for corporate / self-signed certificates.

### 3 · Run

```bash
cd /path/to/your-project
jarvis-graphify .
```

Open the output:

```bash
open jarvis-graphify-out/graph.html        # macOS
xdg-open jarvis-graphify-out/graph.html   # Linux
```

---

## All commands

```bash
# Scan (default)
jarvis-graphify .                        # full scan — current directory
jarvis-graphify /path/to/project         # full scan — any directory
jarvis-graphify . --no-enrich            # structure + sensitive detection only (no LLM)
jarvis-graphify . --out /tmp/my-graph    # custom output directory
jarvis-graphify . -v                     # verbose — show each node being enriched

# Subcommand form (identical)
jarvis-graphify scan .
jarvis-graphify scan /path/to/project --no-enrich -v

# Setup
jarvis-graphify setup                    # create config in current directory
jarvis-graphify setup /path/to/project   # create config elsewhere
jarvis-graphify setup --force            # overwrite existing config

# Info
jarvis-graphify --version
jarvis-graphify --help
```

---

## Using the graph

Open `jarvis-graphify-out/graph.html` in any browser — no internet required.

| Action | Result |
|--------|--------|
| **Click a node** | See its WHAT / WHY / IMPACT / EXTEND in the sidebar |
| **Click a library node** | See WHAT / WHY / IMPACT / DECAY / VULNERABILITIES |
| **Click a 🔴 red node** | See the sensitive data findings (category + line number) |
| **Entry point chips ⭐** | Jump directly to any detected entry point |
| **Next nodes panel** | All direct connections from the current node — click any to traverse |
| **Breadcrumb trail** | Track and navigate your traversal path |
| **Search box** | Type any name to find and highlight a node |
| Scroll | Zoom |
| Drag | Pan |

### Node colours

| Colour | Meaning |
|--------|---------|
| ⭐ Gold star | Entry point |
| 🔵 Blue box | Source file |
| 🟠 Orange ellipse | Class |
| 🟢 Green dot | Function |
| 🩵 Teal dot | Method |
| 🔴 Red diamond | Library / import |
| 🔴 Red (any shape) | Sensitive file — hardcoded credentials / PII / secrets detected |

---

## Windows

Open **PowerShell** and run:

```powershell
# Download the installer
Invoke-WebRequest -Uri "https://raw.githubusercontent.com/dronaprod/jarvis_graphify/main/release/install.ps1" -OutFile install.ps1

# If prompted about execution policy:
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned

# User install (no admin needed)
.\install.ps1

# System-wide install (requires running as Administrator)
.\install.ps1 -Global
```

Close and reopen PowerShell after install, then verify:

```powershell
jarvis-graphify --version
```

---

## Updating

After pulling new code, rebuild and reinstall:

```bash
# macOS / Linux
cd /path/to/jarvis_graphify          # repo root
git pull
bash release/build_release.sh        # rebuilds the wheel in release/dist/
bash release/install.sh              # reinstalls from the new wheel
```

```powershell
# Windows
cd C:\path\to\jarvis_graphify
git pull
.\release\build_release.ps1
.\release\install.ps1
```

Or, if you're always on the latest release, just re-run the one-liner:

```bash
curl -fsSL https://raw.githubusercontent.com/dronaprod/jarvis_graphify/main/release/install.sh | bash
```

---

## Troubleshooting

**`jarvis-graphify: command not found`**
```bash
export PATH="$HOME/.local/bin:$PATH"
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
```

**`No LLM config found`**
Run `jarvis-graphify setup` in your project, then edit `jarvis-graphify-in/settings.json`.

**`SSL: CERTIFICATE_VERIFY_FAILED`**
Set `"ssl_verify": false` under the `litellm` block in your `settings.json`.

**`Connection refused`**
Your Ollama server isn't running. Start it: `ollama serve`.

**LLM returns empty responses**
Model is overloaded or rate-limited. Run `jarvis-graphify . -v` to see which nodes fail, or switch to a smaller/faster model.

---

## How it works

```
scanner.py     → AST-based code scan (Python) + regex (JS/TS/Java/Go)
                 detects: files, classes, functions, methods, imports
                 flags:   entry points, sensitive data

enricher.py    → sends each node to your LLM for a structured summary
                 code nodes:    WHAT / WHY / IMPACT / EXTEND
                 library nodes: WHAT / WHY / IMPACT / DECAY / VULNERABILITIES

graph_builder  → assembles nodes + edges, computes BFS traversal paths
                 from each entry point

renderer.py    → writes graph.html (vis.js), graph.json, graph_understanding.md
```

---

## License

MIT — see [LICENSE](jarvis_graphify/LICENSE)
