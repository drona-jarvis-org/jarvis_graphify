"""Output renderers — graph.html, graph.json, graph_understanding.md."""
from __future__ import annotations
import json
from pathlib import Path
from collections import defaultdict


# ── JSON ───────────────────────────────────────────────────────────────────

def write_graph_json(graph: dict, out_dir: Path) -> Path:
    out = out_dir / "graph.json"
    out.write_text(json.dumps(graph, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


# ── HTML ───────────────────────────────────────────────────────────────────

_HTML = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Jarvis Graphify — {title}</title>
<style>
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{ background: #0b0b15; color: #e0e0e0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; display: flex; height: 100vh; overflow: hidden; }}
#graph {{ flex: 1; }}

/* ── Sidebar ── */
#sidebar {{ width: 350px; background: #13131f; border-left: 1px solid #252540; display: flex; flex-direction: column; overflow: hidden; }}

/* search */
#search-wrap {{ padding: 10px 12px; border-bottom: 1px solid #252540; flex-shrink: 0; }}
#search {{ width: 100%; background: #0b0b15; border: 1px solid #333355; color: #e0e0e0; padding: 7px 10px; border-radius: 6px; font-size: 13px; outline: none; }}
#search:focus {{ border-color: #4E79A7; }}
#search-results {{ max-height: 120px; overflow-y: auto; padding: 4px 12px; border-bottom: 1px solid #252540; display: none; }}
.search-item {{ padding: 4px 6px; cursor: pointer; border-radius: 4px; font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.search-item:hover {{ background: #1e1e35; }}

/* entry points */
#ep-panel {{ border-bottom: 1px solid #252540; padding: 8px 12px; flex-shrink: 0; }}
#ep-panel h3 {{ font-size: 11px; color: #888; text-transform: uppercase; letter-spacing: 0.07em; margin-bottom: 6px; }}
.ep-chip {{ display: inline-flex; align-items: center; gap: 4px; background: #2a2200; border: 1px solid #FFD700; color: #FFD700; padding: 3px 8px; border-radius: 10px; font-size: 11px; margin: 2px 3px 2px 0; cursor: pointer; }}
.ep-chip:hover {{ background: #3a3000; }}
.ep-type {{ font-size: 10px; color: #aa9900; text-transform: uppercase; }}

/* sensitive files */
#sensitive-panel {{ border-bottom: 1px solid #252540; padding: 8px 12px; flex-shrink: 0; }}
#sensitive-panel h3 {{ font-size: 11px; color: #888; text-transform: uppercase; letter-spacing: 0.07em; margin-bottom: 6px; }}
.sensitive-chip {{ display: inline-flex; align-items: center; gap: 4px; background: #2a0000; border: 1px solid #FF2222; color: #FF6666; padding: 3px 8px; border-radius: 10px; font-size: 11px; margin: 2px 3px 2px 0; cursor: pointer; }}
.sensitive-chip:hover {{ background: #3a0000; }}
/* sensitive findings in info panel */
.sensitive-block {{ background: #1a0000; border: 1px solid #552222; border-radius: 5px; padding: 8px 10px; margin-bottom: 10px; }}
.sensitive-block-title {{ font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; margin-bottom: 6px; color: #FF4444; }}
.finding-row {{ display: flex; justify-content: space-between; align-items: center; font-size: 11px; padding: 3px 0; border-bottom: 1px solid #2a0a0a; }}
.finding-row:last-child {{ border-bottom: none; }}
.finding-cat {{ color: #cc8888; }}
.finding-line {{ color: #554444; font-size: 10px; }}

/* scrollable main area */
#main-scroll {{ flex: 1; overflow-y: auto; display: flex; flex-direction: column; }}

/* node detail */
#info-panel {{ padding: 12px; border-bottom: 1px solid #252540; }}
#info-panel h3 {{ font-size: 11px; color: #888; text-transform: uppercase; letter-spacing: 0.07em; margin-bottom: 10px; }}
.kind-row {{ display: flex; align-items: center; gap: 6px; margin-bottom: 8px; flex-wrap: wrap; }}
.kind-badge {{ padding: 2px 9px; border-radius: 10px; font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; }}
.ep-star {{ color: #FFD700; font-size: 13px; }}
.meta-row {{ font-size: 12px; color: #999; margin-bottom: 6px; }}
.meta-row b {{ color: #ccc; }}

/* summary sections */
.section {{ margin-bottom: 9px; }}
.section-label {{ font-size: 10px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.08em; margin-bottom: 3px; }}
.section-body {{ font-size: 12px; line-height: 1.65; color: #ccc; background: #0f0f1e; border-left: 3px solid #333; padding: 6px 9px; border-radius: 0 4px 4px 0; white-space: pre-wrap; }}
.section-what   .section-label {{ color: #4E79A7; }} .section-what   .section-body {{ border-color: #4E79A7; }}
.section-why    .section-label {{ color: #59A14F; }} .section-why    .section-body {{ border-color: #59A14F; }}
.section-impact .section-label {{ color: #F28E2B; }} .section-impact .section-body {{ border-color: #F28E2B; }}
.section-extend .section-label {{ color: #76B7B2; }} .section-extend .section-body {{ border-color: #76B7B2; }}
.section-decay  .section-label {{ color: #EDC948; }} .section-decay  .section-body {{ border-color: #EDC948; }}
.section-vuln   .section-label {{ color: #E15759; }} .section-vuln   .section-body {{ border-color: #E15759; }}
.section-plain  .section-body  {{ border-color: #333; }}
.no-summary {{ color: #555; font-style: italic; font-size: 12px; margin-top: 6px; }}
.enrich-err {{ color: #774444; font-size: 11px; margin-top: 6px; font-style: italic; background: #1a0a0a; border-left: 3px solid #553333; padding: 5px 8px; border-radius: 0 4px 4px 0; }}

/* ── Traversal / next-nodes panel ── */
#traversal-panel {{ padding: 10px 12px; border-bottom: 1px solid #252540; }}
#traversal-panel h3 {{ font-size: 11px; color: #888; text-transform: uppercase; letter-spacing: 0.07em; margin-bottom: 8px; }}

/* breadcrumb trail */
#breadcrumb {{ display: flex; flex-wrap: wrap; align-items: center; gap: 3px; margin-bottom: 10px; min-height: 20px; }}
.crumb {{ font-size: 11px; color: #666; cursor: pointer; padding: 2px 6px; border-radius: 4px; white-space: nowrap; max-width: 120px; overflow: hidden; text-overflow: ellipsis; }}
.crumb:hover {{ color: #aaa; background: #1e1e35; }}
.crumb.current {{ color: #e0e0e0; background: #1e1e35; }}
.crumb-sep {{ color: #333; font-size: 11px; }}

/* next nodes heading */
.next-heading {{ font-size: 10px; color: #555; text-transform: uppercase; letter-spacing: 0.07em; margin-bottom: 5px; }}
.next-nodes-wrap {{ display: flex; flex-direction: column; gap: 3px; }}
.next-chip {{ display: flex; align-items: center; justify-content: space-between; gap: 6px; padding: 5px 8px; border-radius: 5px; cursor: pointer; border: 1px solid #252540; background: #0f0f1e; font-size: 12px; }}
.next-chip:hover {{ background: #1a1a30; border-color: #3a3a60; }}
.next-chip-label {{ flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: #ddd; }}
.next-chip-kind {{ font-size: 10px; text-transform: uppercase; letter-spacing: 0.05em; padding: 1px 5px; border-radius: 8px; flex-shrink: 0; }}
.next-chip-arrow {{ color: #444; font-size: 12px; flex-shrink: 0; }}
.no-next {{ color: #444; font-size: 12px; font-style: italic; }}

/* legend */
#legend-wrap {{ padding: 10px 12px; border-top: 1px solid #252540; flex-shrink: 0; }}
#legend-wrap h3 {{ font-size: 11px; color: #888; text-transform: uppercase; letter-spacing: 0.07em; margin-bottom: 6px; }}
.legend-row {{ display: flex; align-items: center; gap: 7px; padding: 2px 0; font-size: 11px; color: #aaa; }}
.legend-dot {{ width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0; }}
.legend-diamond {{ width: 10px; height: 10px; transform: rotate(45deg); flex-shrink: 0; }}

#stats {{ padding: 6px 12px; border-top: 1px solid #252540; font-size: 11px; color: #444; flex-shrink: 0; }}
</style>
</head>
<body>
<div id="graph"></div>
<div id="sidebar">

  <div id="search-wrap">
    <input id="search" type="text" placeholder="Search nodes…" autocomplete="off">
    <div id="search-results"></div>
  </div>

  <div id="ep-panel">
    <h3>⭐ Entry Points</h3>
    <div id="ep-chips"></div>
  </div>

  <div id="sensitive-panel">
    <h3>🔴 Sensitive Files</h3>
    <div id="sensitive-chips"></div>
  </div>

  <div id="main-scroll">

    <div id="info-panel">
      <h3>Node Details</h3>
      <div id="info-content"><span class="no-summary">Click any node to see its working summary</span></div>
    </div>

    <div id="traversal-panel">
      <h3>⏭ Traversal</h3>
      <div id="breadcrumb"></div>
      <div class="next-heading">Next nodes from here</div>
      <div id="next-nodes-list"><span class="no-next">Select a node to explore</span></div>
    </div>

  </div>

  <div id="legend-wrap">
    <h3>Legend</h3>
    <div class="legend-row"><span style="font-size:13px">⭐</span> Entry point</div>
    <div class="legend-row"><div class="legend-dot" style="background:#4E79A7"></div> File</div>
    <div class="legend-row"><div class="legend-dot" style="background:#F28E2B"></div> Class</div>
    <div class="legend-row"><div class="legend-dot" style="background:#59A14F"></div> Function</div>
    <div class="legend-row"><div class="legend-dot" style="background:#76B7B2"></div> Method</div>
    <div class="legend-row"><div class="legend-diamond" style="background:#E15759"></div> Library</div>
    <div class="legend-row"><div class="legend-dot" style="background:#FF2222"></div> Highly Sensitive File</div>
  </div>

  <div id="stats"></div>
</div>

<script src="https://unpkg.com/vis-network/standalone/umd/vis-network.min.js"></script>
<script>
const RAW = {graph_json};
const nodeMap = {{}};
RAW.nodes.forEach(n => {{ nodeMap[n.id] = n; }});

// adjacency: outgoing edges per node
const outAdj = {{}};
RAW.edges.forEach(e => {{
  if (!outAdj[e.from]) outAdj[e.from] = [];
  outAdj[e.from].push({{ id: e.to, relation: e.relation }});
}});

const kindColors = {{
  file: '#4E79A7', class: '#F28E2B', function: '#59A14F',
  method: '#76B7B2', import: '#E15759'
}};

// ── Build vis network ──
const nodes = new vis.DataSet(RAW.nodes.map(n => ({{
  id: n.id,
  label: n.is_entry_point ? '⭐ ' + n.label : n.label,
  color: n.color,
  shape: n.shape,
  size: n.size || 14,
  font: {{ color: '#e0e0e0', size: n.is_entry_point ? 13 : 11 }},
  borderWidth: n.is_entry_point ? 2 : 1,
}})));
const edges = new vis.DataSet(RAW.edges);
const container = document.getElementById('graph');
const network = new vis.Network(container, {{ nodes, edges }}, {{
  physics: {{ stabilization: {{ iterations: 200 }}, barnesHut: {{ gravitationalConstant: -9000, springLength: 130 }} }},
  interaction: {{ tooltipDelay: 80, hideEdgesOnDrag: true }},
  edges: {{ smooth: {{ type: 'continuous', roundness: 0.25 }} }},
}});

document.getElementById('stats').textContent =
  RAW.nodes.length + ' nodes · ' + RAW.edges.length + ' edges · ' +
  (RAW.entry_points || []).length + ' entry points · ' +
  (RAW.sensitive_files || []).length + ' sensitive';

// ── Summary parser ──
const SECTION_KEYS = ['WHAT','WHY','IMPACT','EXTEND','DECAY','VULNERABILITIES'];
const SECTION_ICONS = {{ WHAT:'📌', WHY:'🎯', IMPACT:'⚡', EXTEND:'🔧', DECAY:'⏳', VULNERABILITIES:'🔴' }};

function parseSummary(text) {{
  if (!text) return null;
  const sections = {{}};
  let current = null;
  for (const line of text.split('\\n')) {{
    const trimmed = line.trim();
    const m = trimmed.match(/^(WHAT|WHY|IMPACT|EXTEND|DECAY|VULNERABILITIES):\\s*(.*)/i);
    if (m) {{
      current = m[1].toUpperCase();
      sections[current] = m[2] ? [m[2]] : [];
    }} else if (current && trimmed) {{
      sections[current].push(trimmed);
    }}
  }}
  return Object.keys(sections).length ? sections : null;
}}

function esc(s) {{ return (s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }}

function renderSection(key, lines) {{
  const cls = key === 'VULNERABILITIES' ? 'vuln' : key.toLowerCase();
  return `<div class="section section-${{cls}}">
    <div class="section-label">${{SECTION_ICONS[key]||''}} ${{key}}</div>
    <div class="section-body">${{esc(lines.join(' '))}}</div>
  </div>`;
}}

// ── Breadcrumb trail ──
let trail = []; // array of node ids

function renderBreadcrumb() {{
  const el = document.getElementById('breadcrumb');
  if (!trail.length) {{ el.innerHTML = ''; return; }}
  el.innerHTML = trail.map((id, i) => {{
    const n = nodeMap[id];
    const lbl = n ? n.label : id;
    const isCurrent = i === trail.length - 1;
    return (i > 0 ? '<span class="crumb-sep">›</span>' : '') +
      `<span class="crumb${{isCurrent ? ' current' : ''}}" onclick="jumpToTrailIndex(${{i}})" title="${{esc(lbl)}}">${{esc(lbl.length > 16 ? lbl.slice(0,15)+'…' : lbl)}}</span>`;
  }}).join('');
}}

function jumpToTrailIndex(i) {{
  trail = trail.slice(0, i + 1);
  focusNode(trail[trail.length - 1], false);
}}

// ── Next-nodes panel ──
function renderNextNodes(nodeId) {{
  const nexts = outAdj[nodeId] || [];
  const el = document.getElementById('next-nodes-list');
  if (!nexts.length) {{
    el.innerHTML = '<span class="no-next">No outgoing connections</span>';
    return;
  }}
  el.innerHTML = nexts.map(e => {{
    const tn = nodeMap[e.id];
    if (!tn) return '';
    const kc = kindColors[tn.kind] || '#888';
    return `<div class="next-chip" onclick="navigateTo('${{e.id}}')">
      <span class="next-chip-arrow">→</span>
      <span class="next-chip-label" title="${{esc(tn.label)}}">${{esc(tn.label)}}</span>
      <span class="next-chip-kind" style="background:${{kc}}22;color:${{kc}};border:1px solid ${{kc}}">${{tn.kind}}</span>
    </div>`;
  }}).join('');
}}

// navigate = add to trail and focus
function navigateTo(id) {{
  if (trail.length === 0 || trail[trail.length - 1] !== id) {{
    trail.push(id);
  }}
  focusNode(id, false);
}}

// ── Main info renderer ──
function renderInfo(n) {{
  const kc = kindColors[n.kind] || '#888';
  let html = '<div class="kind-row">';
  html += `<span class="kind-badge" style="background:${{kc}}22;color:${{kc}};border:1px solid ${{kc}}">${{n.kind}}</span>`;
  if (n.is_entry_point) html += `<span class="ep-star" title="${{n.entry_point_type}}">⭐</span><span style="font-size:11px;color:#aa9900">${{n.entry_point_type}}</span>`;
  html += '</div>';
  html += `<div class="meta-row"><b>Name:</b> ${{esc(n.label)}}</div>`;
  if (n.file) html += `<div class="meta-row"><b>File:</b> ${{esc(n.file)}}${{n.line ? ' :' + n.line : ''}}</div>`;

  // sensitive findings block
  if (n.is_sensitive && n.sensitive_meta && n.sensitive_meta.findings) {{
    html += `<div class="sensitive-block">
      <div class="sensitive-block-title">🔴 HIGHLY SENSITIVE FILE</div>`;
    n.sensitive_meta.findings.forEach(f => {{
      html += `<div class="finding-row">
        <span class="finding-cat">${{esc(f.description)}}</span>
        <span class="finding-line">line ${{f.line}}</span>
      </div>`;
    }});
    html += '</div>';
  }}

  if (n.summary) {{
    const secs = parseSummary(n.summary);
    if (secs) {{
      SECTION_KEYS.forEach(k => {{ if (secs[k] && secs[k].length) html += renderSection(k, secs[k]); }});
    }} else {{
      html += `<div class="section section-plain"><div class="section-body">${{esc(n.summary)}}</div></div>`;
    }}
  }} else if (n.enrich_error) {{
    html += `<div class="no-summary">No summary available</div>`;
    html += `<div class="enrich-err">⚠ LLM enrichment failed:<br>${{esc(n.enrich_error)}}</div>`;
  }} else {{
    html += '<div class="no-summary">No summary — run without --no-enrich to generate</div>';
  }}

  document.getElementById('info-content').innerHTML = html;
}}

// ── Focus a node ──
function focusNode(id, resetTrail) {{
  if (resetTrail) {{ trail = [id]; }}
  else if (!trail.includes(id)) {{ trail.push(id); }}

  network.selectNodes([id]);
  network.focus(id, {{ scale: 1.2, animation: {{ duration: 400 }} }});

  const n = nodeMap[id];
  if (n) renderInfo(n);
  renderNextNodes(id);
  renderBreadcrumb();
}}

// ── Entry point chips ──
const epChips = document.getElementById('ep-chips');
(RAW.entry_points || []).forEach(id => {{
  const n = nodeMap[id];
  if (!n) return;
  const chip = document.createElement('span');
  chip.className = 'ep-chip';
  chip.innerHTML = `⭐ ${{esc(n.label)}} <span class="ep-type">${{n.entry_point_type||''}}</span>`;
  chip.onclick = () => focusNode(id, true);
  epChips.appendChild(chip);
}});
if (!(RAW.entry_points||[]).length) {{
  epChips.innerHTML = '<span style="color:#444;font-size:11px">None detected</span>';
}}

// ── Sensitive file chips ──
const sensChips = document.getElementById('sensitive-chips');
(RAW.sensitive_files || []).forEach(id => {{
  const n = nodeMap[id];
  if (!n) return;
  const count = (n.sensitive_meta || {{}}).finding_count || 1;
  const chip = document.createElement('span');
  chip.className = 'sensitive-chip';
  chip.innerHTML = `🔴 ${{esc(n.label)}} <span style="font-size:10px;opacity:0.7">(${{count}})</span>`;
  chip.onclick = () => focusNode(id, true);
  sensChips.appendChild(chip);
}});
if (!(RAW.sensitive_files||[]).length) {{
  sensChips.innerHTML = '<span style="color:#444;font-size:11px">None detected ✓</span>';
}}

// ── Click handler ──
network.on('click', params => {{
  if (params.nodes.length > 0) focusNode(params.nodes[0], false);
}});

// ── Search ──
const searchEl = document.getElementById('search');
const resultsEl = document.getElementById('search-results');
searchEl.addEventListener('input', () => {{
  const q = searchEl.value.toLowerCase().trim();
  resultsEl.innerHTML = '';
  if (!q) {{ resultsEl.style.display = 'none'; return; }}
  const matches = RAW.nodes.filter(n => n.label.toLowerCase().includes(q)).slice(0, 20);
  if (!matches.length) {{ resultsEl.style.display = 'none'; return; }}
  resultsEl.style.display = 'block';
  matches.forEach(n => {{
    const div = document.createElement('div');
    div.className = 'search-item';
    div.textContent = n.label + '  [' + n.kind + ']';
    div.onclick = () => {{ focusNode(n.id, true); resultsEl.style.display='none'; searchEl.value=''; }};
    resultsEl.appendChild(div);
  }});
}});
document.addEventListener('click', e => {{
  if (!e.target.closest('#search-wrap')) resultsEl.style.display = 'none';
}});
</script>
</body>
</html>
"""


def write_graph_html(graph: dict, out_dir: Path, title: str = "Code Graph") -> Path:
    html = _HTML.format(title=title, graph_json=json.dumps(graph, ensure_ascii=False))
    out = out_dir / "graph.html"
    out.write_text(html, encoding="utf-8")
    return out


# ── Understanding markdown ─────────────────────────────────────────────────

_SECTION_ICONS = {
    "WHAT": "📌", "WHY": "🎯", "IMPACT": "⚡",
    "EXTEND": "🔧", "DECAY": "⏳", "VULNERABILITIES": "🔴",
}
_SECTION_KEYS = list(_SECTION_ICONS)


def _parse_summary_sections(text: str) -> dict[str, str]:
    import re
    sections: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        stripped = line.strip()
        m = re.match(r"^(WHAT|WHY|IMPACT|EXTEND|DECAY|VULNERABILITIES):\s*(.*)", stripped, re.IGNORECASE)
        if m:
            current = m.group(1).upper()
            sections[current] = [m.group(2)] if m.group(2) else []
        elif current and stripped:
            sections[current].append(stripped)
    return {k: " ".join(v) for k, v in sections.items() if v}


def _render_node_md(n: dict) -> list[str]:
    lines: list[str] = []
    ep_tag = " ⭐ `entry-point`" if n.get("is_entry_point") else ""
    lines.append(f"### `{n['label']}`{ep_tag} — `{n['file']}:{n['line']}`")
    if n.get("summary"):
        secs = _parse_summary_sections(n["summary"])
        if secs:
            for key in _SECTION_KEYS:
                if key in secs:
                    lines.append(f"**{_SECTION_ICONS[key]} {key}:** {secs[key]}")
        else:
            lines.append(n["summary"])
    elif n.get("enrich_error"):
        lines.append(f"*⚠ Enrichment failed — LLM unreachable*")
    else:
        lines.append("*No summary available*")
    lines.append("")
    return lines


def write_graph_understanding(graph: dict, out_dir: Path, project_path: str = ".") -> Path:
    nodes = graph["nodes"]
    edges = graph["edges"]
    entry_points = graph.get("entry_points", [])
    traversals = graph.get("traversals", {})

    by_kind: dict[str, list] = defaultdict(list)
    for n in nodes:
        by_kind[n["kind"]].append(n)
    node_map = {n["id"]: n for n in nodes}

    lines: list[str] = [
        f"# Graph Understanding — `{project_path}`",
        "",
        f"**{len(nodes)} nodes** · **{len(edges)} edges** · **{len(entry_points)} entry points**",
        "",
    ]

    lines += ["## Summary", "", "| Kind | Count |", "|------|-------|"]
    for kind in ("file", "class", "function", "method", "import"):
        c = len(by_kind.get(kind, []))
        if c:
            lines.append(f"| {kind.capitalize()} | {c} |")
    lines.append("")

    if entry_points:
        lines += ["---", "", "## ⭐ Entry Points & Traversal", "",
                  "Entry points are the identified ways execution enters the codebase. "
                  "Each shows the full BFS traversal — sequence of nodes reachable from that entry.", ""]
        for eid in entry_points:
            ep = node_map.get(eid)
            if not ep:
                continue
            ep_type = ep.get("entry_point_type", "")
            lines.append(f"### ⭐ `{ep['label']}` [{ep_type}] — `{ep['file']}:{ep['line']}`")
            if ep.get("summary"):
                secs = _parse_summary_sections(ep["summary"])
                if secs.get("WHAT"):
                    lines.append(f"**📌 WHAT:** {secs['WHAT']}")
                if secs.get("WHY"):
                    lines.append(f"**🎯 WHY:** {secs['WHY']}")
            path = traversals.get(eid, [])
            if path:
                lines.append("")
                lines.append("**Traversal path:**")
                steps = []
                for nid in path[:25]:
                    n = node_map.get(nid)
                    steps.append(f"`{n['label']}`" if n else f"`{nid}`")
                lines.append(" → ".join(steps))
                if len(path) > 25:
                    lines.append(f"*…+{len(path) - 25} more nodes*")
            lines.append("")

    # Sensitive files section
    sensitive_nodes = [n for n in nodes if n.get("is_sensitive")]
    if sensitive_nodes:
        lines += ["---", "", "## 🔴 Sensitive Files", "",
                  "> ⚠ These files contain patterns matching hardcoded credentials, PII, or secrets.", ""]
        for n in sensitive_nodes:
            meta = n.get("sensitive_meta", {})
            lines.append(f"### 🔴 `{n['label']}` — HIGHLY SENSITIVE")
            for f in meta.get("findings", []):
                lines.append(f"- **{f['category']}** (line {f['line']}): {f['description']}")
            lines.append("")
    else:
        lines += ["---", "", "## ✅ Sensitive Files", "",
                  "No hardcoded credentials, PII, or secrets detected.", ""]

    if by_kind.get("file"):
        lines += ["---", "", "## Files", ""]
        for n in by_kind["file"]:
            lines += _render_node_md(n)

    if by_kind.get("class"):
        lines += ["---", "", "## Classes", ""]
        for n in by_kind["class"]:
            lines += _render_node_md(n)

    if by_kind.get("function"):
        lines += ["---", "", "## Functions", ""]
        for n in by_kind["function"]:
            lines += _render_node_md(n)

    if by_kind.get("method"):
        lines += ["---", "", "## Methods", ""]
        for n in by_kind["method"]:
            lines += _render_node_md(n)

    if by_kind.get("import"):
        lines += ["---", "", "## Libraries & Dependencies", "",
                  "> *Live version checks and CVE lookups coming in v1.1*", ""]
        for n in sorted(by_kind["import"], key=lambda x: x["label"]):
            lines.append(f"### `{n['label']}`")
            if n.get("summary"):
                secs = _parse_summary_sections(n["summary"])
                if secs:
                    for key in _SECTION_KEYS:
                        if key in secs:
                            lines.append(f"**{_SECTION_ICONS[key]} {key}:** {secs[key]}")
                else:
                    lines.append(n["summary"])
            elif n.get("enrich_error"):
                lines.append("*⚠ Enrichment failed — LLM unreachable*")
            else:
                lines.append("*No summary available*")
            lines.append("")

    out = out_dir / "graph_understanding.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    return out
