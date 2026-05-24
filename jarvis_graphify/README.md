# jarvis-graphify

**Enriched code knowledge graph** — every node gets a working summary, every library gets a threat profile, and every entry point gets a traversal path.

Point it at any codebase. Get three files:

| Output | What it is |
|--------|-----------|
| `graph.html` | Interactive graph — click any node to see its full working summary |
| `graph.json` | Machine-readable graph with all nodes, edges, summaries, and traversals |
| `graph_understanding.md` | Full text report — every entity documented with WHAT / WHY / IMPACT |

---

## Capabilities

### 1 — Working summary per node
Every code entity gets a structured LLM-generated summary with four sections:

| Section | What it tells you |
|---------|------------------|
| 📌 **WHAT** | What it does mechanically — algorithm, inputs, outputs |
| 🎯 **WHY** | Why it exists in this project — business or technical purpose |
| ⚡ **IMPACT** | What breaks if it is removed or wrong — blast radius |
| 🔧 **EXTEND** | How to extend or modify it — key override / extension points |

### 2 — Library intelligence
Every `import` / `require` in the project is identified and profiled via the LLM:

| Section | What it tells you |
|---------|------------------|
| 📌 **WHAT** | What the library does and its core capabilities |
| 🎯 **WHY** | Why it is used in this specific project |
| ⚡ **IMPACT** | What breaks if it is removed |
| ⏳ **DECAY** | Maintenance health — `LOW / MEDIUM / HIGH` decay risk with explanation |
| 🔴 **VULNERABILITIES** | Known CVEs and security issues from LLM training knowledge |

> ℹ️ Live version checks (PyPI) and real-time CVE lookups (OSV.dev) are coming in v1.1.

### 3 — Entry point detection
Automatically identifies how execution enters the codebase:

- `if __name__ == "__main__"` blocks
- Functions named `main`, `run`, `start`, `serve`
- FastAPI / Flask route decorators (`@app.route`, `@router.get`, etc.)
- CLI command decorators (`@click.command`, `@app.command`)

Entry points appear as **gold stars ⭐** in the graph and are listed in a dedicated panel.

### 4 — Traversal paths
For each entry point, jarvis-graphify computes the BFS traversal order — which nodes are visited and in what sequence when execution flows from that entry point. Shown in the HTML sidebar and the understanding document.

### 5 — Interactive graph
- **Click any node** → full structured summary in the sidebar
- **Click an entry point** → traversal path appears below the summary
- **Search bar** → find any node by name
- **Entry point chips** → jump directly to any entry point
- Colour-coded by kind; entry points are gold stars

### 6 — Multi-language support
| Language | Extraction |
|----------|-----------|
| Python | Full AST — classes, methods, functions, imports, decorators |
| JavaScript / TypeScript / TSX | Classes, functions (arrow + named), imports |
| Java / Kotlin | Classes, methods, imports |
| Go | Functions, imports |
| Others | File-level nodes |

---

## Installation

### macOS (recommended)

**Prerequisites:** Python 3.9 or later. Check with:
```bash
python3 --version
```

**Step 1 — Clone or download the project**
```bash
git clone https://github.com/drona-jarvis-org/jarvis_graphify.git
cd jarvis_graphify/jarvis_graphify
```

**Step 2 — Create and activate a virtual environment**
```bash
python3 -m venv ~/.jarvis-graphify-venv
source ~/.jarvis-graphify-venv/bin/activate
```

**Step 3 — Install the package**
```bash
pip install -e .
```

**Step 4 — Add a shell alias so you can run it from anywhere**
```bash
echo 'alias jarvis-graphify="~/.jarvis-graphify-venv/bin/jarvis-graphify"' >> ~/.zshrc
source ~/.zshrc
```

**Verify:**
```bash
jarvis-graphify --version
# jarvis-graphify 1.0.0
```

> **Via Homebrew** *(coming soon — formula is in `homebrew_jarvis_graphify/`)*

### Linux
> Coming soon

### Windows
> Coming soon

---

## Configuration

jarvis-graphify reads your LLM backend settings from `cursor_gate_config.json` placed in `.claude/`, `.cursor/`, or `.codex/` inside your project (or any parent directory). It uses the same config as other Jarvis tools.

**Step 1 — Copy the example config**
```bash
cp cursor_gate_config.example.json .claude/cursor_gate_config.json
```

**Step 2 — Edit it for your backend**

**Option A — Ollama (local, no internet required)**
```json
{
  "backend": "ollama",
  "ollama": {
    "base_url": "http://127.0.0.1:11434",
    "model": "qwen3:4b"
  }
}
```
Install Ollama: `brew install ollama` then `ollama pull qwen3:4b`

**Option B — LiteLLM / corporate endpoint**
```json
{
  "backend": "litellm",
  "litellm": {
    "base_url": "https://your-litellm-server.example.com",
    "model": "gpt-4o",
    "api_key": "sk-...",
    "ssl_verify": false
  }
}
```
> Set `"ssl_verify": false` if your endpoint uses a corporate / self-signed certificate.

---

## How to Use

### Basic — analyse a project
```bash
cd your-project
jarvis-graphify .
```
Output lands in `./jarvis-graphify-out/`. Open `graph.html` in your browser.

### Specify a path
```bash
jarvis-graphify /path/to/any/project
```

### Custom output directory
```bash
jarvis-graphify . --out /tmp/my-graph
```

### Fast scan (no LLM calls)
```bash
jarvis-graphify . --no-enrich
```
Produces the graph structure with no summaries. Useful for large codebases where you want to explore the topology first.

### Verbose mode (see every node being enriched)
```bash
jarvis-graphify . -v
```

### Reading the HTML graph
1. Open `jarvis-graphify-out/graph.html` in any browser (no server needed)
2. **Entry point chips** at the top → click to jump straight to an entry point
3. **Click any node** → see WHAT / WHY / IMPACT / EXTEND in the sidebar
4. **Click an entry point node** → traversal path appears below the summary
5. **Search box** → type any name to find and highlight a node
6. Drag to pan, scroll to zoom

### Reading the understanding document
`graph_understanding.md` is a flat text report you can paste into any LLM chat, Confluence page, or PR description. It contains every entity with its full structured summary.

---

## How to Update

### Update the code
```bash
cd jarvis_graphify/jarvis_graphify   # the project folder with pyproject.toml
git pull                              # get latest changes
```

### Re-install after a code change
```bash
source ~/.jarvis-graphify-venv/bin/activate
pip install -e .                      # re-installs in editable mode — picks up changes immediately
jarvis-graphify --version             # confirm version
```

### Update your LLM model
Edit `.claude/cursor_gate_config.json` and change the `model` field. No reinstall needed.

### Rebuild a graph after changing config
Just re-run `jarvis-graphify .` — it always does a fresh full scan.

---

## Roadmap

| Feature | Status |
|---------|--------|
| WHAT / WHY / IMPACT / EXTEND summaries | ✅ v1.0 |
| Library DECAY + VULNERABILITIES (LLM) | ✅ v1.0 |
| Entry point detection | ✅ v1.0 |
| Traversal paths | ✅ v1.0 |
| SSL / self-signed cert support | ✅ v1.0 |
| Live PyPI version diff | 🔜 v1.1 |
| Live OSV.dev CVE lookup | 🔜 v1.1 |
| Homebrew formula (published) | 🔜 v1.1 |
| Linux installer | 🔜 v1.1 |
| Windows installer | 🔜 future |
| Watch mode (auto-rebuild on file change) | 🔜 future |

---

## License

MIT
