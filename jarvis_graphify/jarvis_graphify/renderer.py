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
#graph {{ flex: 1; min-width: 0; }}

/* ══ Sidebar shell ══ */
#sidebar {{
  width: 360px; flex-shrink: 0;
  background: #13131f; border-left: 1px solid #252540;
  display: flex; flex-direction: column;
  height: 100vh; overflow: hidden;
}}

/* ── Search ── */
#search-wrap {{ padding: 10px 12px; border-bottom: 1px solid #252540; flex-shrink: 0; position: relative; z-index: 10; }}
#search {{ width: 100%; background: #0b0b15; border: 1px solid #333355; color: #e0e0e0; padding: 7px 10px; border-radius: 6px; font-size: 13px; outline: none; }}
#search:focus {{ border-color: #4E79A7; }}
#search-results {{ position: absolute; left: 12px; right: 12px; top: 44px; max-height: 200px; overflow-y: auto; background: #1a1a2e; border: 1px solid #333355; border-radius: 6px; display: none; z-index: 100; box-shadow: 0 8px 24px #00000088; }}
.search-item {{ padding: 6px 10px; cursor: pointer; font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; border-bottom: 1px solid #252540; }}
.search-item:last-child {{ border-bottom: none; }}
.search-item:hover {{ background: #252545; }}

/* ── Collapsible panel ── */
.cpanel {{ border-bottom: 1px solid #252540; flex-shrink: 0; }}
.cpanel-header {{
  display: flex; align-items: center; justify-content: space-between;
  padding: 7px 12px; cursor: pointer; user-select: none;
  transition: background 0.15s;
}}
.cpanel-header:hover {{ background: #1a1a2e; }}
.cpanel-title {{ display: flex; align-items: center; gap: 7px; }}
.cpanel-title h3 {{ font-size: 11px; color: #888; text-transform: uppercase; letter-spacing: 0.07em; }}
.cpanel-count {{ font-size: 10px; color: #777; background: #252540; padding: 1px 7px; border-radius: 8px; }}
.cpanel-count.warn {{ background: #2a0000; color: #cc5555; border: 1px solid #552222; }}
.cpanel-toggle {{ color: #444; font-size: 11px; transition: transform 0.2s; }}
.cpanel-toggle.open {{ transform: rotate(180deg); }}
.cpanel-body {{ overflow-y: auto; padding: 4px 12px 8px; max-height: 120px; }}
.cpanel-body.collapsed {{ display: none; }}

/* ── Entry point chips ── */
.ep-chip {{
  display: inline-flex; align-items: center; gap: 4px;
  background: #2a2200; border: 1px solid #FFD700; color: #FFD700;
  padding: 3px 8px; border-radius: 10px; font-size: 11px;
  margin: 2px 3px 2px 0; cursor: pointer; white-space: nowrap;
}}
.ep-chip:hover {{ background: #3a3000; }}
.ep-chip.active {{ background: #4a4000; box-shadow: 0 0 0 1px #FFD700; }}
.ep-type {{ font-size: 9px; color: #aa9900; text-transform: uppercase; }}

/* ── Sensitive chips ── */
.sensitive-chip {{
  display: inline-flex; align-items: center; gap: 4px;
  background: #2a0000; border: 1px solid #FF2222; color: #FF6666;
  padding: 3px 8px; border-radius: 10px; font-size: 11px;
  margin: 2px 3px 2px 0; cursor: pointer; white-space: nowrap;
}}
.sensitive-chip:hover {{ background: #3a0000; }}

/* ══ Tabs ══ */
#tabs {{ display: flex; border-bottom: 1px solid #252540; flex-shrink: 0; }}
.tab {{
  flex: 1; padding: 8px 0; font-size: 11px; text-align: center;
  color: #555; cursor: pointer; border-bottom: 2px solid transparent;
  text-transform: uppercase; letter-spacing: 0.06em; transition: color 0.15s;
  user-select: none;
}}
.tab:hover {{ color: #aaa; }}
.tab.active {{ color: #e0e0e0; border-bottom-color: #4E79A7; }}

/* ══ Main scroll area ══ */
#main-scroll {{ flex: 1; overflow-y: auto; min-height: 0; }}

/* ── Tab panes ── */
.tab-pane {{ display: none; padding: 12px; }}
.tab-pane.active {{ display: block; }}

/* ── Node details ── */
.kind-row {{ display: flex; align-items: center; gap: 6px; margin-bottom: 8px; flex-wrap: wrap; }}
.kind-badge {{ padding: 2px 9px; border-radius: 10px; font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; }}
.ep-star {{ color: #FFD700; font-size: 13px; }}
.meta-row {{ font-size: 12px; color: #888; margin-bottom: 5px; line-height: 1.4; word-break: break-all; }}
.meta-row b {{ color: #bbb; }}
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
.sensitive-block {{ background: #1a0000; border: 1px solid #552222; border-radius: 5px; padding: 8px 10px; margin-bottom: 10px; }}
.sensitive-block-title {{ font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; margin-bottom: 6px; color: #FF4444; }}
.finding-row {{ display: flex; justify-content: space-between; align-items: center; font-size: 11px; padding: 3px 0; border-bottom: 1px solid #2a0a0a; }}
.finding-row:last-child {{ border-bottom: none; }}
.finding-cat {{ color: #cc8888; }}
.finding-line {{ color: #554444; font-size: 10px; }}

/* ── Next-nodes (bottom of details tab) ── */
.next-section-title {{ font-size: 10px; color: #555; text-transform: uppercase; letter-spacing: 0.07em; margin: 12px 0 6px; display: flex; align-items: center; gap: 6px; }}
.next-section-title::before {{ content: ''; flex: 1; height: 1px; background: #252540; }}
.next-chip {{
  display: flex; align-items: center; gap: 6px;
  padding: 5px 8px; border-radius: 5px; cursor: pointer;
  border: 1px solid #252540; background: #0f0f1e; font-size: 12px; margin-bottom: 3px;
}}
.next-chip:hover {{ background: #1a1a30; border-color: #3a3a60; }}
.next-chip-arrow {{ color: #333; font-size: 11px; flex-shrink: 0; }}
.next-chip-label {{ flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: #ddd; }}
.next-chip-kind {{ font-size: 10px; text-transform: uppercase; padding: 1px 5px; border-radius: 8px; flex-shrink: 0; }}
.no-next {{ color: #444; font-size: 12px; font-style: italic; }}

/* ══ Flow tab ══ */
#flow-context {{
  background: #0f0f1e; border: 1px solid #252540; border-radius: 6px;
  padding: 8px 10px; margin-bottom: 10px; font-size: 11px; color: #777;
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
}}
#flow-context .fc-label {{ color: #555; text-transform: uppercase; letter-spacing: 0.06em; font-size: 10px; }}
#flow-context .fc-name {{ color: #FFD700; font-size: 11px; }}
.flow-hint {{ color: #555; font-size: 12px; font-style: italic; text-align: center; padding: 20px 0; }}

/* Flow steps */
.flow-path {{ display: flex; flex-direction: column; }}
.flow-step {{
  display: flex; align-items: flex-start; gap: 8px;
  padding: 6px 8px; border-radius: 5px; cursor: pointer;
  border: 1px solid transparent; transition: background 0.12s; position: relative;
}}
.flow-step:hover {{ background: #1a1a2e; border-color: #252545; }}
.flow-step.flow-active {{ background: #1a2030; border-color: #4E79A7; }}
.flow-step.flow-exit {{ border-left: 2px solid #59A14F; }}

/* connector line between steps */
.flow-connector {{ width: 1px; height: 8px; background: #252540; margin: 0 0 0 19px; flex-shrink: 0; }}

.flow-num {{
  width: 22px; height: 22px; border-radius: 50%;
  background: #1e1e35; border: 1px solid #333355;
  font-size: 10px; color: #666; display: flex; align-items: center; justify-content: center;
  flex-shrink: 0; font-weight: 600;
}}
.flow-step.flow-active .flow-num {{ background: #1e304a; border-color: #4E79A7; color: #4E79A7; }}
.flow-step.flow-exit .flow-num {{ background: #0f1e0f; border-color: #59A14F; color: #59A14F; }}
.flow-step:first-child .flow-num {{ background: #2a2200; border-color: #FFD700; color: #FFD700; }}

.flow-body {{ flex: 1; min-width: 0; }}
.flow-label {{ font-size: 12px; color: #ddd; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; line-height: 1.3; }}
.flow-meta {{ display: flex; align-items: center; gap: 5px; margin-top: 2px; flex-wrap: wrap; }}
.flow-kind {{ font-size: 10px; text-transform: uppercase; color: #666; }}
.flow-badge {{
  font-size: 9px; padding: 1px 5px; border-radius: 8px;
  text-transform: uppercase; letter-spacing: 0.05em; font-weight: 700;
}}
.badge-entry {{ background: #2a2200; color: #FFD700; border: 1px solid #FFD700; }}
.badge-exit  {{ background: #0f2a0f; color: #59A14F; border: 1px solid #59A14F; }}
.flow-more {{ color: #444; font-size: 11px; font-style: italic; text-align: center; padding: 8px 0; }}

.flow-entry-select {{
  display: flex; flex-wrap: wrap; gap: 5px; margin-top: 6px;
}}
.flow-ep-btn {{
  display: inline-flex; align-items: center; gap: 4px;
  background: #1e1e00; border: 1px solid #555500; color: #aa9900;
  padding: 3px 8px; border-radius: 8px; font-size: 11px; cursor: pointer;
}}
.flow-ep-btn:hover {{ background: #2a2a00; border-color: #FFD700; color: #FFD700; }}

/* ── Stats + Legend (fixed bottom) ── */
#bottom-bar {{ flex-shrink: 0; border-top: 1px solid #252540; }}
#legend-wrap {{ padding: 8px 12px; border-bottom: 1px solid #252540; }}
#legend-toggle {{ font-size: 10px; color: #555; cursor: pointer; text-transform: uppercase; letter-spacing: 0.06em; display: flex; align-items: center; justify-content: space-between; }}
#legend-toggle:hover {{ color: #888; }}
#legend-body {{ display: none; margin-top: 6px; }}
.legend-row {{ display: flex; align-items: center; gap: 7px; padding: 2px 0; font-size: 11px; color: #888; }}
.legend-dot {{ width: 9px; height: 9px; border-radius: 50%; flex-shrink: 0; }}
.legend-diamond {{ width: 9px; height: 9px; transform: rotate(45deg); flex-shrink: 0; }}
#stats {{ padding: 5px 12px; font-size: 10px; color: #3a3a5a; }}
</style>
</head>
<body>
<div id="graph"></div>
<div id="sidebar">

  <!-- Search -->
  <div id="search-wrap">
    <input id="search" type="text" placeholder="Search nodes…" autocomplete="off">
    <div id="search-results"></div>
  </div>

  <!-- Entry Points (collapsible) -->
  <div class="cpanel" id="ep-panel">
    <div class="cpanel-header" onclick="togglePanel('ep')">
      <div class="cpanel-title">
        <h3>⭐ Entry Points</h3>
        <span class="cpanel-count" id="ep-count">0</span>
      </div>
      <span class="cpanel-toggle" id="ep-toggle">▼</span>
    </div>
    <div class="cpanel-body collapsed" id="ep-body">
      <div id="ep-chips"></div>
    </div>
  </div>

  <!-- Sensitive Files (collapsible) -->
  <div class="cpanel" id="sensitive-panel">
    <div class="cpanel-header" onclick="togglePanel('sensitive')">
      <div class="cpanel-title">
        <h3>🔴 Sensitive Files</h3>
        <span class="cpanel-count" id="sensitive-count">0</span>
      </div>
      <span class="cpanel-toggle" id="sensitive-toggle">▼</span>
    </div>
    <div class="cpanel-body collapsed" id="sensitive-body">
      <div id="sensitive-chips"></div>
    </div>
  </div>

  <!-- Tabs -->
  <div id="tabs">
    <div class="tab active" onclick="switchTab('details')" id="tab-details">Details</div>
    <div class="tab" onclick="switchTab('flow')" id="tab-flow">⚡ Flow</div>
  </div>

  <!-- Scrollable main area -->
  <div id="main-scroll">

    <!-- Details tab -->
    <div class="tab-pane active" id="pane-details">
      <div id="info-content">
        <div class="no-summary">Click any node or ⭐ entry point to see its working summary</div>
      </div>
      <div id="next-nodes-wrap" style="display:none">
        <div class="next-section-title">Calls / Connects to</div>
        <div id="next-nodes-list"></div>
      </div>
    </div>

    <!-- Flow tab -->
    <div class="tab-pane" id="pane-flow">
      <div id="flow-context" style="display:none"></div>
      <div id="flow-content">
        <div class="flow-hint">
          Click an ⭐ entry point above to see the full execution flow from entry to exit
        </div>
      </div>
    </div>

  </div>

  <!-- Stats + legend fixed at bottom -->
  <div id="bottom-bar">
    <div id="legend-wrap">
      <div id="legend-toggle" onclick="toggleLegend()">
        <span>Legend</span><span id="legend-arrow">▲</span>
      </div>
      <div id="legend-body">
        <div class="legend-row"><span style="font-size:12px;line-height:1">⭐</span> Entry point</div>
        <div class="legend-row"><div class="legend-dot" style="background:#4E79A7"></div> File</div>
        <div class="legend-row"><div class="legend-dot" style="background:#F28E2B"></div> Class</div>
        <div class="legend-row"><div class="legend-dot" style="background:#59A14F"></div> Function</div>
        <div class="legend-row"><div class="legend-dot" style="background:#76B7B2"></div> Method</div>
        <div class="legend-row"><div class="legend-diamond" style="background:#E15759"></div> Library/Import</div>
        <div class="legend-row"><div class="legend-dot" style="background:#FF2222"></div> Sensitive file</div>
        <div class="legend-row"><div class="legend-dot" style="background:#59A14F;border:1px solid #59A14F"></div> Exit node (no outgoing calls)</div>
      </div>
    </div>
    <div id="stats"></div>
  </div>

</div>

<script src="https://unpkg.com/vis-network/standalone/umd/vis-network.min.js"></script>
<script>
const RAW = {graph_json};
const nodeMap = {{}};
RAW.nodes.forEach(n => {{ nodeMap[n.id] = n; }});

// Traversal paths per entry point (BFS)
const TRAVERSALS = RAW.traversals || {{}};

// Outgoing adjacency
const outAdj = {{}};
RAW.edges.forEach(e => {{
  if (!outAdj[e.from]) outAdj[e.from] = [];
  outAdj[e.from].push({{ id: e.to, relation: e.relation }});
}});

const kindColors = {{
  file: '#4E79A7', class: '#F28E2B', function: '#59A14F',
  method: '#76B7B2', import: '#E15759'
}};

const ENTRY_SET = new Set(RAW.entry_points || []);

// ── vis-network ──
const visNodes = new vis.DataSet(RAW.nodes.map(n => ({{
  id: n.id,
  label: n.is_entry_point ? '⭐ ' + n.label : n.label,
  color: n.color, shape: n.shape, size: n.size || 14,
  font: {{ color: '#e0e0e0', size: n.is_entry_point ? 13 : 11 }},
  borderWidth: n.is_entry_point ? 2 : 1,
}})));
const visEdges = new vis.DataSet(RAW.edges);
const network = new vis.Network(
  document.getElementById('graph'),
  {{ nodes: visNodes, edges: visEdges }},
  {{
    physics: {{ stabilization: {{ iterations: 200 }}, barnesHut: {{ gravitationalConstant: -9000, springLength: 130 }} }},
    interaction: {{ tooltipDelay: 80, hideEdgesOnDrag: true }},
    edges: {{ smooth: {{ type: 'continuous', roundness: 0.25 }} }},
  }}
);

document.getElementById('stats').textContent =
  RAW.nodes.length + ' nodes · ' + RAW.edges.length + ' edges · ' +
  (RAW.entry_points || []).length + ' entry points · ' +
  (RAW.sensitive_files || []).length + ' sensitive';

// ── Panel toggle ──
const panelOpen = {{ ep: false, sensitive: false }};
function togglePanel(name) {{
  panelOpen[name] = !panelOpen[name];
  const body = document.getElementById(name + '-body');
  const tog  = document.getElementById(name + '-toggle');
  body.classList.toggle('collapsed', !panelOpen[name]);
  tog.classList.toggle('open', panelOpen[name]);
}}

// Legend
function toggleLegend() {{
  const b = document.getElementById('legend-body');
  const a = document.getElementById('legend-arrow');
  const open = b.style.display === 'block';
  b.style.display = open ? 'none' : 'block';
  a.textContent = open ? '▲' : '▼';
}}

// ── Tabs ──
let activeTab = 'details';
function switchTab(name) {{
  activeTab = name;
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
  document.getElementById('tab-' + name).classList.add('active');
  document.getElementById('pane-' + name).classList.add('active');
}}

// ── Helpers ──
const SECTION_KEYS = ['WHAT','WHY','IMPACT','EXTEND','DECAY','VULNERABILITIES'];
const SECTION_ICONS = {{ WHAT:'📌', WHY:'🎯', IMPACT:'⚡', EXTEND:'🔧', DECAY:'⏳', VULNERABILITIES:'🔴' }};

function parseSummary(text) {{
  if (!text) return null;
  const sections = {{}};
  let cur = null;
  for (const line of text.split('\\n')) {{
    const t = line.trim();
    const m = t.match(/^(WHAT|WHY|IMPACT|EXTEND|DECAY|VULNERABILITIES):\\s*(.*)/i);
    if (m) {{ cur = m[1].toUpperCase(); sections[cur] = m[2] ? [m[2]] : []; }}
    else if (cur && t) sections[cur].push(t);
  }}
  return Object.keys(sections).length ? sections : null;
}}

function esc(s) {{ return (s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }}

function renderSection(key, lines) {{
  const cls = key === 'VULNERABILITIES' ? 'vuln' : key.toLowerCase();
  return `<div class="section section-${{cls}}">
    <div class="section-label">${{SECTION_ICONS[key]||''}} ${{key}}</div>
    <div class="section-body">${{esc(lines.join(' '))}}</div></div>`;
}}

function shortLabel(lbl, max) {{
  return lbl.length > max ? lbl.slice(0, max - 1) + '…' : lbl;
}}

// ── Current state ──
let currentNodeId = null;
let currentEntryId = null;  // entry point in flow context

// ── Details tab renderer ──
function renderDetails(n) {{
  const kc = kindColors[n.kind] || '#888';
  let html = '<div class="kind-row">';
  html += `<span class="kind-badge" style="background:${{kc}}22;color:${{kc}};border:1px solid ${{kc}}">${{n.kind}}</span>`;
  if (n.is_entry_point) html += `<span class="ep-star">⭐</span><span style="font-size:11px;color:#aa9900">${{n.entry_point_type||''}}</span>`;
  html += '</div>';
  html += `<div class="meta-row"><b>Name:</b> ${{esc(n.label)}}</div>`;
  if (n.file) html += `<div class="meta-row"><b>File:</b> ${{esc(n.file)}}${{n.line ? '&nbsp;:' + n.line : ''}}</div>`;

  if (n.is_sensitive && n.sensitive_meta && n.sensitive_meta.findings) {{
    html += `<div class="sensitive-block"><div class="sensitive-block-title">🔴 SENSITIVE — CREDENTIAL / PII DETECTED</div>`;
    n.sensitive_meta.findings.forEach(f => {{
      html += `<div class="finding-row"><span class="finding-cat">${{esc(f.description)}}</span><span class="finding-line">line ${{f.line}}</span></div>`;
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
    html += `<div class="no-summary">No summary available</div>
      <div class="enrich-err">⚠ LLM enrichment failed:<br>${{esc(n.enrich_error)}}</div>`;
  }} else {{
    html += '<div class="no-summary">No summary — run jarvis-graphify without --no-enrich</div>';
  }}

  document.getElementById('info-content').innerHTML = html;

  // Next nodes
  const nexts = outAdj[n.id] || [];
  const wrap = document.getElementById('next-nodes-wrap');
  if (nexts.length) {{
    document.getElementById('next-nodes-list').innerHTML = nexts.map(e => {{
      const tn = nodeMap[e.id];
      if (!tn) return '';
      const kc2 = kindColors[tn.kind] || '#888';
      return `<div class="next-chip" onclick="focusNode('${{e.id}}', false)">
        <span class="next-chip-arrow">→</span>
        <span class="next-chip-label" title="${{esc(tn.label)}}">${{esc(tn.label)}}</span>
        <span class="next-chip-kind" style="background:${{kc2}}22;color:${{kc2}};border:1px solid ${{kc2}}">${{tn.kind}}</span>
      </div>`;
    }}).join('');
    wrap.style.display = 'block';
  }} else {{
    wrap.style.display = 'none';
  }}
}}

// ── Flow tab renderer ──
function renderFlow(nodeId, entryId) {{
  const ctxEl    = document.getElementById('flow-context');
  const flowEl   = document.getElementById('flow-content');

  // If a specific entryId is provided, render that path
  if (entryId && TRAVERSALS[entryId]) {{
    currentEntryId = entryId;
    const path = TRAVERSALS[entryId];
    const epNode = nodeMap[entryId];
    ctxEl.style.display = 'flex';
    ctxEl.innerHTML = `<span class="fc-label">Flow from:</span>
      <span class="fc-name">⭐ ${{esc(shortLabel(epNode ? epNode.label : entryId, 30))}}</span>`;
    renderFlowPath(path, nodeId, flowEl);
    return;
  }}

  // Node clicked without entry context — find reachable from entry points
  if (!entryId && nodeId) {{
    // Check if this is itself an entry point
    if (ENTRY_SET.has(nodeId) && TRAVERSALS[nodeId]) {{
      currentEntryId = nodeId;
      ctxEl.style.display = 'flex';
      ctxEl.innerHTML = `<span class="fc-label">Flow from:</span>
        <span class="fc-name">⭐ ${{esc(shortLabel(nodeMap[nodeId]?.label || nodeId, 30))}}</span>`;
      renderFlowPath(TRAVERSALS[nodeId], nodeId, flowEl);
      return;
    }}

    // If we already have a context entry, find node in that path
    if (currentEntryId && TRAVERSALS[currentEntryId]) {{
      const path = TRAVERSALS[currentEntryId];
      if (path.includes(nodeId)) {{
        const epNode = nodeMap[currentEntryId];
        ctxEl.style.display = 'flex';
        ctxEl.innerHTML = `<span class="fc-label">Flow from:</span>
          <span class="fc-name">⭐ ${{esc(shortLabel(epNode ? epNode.label : currentEntryId, 30))}}</span>`;
        renderFlowPath(path, nodeId, flowEl);
        return;
      }}
    }}

    // Find all entry points that can reach this node
    const reachableFrom = Object.entries(TRAVERSALS)
      .filter(([eid, path]) => path.includes(nodeId))
      .map(([eid]) => eid);

    if (reachableFrom.length) {{
      ctxEl.style.display = 'none';
      flowEl.innerHTML = `
        <div class="flow-hint" style="margin-bottom:8px">This node is reachable from:</div>
        <div class="flow-entry-select">
          ${{reachableFrom.slice(0, 8).map(eid => {{
            const en = nodeMap[eid];
            return `<span class="flow-ep-btn" onclick="renderFlow('${{nodeId}}','${{eid}}');switchTab('flow')">
              ⭐ ${{esc(shortLabel(en ? en.label : eid, 22))}}
            </span>`;
          }}).join('')}}
        </div>`;
    }} else {{
      ctxEl.style.display = 'none';
      flowEl.innerHTML = '<div class="flow-hint">No entry point leads to this node — it may be a standalone utility or library.</div>';
    }}
    return;
  }}

  ctxEl.style.display = 'none';
  flowEl.innerHTML = '<div class="flow-hint">Click an ⭐ entry point above to see the full execution flow from entry → exit</div>';
}}

function renderFlowPath(path, activeId, el) {{
  // Detect exit nodes: nodes in path with no outgoing edges that stay in path
  const pathSet = new Set(path);
  const isExit = id => !(outAdj[id] || []).some(e => pathSet.has(e.id));

  const steps = path.slice(0, 40);
  let html = '<div class="flow-path">';
  steps.forEach((nid, i) => {{
    const n = nodeMap[nid];
    if (!n) return;
    const kc = kindColors[n.kind] || '#888';
    const exit = isExit(nid);
    const isActiveStep = nid === activeId;
    const isEntryStep = i === 0;

    if (i > 0) html += '<div class="flow-connector"></div>';
    html += `<div class="flow-step${{isActiveStep ? ' flow-active' : ''}}${{exit ? ' flow-exit' : ''}}"
               onclick="focusNode('${{nid}}', false); switchTab('details')">
      <div class="flow-num">${{i + 1}}</div>
      <div class="flow-body">
        <div class="flow-label" title="${{esc(n.label)}}">${{esc(shortLabel(n.label, 28))}}</div>
        <div class="flow-meta">
          <span class="flow-kind" style="color:${{kc}}">${{n.kind}}</span>
          ${{isEntryStep ? '<span class="flow-badge badge-entry">ENTRY</span>' : ''}}
          ${{exit ? '<span class="flow-badge badge-exit">EXIT</span>' : ''}}
          ${{n.file ? '<span style="font-size:9px;color:#444">' + esc(shortLabel(n.file, 22)) + '</span>' : ''}}
        </div>
      </div>
    </div>`;
  }});
  html += '</div>';
  if (path.length > 40) {{
    html += `<div class="flow-more">+${{path.length - 40}} more nodes in path</div>`;
  }}
  el.innerHTML = html;
}}

// ── Focus a node (select + pan + update panels) ──
function focusNode(id, resetEntry) {{
  currentNodeId = id;
  if (resetEntry) currentEntryId = ENTRY_SET.has(id) ? id : null;

  network.selectNodes([id]);
  network.focus(id, {{ scale: 1.2, animation: {{ duration: 350 }} }});

  const n = nodeMap[id];
  if (n) renderDetails(n);
  renderFlow(id, ENTRY_SET.has(id) ? id : (currentEntryId || null));

  // Highlight active chip
  document.querySelectorAll('.ep-chip').forEach(c => {{
    c.classList.toggle('active', c.dataset.id === id);
  }});
}}

// ── Build entry point chips ──
const epBody   = document.getElementById('ep-chips');
const epCount  = document.getElementById('ep-count');
const eps = RAW.entry_points || [];
epCount.textContent = eps.length;
if (!eps.length) {{
  epBody.innerHTML = '<span style="color:#444;font-size:11px">None detected</span>';
}} else {{
  eps.forEach(id => {{
    const n = nodeMap[id];
    if (!n) return;
    const chip = document.createElement('span');
    chip.className = 'ep-chip';
    chip.dataset.id = id;
    chip.innerHTML = `⭐ ${{esc(n.label)}} <span class="ep-type">${{n.entry_point_type||''}}</span>`;
    chip.onclick = () => {{
      focusNode(id, true);
      // Auto-switch to flow tab when entry point is clicked
      switchTab('flow');
    }};
    epBody.appendChild(chip);
  }});
  // Auto-open if few enough entries
  if (eps.length <= 12) togglePanel('ep');
}}

// ── Build sensitive file chips ──
const sensBody  = document.getElementById('sensitive-chips');
const sensCount = document.getElementById('sensitive-count');
const sfs = RAW.sensitive_files || [];
sensCount.textContent = sfs.length;
if (sfs.length) {{
  sensCount.classList.add('warn');
  sfs.forEach(id => {{
    const n = nodeMap[id];
    if (!n) return;
    const count = (n.sensitive_meta || {{}}).finding_count || 1;
    const chip = document.createElement('span');
    chip.className = 'sensitive-chip';
    chip.innerHTML = `🔴 ${{esc(n.label)}} <span style="font-size:10px;opacity:0.7">(${{count}})</span>`;
    chip.onclick = () => focusNode(id, true);
    sensBody.appendChild(chip);
  }});
  if (sfs.length <= 8) togglePanel('sensitive');
}} else {{
  sensBody.innerHTML = '<span style="color:#2a5a2a;font-size:11px">✓ None detected</span>';
}}

// ── Network click ──
network.on('click', params => {{
  if (params.nodes.length > 0) focusNode(params.nodes[0], false);
}});

// ── Search ──
const searchEl  = document.getElementById('search');
const resultsEl = document.getElementById('search-results');
searchEl.addEventListener('input', () => {{
  const q = searchEl.value.toLowerCase().trim();
  resultsEl.innerHTML = '';
  if (!q) {{ resultsEl.style.display = 'none'; return; }}
  const matches = RAW.nodes.filter(n => n.label.toLowerCase().includes(q)).slice(0, 25);
  if (!matches.length) {{ resultsEl.style.display = 'none'; return; }}
  resultsEl.style.display = 'block';
  matches.forEach(n => {{
    const div = document.createElement('div');
    div.className = 'search-item';
    const kc = kindColors[n.kind] || '#888';
    div.innerHTML = `<span style="color:${{kc}};font-size:10px;text-transform:uppercase;margin-right:5px">${{n.kind}}</span>${{esc(n.label)}}`;
    div.onclick = () => {{
      focusNode(n.id, false);
      resultsEl.style.display = 'none';
      searchEl.value = '';
    }};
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


# ── Feedback template ──────────────────────────────────────────────────────

_FEEDBACK_TEMPLATE = """\
# Scan Feedback — `{version_tag}`

| | |
|---|---|
| **Project** | `{project_name}` |
| **Project UUID** | `{project_uuid}` |
| **Scan version** | `{version_tag}` (v{version}) |
| **Scanned at** | {scanned_at} |
| **Scanned by** | {machine_user} @ {machine_ip} |
| **Project path** | `{project_path}` |
| **Graph** | {nodes} nodes · {edges} edges · {entry_points} entry points · {sensitive_files} sensitive files |

> Fill this in after reviewing `graph_understanding.md` / `graph.html`.
> It is versioned with each scan (see `history/{version_tag}/`) and pushed to the
> Jarvis server together with the other outputs when server push is configured.

## 1. Wrong or unclear summaries
<!-- node label · file:line · what is wrong -->
-

## 2. Missed entities
<!-- functions / classes / files / libraries the scan did not capture -->
-

## 3. Entry points
<!-- missing entry points, or nodes wrongly marked as entry points -->
-

## 4. Sensitive-data findings
<!-- false positives to exclude (add to settings.json → exclude.sensitivity_files)
     or real secrets that were missed -->
-

## 5. Nomenclature / structure
<!-- places where summaries don't follow the project's own naming or architecture -->
-

## 6. General feedback
-
"""


def write_feedback_md(out_dir: Path, meta: dict, entry: dict) -> Path:
    """Write feedback.md for this scan version (overwritten per scan; the
    per-version copy lives in history/<version_tag>/)."""
    out = out_dir / "feedback.md"
    out.write_text(
        _FEEDBACK_TEMPLATE.format(
            project_name=meta["project_name"],
            project_uuid=meta["project_uuid"],
            **entry,
        ),
        encoding="utf-8",
    )
    return out
