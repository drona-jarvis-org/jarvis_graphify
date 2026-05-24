# jarvis-graphify — Release

Enriched code knowledge graph generator.  
Point it at any codebase → get an interactive graph where every node has a working summary, every library has a threat profile, and every sensitive file is flagged.

---

## What's in this folder

```
release/
├── README.md                  ← this file
├── install.sh                 ← macOS & Linux installer
├── install.ps1                ← Windows PowerShell installer
└── settings.example.json      ← LLM config template
```

---

## Prerequisites

| Platform | Requirement |
|----------|------------|
| macOS | Python 3.9+ (`brew install python` or https://python.org) |
| Linux | Python 3.9+ (`sudo apt install python3` or `sudo dnf install python3`) |
| Windows | Python 3.9+ from https://python.org/downloads — check **"Add to PATH"** during install |

---

## Installation

### macOS / Linux

#### Global install (available to all users — requires sudo)
```bash
sudo bash install.sh
```

#### User install (no sudo needed — recommended)
```bash
bash install.sh
```

After install, restart your terminal (or run `source ~/.zshrc`) so the PATH update takes effect.

**Verify:**
```bash
jarvis-graphify --version
```

---

### Windows

Open **PowerShell** (search "PowerShell" in Start Menu).

#### User install (no admin needed — recommended)
```powershell
.\install.ps1
```

#### Global / system-wide install (requires running PowerShell as Administrator)
```powershell
.\install.ps1 -Global
```

If you see "running scripts is disabled", run this first:
```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

After install, **close and reopen** PowerShell so the PATH update takes effect.

**Verify:**
```powershell
jarvis-graphify --version
```

---

## Setup — create your config

Run this **once per project** (or once globally in your home folder):

```bash
# macOS / Linux
cd /path/to/your-project
jarvis-graphify setup

# Windows
cd C:\path\to\your-project
jarvis-graphify setup
```

This creates:
```
your-project/
└── jarvis-graphify-in/
    └── settings.json      ← edit this with your LLM backend details
```

---

## Configure your LLM backend

Open `jarvis-graphify-in/settings.json` and set your backend:

### Option A — Ollama (local, no internet, no API key)

```bash
# macOS / Linux — install and start Ollama
brew install ollama          # macOS
# or: https://ollama.com/download for Linux/Windows

ollama pull qwen3:4b         # pull the model (one-time)
ollama serve                 # start the server
```

Then in `settings.json`:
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

### Option B — LiteLLM / corporate endpoint / any OpenAI-compatible API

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

> **Corporate / self-signed certificates:** set `"ssl_verify": false`

---

## Usage

### Scan a project (full — LLM summaries + sensitive data detection)

```bash
# macOS / Linux
cd /path/to/your-project
jarvis-graphify .

# Windows
cd C:\path\to\your-project
jarvis-graphify .
```

Output is written to `jarvis-graphify-out/` inside your project:

| File | What it is |
|------|-----------|
| `graph.html` | Interactive graph — open in any browser |
| `graph.json` | Full graph data (nodes, edges, summaries, traversals) |
| `graph_understanding.md` | Full text report of every entity |

### Open the graph

```bash
# macOS
open jarvis-graphify-out/graph.html

# Linux
xdg-open jarvis-graphify-out/graph.html

# Windows
start jarvis-graphify-out\graph.html
```

---

## All commands

### Setup
```bash
jarvis-graphify setup                    # create config in current directory
jarvis-graphify setup /path/to/project  # create config in a specific directory
jarvis-graphify setup --force            # overwrite existing config
```

### Scan
```bash
jarvis-graphify .                        # scan current directory (full run)
jarvis-graphify /path/to/project         # scan any directory
jarvis-graphify . --no-enrich            # scan only — no LLM calls (fast, structure + sensitive detection)
jarvis-graphify . --out /tmp/my-graph    # write output to a custom directory
jarvis-graphify . -v                     # verbose — show each node being enriched
jarvis-graphify . --version              # print version
jarvis-graphify . --help                 # show all options
```

### Subcommand form (same as above)
```bash
jarvis-graphify scan .
jarvis-graphify scan /path/to/project --no-enrich
jarvis-graphify scan . --out /tmp/out -v
```

---

## Using the HTML graph

1. Open `jarvis-graphify-out/graph.html` in any browser (Chrome, Firefox, Safari, Edge)
2. No internet connection required — all assets are embedded

| Action | What happens |
|--------|-------------|
| **Click a node** | See its working summary (WHAT / WHY / IMPACT / EXTEND) in the sidebar |
| **Click a library node** | See WHAT / WHY / IMPACT / DECAY / VULNERABILITIES |
| **Click a 🔴 red node** | See the sensitive data findings (what was detected + line number) |
| **Entry point chips ⭐** | Jump directly to any detected entry point |
| **Next nodes panel** | See all direct connections from the current node — click any to traverse |
| **Breadcrumb trail** | Track and navigate your traversal path |
| **Search box** | Type any name to find and highlight a node |
| Scroll | Zoom in / out |
| Drag | Pan the graph |

---

## Node colours

| Colour | Meaning |
|--------|---------|
| ⭐ Gold star | Entry point (main, route, CLI command) |
| 🔵 Blue box | Source file |
| 🟠 Orange ellipse | Class |
| 🟢 Green dot | Function |
| 🩵 Teal dot | Method |
| 🔴 Red diamond | Library / import |
| 🔴 Red (any shape) | **Highly sensitive file** — hardcoded credentials, PII, or secrets detected |

---

## Updating

### Pull latest code and reinstall

```bash
# macOS / Linux
cd /path/to/jarvis_graphify/jarvis_graphify   # the folder with pyproject.toml
git pull
~/.jarvis-graphify/venv/bin/pip install -e .  # re-install in editable mode
jarvis-graphify --version                      # confirm updated version
```

```powershell
# Windows
cd C:\path\to\jarvis_graphify\jarvis_graphify
git pull
$env:USERPROFILE\.jarvis-graphify\venv\Scripts\pip.exe install -e .
jarvis-graphify --version
```

### Update your LLM model
Just edit `jarvis-graphify-in/settings.json` and change the `model` field. No reinstall needed.

### Rebuild a graph
Re-run `jarvis-graphify .` — it always does a full fresh scan.

---

## Troubleshooting

### `jarvis-graphify: command not found`
The install directory is not in your PATH yet.

```bash
# macOS / Linux — add manually for this session
export PATH="$HOME/.local/bin:$PATH"

# then add permanently
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
source ~/.zshrc
```

```powershell
# Windows — check user PATH
[System.Environment]::GetEnvironmentVariable("Path","User")
# Restart PowerShell after install
```

### `No LLM config found`
Run `jarvis-graphify setup` in your project directory, then edit `jarvis-graphify-in/settings.json`.

### `SSL: CERTIFICATE_VERIFY_FAILED`
Corporate / self-signed certificate. Set `"ssl_verify": false` in your `settings.json` under the `litellm` block.

### `Connection refused`
Your Ollama server isn't running. Start it with `ollama serve`.

### LLM returns empty responses
The model is overloaded or rate-limited. Try `jarvis-graphify . -v` to see which nodes fail, or switch to a smaller/faster model.

---

## License

MIT
