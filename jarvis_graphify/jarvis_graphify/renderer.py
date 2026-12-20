"""Output renderers — graph.html, graph.json, graph_understanding.md, feedback.md."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

# ── JSON ───────────────────────────────────────────────────────────────────

def write_graph_json(graph: dict, out_dir: Path) -> Path:
    out = out_dir / "graph.json"
    out.write_text(json.dumps(graph, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


# ── HTML ───────────────────────────────────────────────────────────────────
# Template uses __TOKEN__ placeholders (str.replace) so CSS/JS braces stay plain.

_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Jarvis Graphify — __TITLE__</title>
<style>
* { box-sizing: border-box; margin: 0; padding: 0; }
:root {
  --bg: #0b0e17; --panel: #121627; --panel2: #181d33; --line: #262c49;
  --text: #dde3f0; --dim: #8a92ad; --faint: #565e7d;
  --blue: #5B8DEF; --gold: #FFD700; --red: #FF5252; --green: #59A14F;
}
html, body { height: 100%; }
body {
  background: var(--bg); color: var(--text);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, sans-serif;
  display: flex; flex-direction: column; overflow: hidden;
}

/* ══ Top bar ══ */
#topbar {
  display: flex; align-items: center; gap: 14px; padding: 8px 14px;
  background: var(--panel); border-bottom: 1px solid var(--line); flex-shrink: 0;
}
#topbar .logo { font-weight: 700; font-size: 14px; letter-spacing: .02em; }
#topbar .logo span { color: var(--blue); }
#topbar .proj { font-size: 12px; color: var(--dim); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
#topbar .spacer { flex: 1; }
#topbar .stats { font-size: 11px; color: var(--faint); white-space: nowrap; }
.tbtn {
  background: var(--panel2); color: var(--dim); border: 1px solid var(--line);
  border-radius: 6px; padding: 4px 10px; font-size: 11px; cursor: pointer; user-select: none;
  transition: all .15s; white-space: nowrap;
}
.tbtn:hover { color: var(--text); border-color: var(--blue); }
.tbtn.on { color: var(--blue); border-color: var(--blue); background: #16203a; }

/* filter bar */
#filter-bar {
  display: none; align-items: center; gap: 12px; flex-wrap: wrap;
  padding: 7px 14px; background: var(--panel2); border-bottom: 1px solid var(--line);
  font-size: 11px; color: var(--dim); flex-shrink: 0;
}
#filter-bar.open { display: flex; }
.fb-label { color: var(--faint); text-transform: uppercase; letter-spacing: .06em; font-size: 10px; }
.fb-chk { display: inline-flex; align-items: center; gap: 4px; cursor: pointer; user-select: none; }
.fb-chk input { accent-color: var(--blue); cursor: pointer; }
.fb-sep { width: 1px; height: 16px; background: var(--line); }
.fb-quick { cursor: pointer; padding: 2px 9px; border: 1px solid var(--line); border-radius: 12px; color: var(--dim); }
.fb-quick:hover { color: var(--blue); border-color: var(--blue); }

/* ══ Main split ══ */
#main { flex: 1; display: flex; min-height: 0; }
#graph-wrap { flex: 1; position: relative; min-width: 0; }
#graph { position: absolute; inset: 0; }
#graph-hint { position: absolute; left: 12px; bottom: 10px; font-size: 10px; color: var(--faint); pointer-events: none; }

/* ══ Sidebar ══ */
#sidebar {
  width: 400px; flex-shrink: 0; background: var(--panel);
  border-left: 1px solid var(--line); display: flex; flex-direction: column; min-height: 0;
}
#search-wrap { padding: 10px 12px; border-bottom: 1px solid var(--line); position: relative; flex-shrink: 0; }
#search {
  width: 100%; background: var(--bg); border: 1px solid var(--line); color: var(--text);
  padding: 8px 12px; border-radius: 8px; font-size: 13px; outline: none;
}
#search:focus { border-color: var(--blue); }
#search-results {
  position: absolute; left: 12px; right: 12px; top: 46px; max-height: 240px; overflow-y: auto;
  background: var(--panel2); border: 1px solid var(--line); border-radius: 8px;
  display: none; z-index: 100; box-shadow: 0 10px 30px #00000090;
}
.search-item { padding: 7px 11px; cursor: pointer; font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; border-bottom: 1px solid var(--line); }
.search-item:last-child { border-bottom: none; }
.search-item:hover { background: #20274a; }

/* chips row */
#chips { display: flex; gap: 6px; padding: 8px 12px; border-bottom: 1px solid var(--line); flex-shrink: 0; flex-wrap: wrap; }
.chip-btn {
  display: inline-flex; align-items: center; gap: 5px; font-size: 11px; cursor: pointer;
  border-radius: 20px; padding: 3px 10px; border: 1px solid var(--line); color: var(--dim);
  background: var(--panel2); user-select: none;
}
.chip-btn b { font-size: 11px; }
.chip-btn.entry.on, .chip-btn.entry:hover { color: var(--gold); border-color: var(--gold); }
.chip-btn.exit.on, .chip-btn.exit:hover { color: var(--green); border-color: var(--green); }
.chip-btn.sens.on, .chip-btn.sens:hover { color: var(--red); border-color: var(--red); }
#chip-list { display: none; padding: 4px 12px 10px; border-bottom: 1px solid var(--line); max-height: 140px; overflow-y: auto; flex-shrink: 0; }
.mini-chip {
  display: inline-flex; align-items: center; gap: 4px; margin: 2px 4px 2px 0;
  font-size: 11px; padding: 3px 9px; border-radius: 10px; cursor: pointer; white-space: nowrap;
  border: 1px solid var(--line); color: var(--dim); background: var(--bg);
}
.mini-chip:hover { color: var(--text); border-color: var(--blue); }

/* tabs */
#tabs { display: flex; border-bottom: 1px solid var(--line); flex-shrink: 0; }
.tab {
  flex: 1; padding: 9px 0; font-size: 11px; text-align: center; color: var(--faint);
  cursor: pointer; border-bottom: 2px solid transparent; text-transform: uppercase;
  letter-spacing: .07em; user-select: none;
}
.tab:hover { color: var(--dim); }
.tab.active { color: var(--text); border-bottom-color: var(--blue); }
#main-scroll { flex: 1; overflow-y: auto; min-height: 0; }
.tab-pane { display: none; padding: 12px; }
.tab-pane.active { display: block; }

/* details */
.kind-row { display: flex; align-items: center; gap: 6px; margin-bottom: 8px; flex-wrap: wrap; }
.kind-badge { padding: 2px 9px; border-radius: 10px; font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: .04em; }
.pt-badge { font-size: 10px; padding: 2px 8px; border-radius: 10px; font-weight: 700; }
.pt-entry { background: #2a2200; color: var(--gold); border: 1px solid var(--gold); }
.pt-exit  { background: #12240f; color: var(--green); border: 1px solid var(--green); }
.meta-row { font-size: 12px; color: var(--dim); margin-bottom: 5px; line-height: 1.4; word-break: break-all; }
.meta-row b { color: var(--text); font-weight: 600; }
.section { margin-bottom: 10px; }
.section-label { font-size: 10px; font-weight: 700; text-transform: uppercase; letter-spacing: .08em; margin-bottom: 3px; }
.section-body { font-size: 12.5px; line-height: 1.65; color: #c9d0e4; background: var(--bg); border-left: 3px solid #333; padding: 7px 10px; border-radius: 0 6px 6px 0; white-space: pre-wrap; }
.s-what   .section-label { color: #5B8DEF; } .s-what   .section-body { border-color: #5B8DEF; }
.s-why    .section-label { color: #59A14F; } .s-why    .section-body { border-color: #59A14F; }
.s-impact .section-label { color: #F28E2B; } .s-impact .section-body { border-color: #F28E2B; }
.s-extend .section-label { color: #76B7B2; } .s-extend .section-body { border-color: #76B7B2; }
.s-decay  .section-label { color: #EDC948; } .s-decay  .section-body { border-color: #EDC948; }
.s-vulnerabilities .section-label { color: #E15759; } .s-vulnerabilities .section-body { border-color: #E15759; }
.s-plain .section-body { border-color: #333; }
.no-summary { color: var(--faint); font-style: italic; font-size: 12px; margin: 8px 0; }
.sensitive-block { background: #1c0808; border: 1px solid #582222; border-radius: 8px; padding: 8px 11px; margin-bottom: 10px; }
.sensitive-title { font-size: 11px; font-weight: 700; text-transform: uppercase; margin-bottom: 6px; color: var(--red); }
.finding-row { display: flex; justify-content: space-between; font-size: 11px; padding: 3px 0; border-bottom: 1px solid #2a0f0f; gap: 8px; }
.finding-row:last-child { border-bottom: none; }
.finding-cat { color: #d99; }
.finding-line { color: #744; font-size: 10px; flex-shrink: 0; }

/* connections */
.conn-title { font-size: 10px; color: var(--faint); text-transform: uppercase; letter-spacing: .07em; margin: 14px 0 6px; display: flex; align-items: center; gap: 6px; }
.conn-title::after { content: ''; flex: 1; height: 1px; background: var(--line); }
.conn-item {
  border: 1px solid var(--line); background: var(--bg); border-radius: 7px;
  padding: 6px 9px; margin-bottom: 5px; cursor: pointer; transition: border-color .12s;
}
.conn-item:hover { border-color: var(--blue); }
.conn-head { display: flex; align-items: center; gap: 6px; }
.conn-arrow { color: var(--faint); font-size: 11px; flex-shrink: 0; }
.conn-label { flex: 1; font-size: 12px; color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.conn-rel { font-size: 9px; text-transform: uppercase; padding: 1px 6px; border-radius: 8px; flex-shrink: 0; letter-spacing: .05em; }
.conn-reason { font-size: 11px; color: var(--dim); margin-top: 3px; line-height: 1.45; }
.conn-sum { font-size: 11px; color: #9fb0d8; margin-top: 3px; line-height: 1.45; font-style: italic; }
.start-here { display: inline-flex; align-items: center; gap: 6px; margin: 6px 0 10px;
  background: #221c00; border: 1px solid var(--gold); color: var(--gold);
  padding: 5px 11px; border-radius: 8px; font-size: 12px; cursor: pointer; }
.start-here:hover { background: #322a00; }
.impact-badge { font-size: 10px; padding: 2px 8px; border-radius: 10px; font-weight: 700;
  background: #2a1600; color: #F28E2B; border: 1px solid #F28E2B; }
.libintel { background: var(--bg); border: 1px solid var(--line); border-radius: 8px; padding: 8px 11px; margin-bottom: 10px; }
.libintel-title { font-size: 10px; font-weight: 700; text-transform: uppercase; letter-spacing: .07em; color: #EDC948; margin-bottom: 6px; display: flex; gap: 6px; align-items: center; }
.exp-tag { font-size: 9px; padding: 1px 6px; border-radius: 8px; background: #241c33; color: #B07AA1; border: 1px solid #B07AA1; }
.li-row { display: flex; justify-content: space-between; font-size: 11.5px; padding: 2px 0; color: var(--dim); gap: 10px; }
.li-row b { color: var(--text); font-weight: 600; }
.li-vuln { font-size: 11px; padding: 4px 0 2px; border-top: 1px solid var(--line); margin-top: 4px; color: #d99; line-height: 1.5; }
.li-fixed { color: var(--green); }

/* flow */
#flow-context { background: var(--bg); border: 1px solid var(--line); border-radius: 8px; padding: 8px 10px; margin-bottom: 10px; font-size: 11px; color: var(--dim); display: none; align-items: center; gap: 8px; flex-wrap: wrap; }
.flow-hint { color: var(--faint); font-size: 12px; font-style: italic; text-align: center; padding: 22px 8px; line-height: 1.6; }
.flow-step { display: flex; align-items: flex-start; gap: 8px; padding: 6px 8px; border-radius: 7px; cursor: pointer; border: 1px solid transparent; }
.flow-step:hover { background: var(--panel2); border-color: var(--line); }
.flow-step.flow-active { background: #16203a; border-color: var(--blue); }
.flow-connector { width: 1px; height: 8px; background: var(--line); margin-left: 19px; }
.flow-num { width: 22px; height: 22px; border-radius: 50%; background: var(--panel2); border: 1px solid var(--line); font-size: 10px; color: var(--dim); display: flex; align-items: center; justify-content: center; flex-shrink: 0; font-weight: 600; }
.flow-step.f-entry .flow-num { background: #2a2200; border-color: var(--gold); color: var(--gold); }
.flow-step.f-exit  .flow-num { background: #12240f; border-color: var(--green); color: var(--green); }
.flow-label { font-size: 12px; color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.flow-meta { display: flex; gap: 6px; margin-top: 2px; align-items: center; flex-wrap: wrap; }
.flow-kind { font-size: 10px; text-transform: uppercase; }
.flow-file { font-size: 9px; color: var(--faint); }
.flow-badge { font-size: 9px; padding: 1px 6px; border-radius: 8px; font-weight: 700; text-transform: uppercase; }
.flow-more { color: var(--faint); font-size: 11px; font-style: italic; text-align: center; padding: 8px 0; }
.flow-ep-btn { display: inline-flex; gap: 4px; background: #1e1e00; border: 1px solid #555500; color: #aa9900; padding: 3px 9px; border-radius: 9px; font-size: 11px; cursor: pointer; margin: 2px 4px 2px 0; }
.flow-ep-btn:hover { border-color: var(--gold); color: var(--gold); }

/* tree */
#tree-pane { font-size: 12.5px; }
.tree ul { list-style: none; padding-left: 16px; }
.tree > ul { padding-left: 2px; }
.tree li { margin: 1px 0; }
.tree-row { display: flex; align-items: center; gap: 6px; padding: 3px 6px; border-radius: 6px; cursor: pointer; }
.tree-row:hover { background: var(--panel2); }
.tree-row.dim-lbl { color: var(--dim); }
.tree-caret { width: 12px; font-size: 9px; color: var(--faint); flex-shrink: 0; transition: transform .12s; }
.tree-caret.open { transform: rotate(90deg); }
.tree-icon { flex-shrink: 0; font-size: 12px; }
.tree-label { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex: 1; }
.tree-count { font-size: 10px; color: var(--faint); flex-shrink: 0; }
.tree-kids { display: none; }
.tree-kids.open { display: block; }

/* legend */
#legend { border-top: 1px solid var(--line); padding: 8px 12px; flex-shrink: 0; display: none; }
.legend-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 3px 12px; }
.legend-row { display: flex; align-items: center; gap: 7px; font-size: 11px; color: var(--dim); }
.legend-dot { width: 9px; height: 9px; border-radius: 50%; flex-shrink: 0; }
.legend-sq { width: 9px; height: 9px; flex-shrink: 0; }
.legend-di { width: 9px; height: 9px; transform: rotate(45deg); flex-shrink: 0; }
</style>
</head>
<body>

<div id="topbar">
  <div class="logo">🗺 jarvis-<span>graphify</span></div>
  <div class="proj">__TITLE__</div>
  <div class="spacer"></div>
  <div class="stats" id="stats"></div>
  <div class="tbtn" onclick="fitView()" title="Fit graph to screen">⛶ Fit</div>
  <div class="tbtn" onclick="zoomBy(1.25)" title="Zoom in">＋</div>
  <div class="tbtn" onclick="zoomBy(0.8)" title="Zoom out">－</div>
  <div class="tbtn on" id="physics-btn" onclick="togglePhysics()" title="Toggle force layout">物 Physics</div>
  <div class="tbtn" id="filter-btn" onclick="toggleFilterBar()" title="Show/hide node types">⚑ Filter</div>
  <div class="tbtn" id="legend-btn" onclick="toggleLegend()">Legend</div>
</div>

<div id="filter-bar">
  <span class="fb-label">Show node types:</span>
  <label class="fb-chk"><input type="checkbox" data-kind="project"  checked onchange="applyFilter()"> project</label>
  <label class="fb-chk"><input type="checkbox" data-kind="package"  checked onchange="applyFilter()"> folders</label>
  <label class="fb-chk"><input type="checkbox" data-kind="file"     checked onchange="applyFilter()"> files</label>
  <label class="fb-chk"><input type="checkbox" data-kind="class"    checked onchange="applyFilter()"> classes</label>
  <label class="fb-chk"><input type="checkbox" data-kind="function" checked onchange="applyFilter()"> functions</label>
  <label class="fb-chk"><input type="checkbox" data-kind="method"   checked onchange="applyFilter()"> methods</label>
  <label class="fb-chk"><input type="checkbox" data-kind="import"   checked onchange="applyFilter()"> libraries</label>
  <span class="fb-sep"></span>
  <span class="fb-quick" onclick="filterPreset('overview')">Overview</span>
  <span class="fb-quick" onclick="filterPreset('all')">All</span>
  <span class="fb-quick" onclick="filterPreset('code')">Code only</span>
</div>

<div id="main">
  <div id="graph-wrap">
    <div id="graph"></div>
    <div id="graph-hint">scroll = zoom · drag = pan · arrow keys = move · click node = inspect</div>
  </div>

  <div id="sidebar">
    <div id="search-wrap">
      <input id="search" type="text" placeholder="Search files, classes, functions…" autocomplete="off">
      <div id="search-results"></div>
    </div>

    <div id="chips">
      <span class="chip-btn entry" id="btn-entry" onclick="showChipList('entry')">⭐ Entry <b id="n-entry">0</b></span>
      <span class="chip-btn exit"  id="btn-exit"  onclick="showChipList('exit')">🏁 Exit <b id="n-exit">0</b></span>
      <span class="chip-btn sens"  id="btn-sens"  onclick="showChipList('sens')">🔴 Sensitive <b id="n-sens">0</b></span>
    </div>
    <div id="chip-list"></div>

    <div id="tabs">
      <div class="tab active" id="tab-details" onclick="switchTab('details')">Details</div>
      <div class="tab" id="tab-flow" onclick="switchTab('flow')">⚡ Flow</div>
      <div class="tab" id="tab-tree" onclick="switchTab('tree')">🗂 Structure</div>
    </div>

    <div id="main-scroll">
      <div class="tab-pane active" id="pane-details">
        <div id="info-content"><div class="no-summary">Click any node — or browse the 🗂 Structure tab — to inspect it.</div></div>
        <div id="conn-in-wrap" style="display:none">
          <div class="conn-title">⬅ Called / referenced by</div>
          <div id="conn-in"></div>
        </div>
        <div id="conn-out-wrap" style="display:none">
          <div class="conn-title">➡ Calls / uses</div>
          <div id="conn-out"></div>
        </div>
      </div>
      <div class="tab-pane" id="pane-flow">
        <div id="flow-context"></div>
        <div id="flow-content">
          <div class="flow-hint">Pick an ⭐ entry point (chips above) to walk the execution flow from entry to 🏁 exit.</div>
        </div>
      </div>
      <div class="tab-pane" id="pane-tree">
        <div id="tree-pane" class="tree"></div>
      </div>
    </div>

    <div id="legend">
      <div class="legend-grid">
        <div class="legend-row"><span>⭐</span> Entry point</div>
        <div class="legend-row"><span>🏁</span> Exit point</div>
        <div class="legend-row"><div class="legend-sq" style="background:#B07AA1"></div> Project / package</div>
        <div class="legend-row"><div class="legend-sq" style="background:#4E79A7"></div> File</div>
        <div class="legend-row"><div class="legend-dot" style="background:#F28E2B"></div> Class</div>
        <div class="legend-row"><div class="legend-dot" style="background:#59A14F"></div> Function</div>
        <div class="legend-row"><div class="legend-dot" style="background:#76B7B2"></div> Method</div>
        <div class="legend-row"><div class="legend-di" style="background:#E15759"></div> Library</div>
        <div class="legend-row"><div class="legend-dot" style="background:#FF2222"></div> Sensitive file</div>
        <div class="legend-row"><span style="color:#59A14F">━</span> calls · <span style="color:#555577">━</span> contains</div>
      </div>
    </div>
  </div>
</div>

__VIS_LIB__
<script>
const RAW = __GRAPH_JSON__;
const nodeMap = {};
RAW.nodes.forEach(n => { nodeMap[n.id] = n; });
const TRAVERSALS = RAW.traversals || {};
const ENTRY_SET = new Set(RAW.entry_points || []);
const EXIT_SET  = new Set(RAW.exit_points || []);
const kindColors = { project:'#B07AA1', package:'#9C755F', file:'#4E79A7', class:'#F28E2B', function:'#59A14F', method:'#76B7B2', import:'#E15759' };
const esc = s => (s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
function firstLine(n) {
  if (!n) return '';
  // prefer sections.what (summary is dropped from the embed on big graphs)
  let src = (n.sections && (n.sections.what || n.sections.WHAT)) || n.summary || '';
  if (!src) return '';
  let s = src.split('\n')[0].replace(/^WHAT:\s*/i, '').trim();
  if (!s) return '';
  return s.length > 95 ? s.slice(0, 95) + '…' : s;
}

// ── network ──
// Big graphs (many nodes) are a hairball; start in an "overview" that hides the
// most numerous leaf kinds (functions/methods/imports) and keeps folders/files/classes.
const KIND_OF = {}; RAW.nodes.forEach(n => { KIND_OF[n.id] = n.kind; });
const BIG_GRAPH = RAW.nodes.length > 300;
const ALL_KINDS = ['project','package','file','class','function','method','import'];
// Big graphs open in a clean "Overview" (folders/files/classes) so they don't
// render as a hairball AND so physics only stabilises the visible subset (hidden
// nodes are excluded from vis-network physics → fast load).
let visibleKinds = new Set(BIG_GRAPH ? ['project','package','file'] : ALL_KINDS);

function _visNode(n) {
  return {
    id: n.id,
    label: (n.is_entry_point ? '⭐ ' : '') + (n.is_exit_point ? '🏁 ' : '') + n.label,
    color: n.color, shape: n.shape, size: n.size || 14,
    font: { color: '#dde3f0', size: n.is_entry_point ? 13 : 11, face: 'sans-serif' },
    borderWidth: n.is_entry_point || n.is_exit_point ? 2 : 1,
  };
}
// Only VISIBLE nodes/edges go into the DataSets — physics + rendering then scale
// with the current filter, not the whole graph (keeps big graphs responsive).
function _shownIds() { return new Set(RAW.nodes.filter(n => visibleKinds.has(n.kind)).map(n => n.id)); }
let _shown = _shownIds();
const visNodes = new vis.DataSet(RAW.nodes.filter(n => _shown.has(n.id)).map(_visNode));
const visEdges = new vis.DataSet(RAW.edges
  .map((e, i) => ({ ...e, id: 'e' + i,
    dashes: e.relation === 'contains' ? [2, 4] : false, width: e.relation === 'calls' ? 2 : 1 }))
  .filter(e => _shown.has(e.from) && _shown.has(e.to)));
const network = new vis.Network(document.getElementById('graph'),
  { nodes: visNodes, edges: visEdges },
  {
    // improvedLayout runs an expensive O(n^3)-ish pre-layout that HANGS the page
    // on hundreds of nodes — disable it so large graphs open instantly.
    layout: { improvedLayout: false },
    physics: { stabilization: { iterations: BIG_GRAPH ? 80 : 200 },
               barnesHut: { gravitationalConstant: -12000, springLength: 140, avoidOverlap: 0.3 } },
    interaction: { tooltipDelay: 120, hideEdgesOnDrag: true, hover: true,
                   navigationButtons: false, keyboard: { enabled: true, bindToWindow: false },
                   zoomSpeed: 0.7 },
    edges: { smooth: BIG_GRAPH ? false : { type: 'continuous', roundness: 0.25 } },
  });
let physicsOn = true;
network.once('stabilizationIterationsDone', () => { setPhysics(false); network.fit({animation:{duration:400}}); });
// safety: if stabilization is slow, freeze + fit after 4s regardless so the page is usable
setTimeout(() => { try { setPhysics(false); network.fit({animation:{duration:300}}); } catch(e){} }, 4000);
// initial UI state: reflect the (possibly overview) filter chosen above
window.addEventListener('DOMContentLoaded', () => {
  _syncChecks();
  if (BIG_GRAPH) {
    document.getElementById('filter-bar').classList.add('open');
    document.getElementById('filter-btn').classList.add('on');
    const s = document.getElementById('stats');
    if (s) s.textContent = _shown.size + ' shown / ' + RAW.nodes.length + ' nodes · big graph — Overview (use ⚑ Filter)';
  }
});
function setPhysics(on) {
  physicsOn = on;
  network.setOptions({ physics: { enabled: on } });
  document.getElementById('physics-btn').classList.toggle('on', on);
}
function togglePhysics() { setPhysics(!physicsOn); }
function fitView() { network.fit({ animation: { duration: 400 } }); }
function zoomBy(f) { network.moveTo({ scale: network.getScale() * f, animation: { duration: 180 } }); }
function toggleLegend() {
  const l = document.getElementById('legend');
  const on = l.style.display === 'block';
  l.style.display = on ? 'none' : 'block';
  document.getElementById('legend-btn').classList.toggle('on', !on);
}

// ── node-type filters ──
function toggleFilterBar() {
  const b = document.getElementById('filter-bar');
  b.classList.toggle('open');
  document.getElementById('filter-btn').classList.toggle('on', b.classList.contains('open'));
}
function _syncChecks() {
  document.querySelectorAll('#filter-bar input[data-kind]').forEach(c => {
    c.checked = visibleKinds.has(c.dataset.kind);
  });
}
function applyFilter() {
  visibleKinds = new Set();
  document.querySelectorAll('#filter-bar input[data-kind]:checked')
    .forEach(c => visibleKinds.add(c.dataset.kind));
  _shown = _shownIds();
  // rebuild DataSets with only the visible subset (physics scales with the filter)
  visNodes.clear();
  visNodes.add(RAW.nodes.filter(n => _shown.has(n.id)).map(_visNode));
  visEdges.clear();
  visEdges.add(RAW.edges
    .map((e, i) => ({ ...e, id: 'e' + i,
      dashes: e.relation === 'contains' ? [2, 4] : false, width: e.relation === 'calls' ? 2 : 1 }))
    .filter(e => _shown.has(e.from) && _shown.has(e.to)));
  document.getElementById('stats').textContent =
    _shown.size + ' shown / ' + RAW.nodes.length + ' nodes · ' + visEdges.length + ' edges';
  setPhysics(true);
  setTimeout(() => setPhysics(false), 1500);   // brief re-settle, then freeze
}
function filterPreset(which) {
  if (which === 'all') visibleKinds = new Set(['project','package','file','class','function','method','import']);
  else if (which === 'overview') visibleKinds = new Set(['project','package','file','class']);
  else if (which === 'code') visibleKinds = new Set(['file','class','function','method']);
  _syncChecks(); applyFilter();
}

document.getElementById('stats').textContent =
  RAW.nodes.filter(n=>!['project','package'].includes(n.kind)).length + ' nodes · ' +
  RAW.edges.length + ' edges · ' + (RAW.entry_points||[]).length + ' entry · ' +
  (RAW.exit_points||[]).length + ' exit · ' + (RAW.sensitive_files||[]).length + ' sensitive';

// ── chips (entry / exit / sensitive) ──
document.getElementById('n-entry').textContent = (RAW.entry_points||[]).length;
document.getElementById('n-exit').textContent  = (RAW.exit_points||[]).length;
document.getElementById('n-sens').textContent  = (RAW.sensitive_files||[]).length;
let openChipList = null;
function showChipList(which) {
  const box = document.getElementById('chip-list');
  ['entry','exit','sens'].forEach(w => document.getElementById('btn-'+w).classList.remove('on'));
  if (openChipList === which) { openChipList = null; box.style.display = 'none'; return; }
  openChipList = which;
  document.getElementById('btn-'+which).classList.add('on');
  const ids = which === 'entry' ? (RAW.entry_points||[]) : which === 'exit' ? (RAW.exit_points||[]) : (RAW.sensitive_files||[]);
  const icon = which === 'entry' ? '⭐' : which === 'exit' ? '🏁' : '🔴';
  box.innerHTML = ids.length ? ids.map(id => {
    const n = nodeMap[id]; if (!n) return '';
    return `<span class="mini-chip" onclick="focusNode('${id}', ${which==='entry'})">${icon} ${esc(n.label)}</span>`;
  }).join('') : '<span style="color:var(--faint);font-size:11px">None detected</span>';
  box.style.display = 'block';
}

// ── tabs ──
function switchTab(name) {
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
  document.getElementById('tab-' + name).classList.add('active');
  document.getElementById('pane-' + name).classList.add('active');
}

// ── summary parsing ──
const SECTION_KEYS = ['WHAT','WHY','IMPACT','VULNERABILITIES','EXTEND','DECAY'];
const SECTION_ICONS = { WHAT:'📌', WHY:'🎯', IMPACT:'⚡', EXTEND:'🔧', DECAY:'⏳', VULNERABILITIES:'🔴' };
function parseSummary(text) {
  if (!text) return null;
  const sections = {}; let cur = null;
  for (const line of text.split('\n')) {
    const t = line.trim();
    const m = t.match(/^(WHAT|WHY|IMPACT|EXTEND|DECAY|VULNERABILITIES):\s*(.*)/i);
    if (m) { cur = m[1].toUpperCase(); sections[cur] = m[2] ? [m[2]] : []; }
    else if (cur && t) sections[cur].push(t);
  }
  return Object.keys(sections).length ? sections : null;
}

// ── details ──
let currentNodeId = null, currentEntryId = null;
function renderDetails(n) {
  const kc = kindColors[n.kind] || '#888';
  let html = '<div class="kind-row">';
  html += `<span class="kind-badge" style="background:${kc}22;color:${kc};border:1px solid ${kc}">${n.kind}</span>`;
  if (n.is_entry_point) html += `<span class="pt-badge pt-entry">⭐ entry · ${esc(n.entry_point_type||'')}</span>`;
  if (n.is_exit_point)  html += `<span class="pt-badge pt-exit">🏁 exit</span>`;
  if (n.impact_pct > 0 && !['project','package','import'].includes(n.kind))
    html += `<span class="impact-badge">⚡ ~${n.impact_pct}% of code depends on this</span>`;
  html += '</div>';
  if (n.start_here && nodeMap[n.start_here.id])
    html += `<div class="start-here" onclick="focusNode('${n.start_here.id}', true)">▶ Start traversing here: ⭐ ${esc(n.start_here.label)}</div>`;
  html += `<div class="meta-row"><b>Name:</b> ${esc(n.label)}</div>`;
  if (n.file) html += `<div class="meta-row"><b>File:</b> ${esc(n.file)}${n.line ? '&nbsp;:' + n.line : ''}</div>`;

  if (n.is_sensitive && n.sensitive_meta && n.sensitive_meta.findings) {
    html += `<div class="sensitive-block"><div class="sensitive-title">🔴 Sensitive — handle with care</div>`;
    n.sensitive_meta.findings.forEach(f => {
      html += `<div class="finding-row"><span class="finding-cat">${esc(f.description)}</span><span class="finding-line">${f.line ? 'line ' + f.line : ''}</span></div>`;
    });
    html += '</div>';
  }

  if (n.kind === 'import' && n.lib_meta && (n.lib_meta.registry || n.lib_meta.osv_vuln_count !== undefined)) {
    const m = n.lib_meta;
    html += `<div class="libintel"><div class="libintel-title">📡 Live library intel <span class="exp-tag">experimental</span></div>`;
    if (m.latest_version) html += `<div class="li-row"><span>Latest version (${esc(m.registry||m.ecosystem||'')})</span><b>${esc(m.latest_version)}</b></div>`;
    if (m.latest_released) html += `<div class="li-row"><span>Latest release</span><b>${esc(m.latest_released)}</b></div>`;
    if (m.age_years !== undefined) html += `<div class="li-row"><span>Library age</span><b>${m.age_years} years (since ${esc(m.first_released||'?')})</b></div>`;
    if (m.osv_vuln_count !== undefined) html += `<div class="li-row"><span>Known vulnerabilities (OSV.dev)</span><b>${m.osv_vuln_count}</b></div>`;
    (m.osv_vulns || []).slice(0, 5).forEach(v => {
      html += `<div class="li-vuln"><b>${esc(v.id)}</b> — ${esc(v.summary)}<br>${v.fixed_in ? `<span class="li-fixed">✓ fixed in ${esc(v.fixed_in)} — upgrade to resolve</span>` : '<span style="color:#c77">no fixed version published</span>'}</div>`;
    });
    html += '</div>';
  }
  const secsField = n.sections && Object.keys(n.sections).length
    ? Object.fromEntries(Object.entries(n.sections).map(([k, v]) => [k.toUpperCase(), [v]]))
    : null;
  if (secsField || n.summary) {
    const secs = secsField || parseSummary(n.summary);
    if (secs) {
      SECTION_KEYS.forEach(k => {
        if (secs[k] && secs[k].length)
          html += `<div class="section s-${k.toLowerCase()}"><div class="section-label">${SECTION_ICONS[k]} ${k}</div><div class="section-body">${esc(secs[k].join(' '))}</div></div>`;
      });
    } else {
      html += `<div class="section s-plain"><div class="section-body">${esc(n.summary)}</div></div>`;
    }
  } else if (n.kind !== 'project' && n.kind !== 'package') {
    html += '<div class="no-summary">No summary yet — run an enriched scan or the AI-mode skill.</div>';
  }
  document.getElementById('info-content').innerHTML = html;

  renderConns('in',  n.incoming || []);
  renderConns('out', n.outgoing || []);
}
function renderConns(dir, items) {
  const wrap = document.getElementById('conn-' + dir + '-wrap');
  const box  = document.getElementById('conn-' + dir);
  const list = items.filter(x => nodeMap[x.id]);
  if (!list.length) { wrap.style.display = 'none'; return; }
  box.innerHTML = list.map(x => {
    const kc = kindColors[(nodeMap[x.id]||{}).kind] || '#888';
    return `<div class="conn-item" onclick="focusNode('${x.id}', false)">
      <div class="conn-head">
        <span class="conn-arrow">${dir === 'in' ? '⬅' : '➡'}</span>
        <span class="conn-label">${esc(x.label)}</span>
        <span class="conn-rel" style="background:${kc}22;color:${kc};border:1px solid ${kc}">${x.relation}</span>
      </div>
      <div class="conn-reason">${esc(x.reason || '')}</div>
      ${firstLine(nodeMap[x.id]) ? `<div class="conn-sum">${esc(firstLine(nodeMap[x.id]))}</div>` : ''}
    </div>`;
  }).join('');
  wrap.style.display = 'block';
}

// ── flow ──
function renderFlow(nodeId, entryId) {
  const ctxEl = document.getElementById('flow-context');
  const flowEl = document.getElementById('flow-content');
  if (entryId && TRAVERSALS[entryId]) {
    currentEntryId = entryId;
    const ep = nodeMap[entryId];
    ctxEl.style.display = 'flex';
    ctxEl.innerHTML = `<span style="color:var(--faint);text-transform:uppercase;font-size:10px">Flow from</span>
      <span style="color:var(--gold)">⭐ ${esc(ep ? ep.label : entryId)}</span>`;
    renderFlowPath(TRAVERSALS[entryId], nodeId, flowEl);
    return;
  }
  if (nodeId) {
    if (ENTRY_SET.has(nodeId) && TRAVERSALS[nodeId]) return renderFlow(nodeId, nodeId);
    if (currentEntryId && (TRAVERSALS[currentEntryId]||[]).includes(nodeId)) return renderFlow(nodeId, currentEntryId);
    const from = Object.entries(TRAVERSALS).filter(([, p]) => p.includes(nodeId)).map(([e]) => e);
    ctxEl.style.display = 'none';
    flowEl.innerHTML = from.length
      ? `<div class="flow-hint" style="padding:8px">Reachable from:</div>` +
        from.slice(0, 10).map(eid => `<span class="flow-ep-btn" onclick="renderFlow('${nodeId}','${eid}');switchTab('flow')">⭐ ${esc((nodeMap[eid]||{}).label || eid)}</span>`).join('')
      : '<div class="flow-hint">No entry point reaches this node — likely a standalone utility or a library.</div>';
    return;
  }
  ctxEl.style.display = 'none';
  flowEl.innerHTML = '<div class="flow-hint">Pick an ⭐ entry point (chips above) to walk the execution flow from entry to 🏁 exit.</div>';
}
function renderFlowPath(path, activeId, el) {
  const steps = path.slice(0, 50);
  let html = '';
  steps.forEach((nid, i) => {
    const n = nodeMap[nid]; if (!n) return;
    const kc = kindColors[n.kind] || '#888';
    if (i > 0) html += '<div class="flow-connector"></div>';
    html += `<div class="flow-step${nid === activeId ? ' flow-active' : ''}${i === 0 ? ' f-entry' : ''}${EXIT_SET.has(nid) ? ' f-exit' : ''}"
                 onclick="focusNode('${nid}', false); switchTab('details')">
      <div class="flow-num">${i + 1}</div>
      <div style="flex:1;min-width:0">
        <div class="flow-label">${esc(n.label)}</div>
        <div class="flow-meta">
          <span class="flow-kind" style="color:${kc}">${n.kind}</span>
          ${i === 0 ? '<span class="flow-badge pt-entry">entry</span>' : ''}
          ${EXIT_SET.has(nid) ? '<span class="flow-badge pt-exit">🏁 exit</span>' : ''}
          ${n.file ? '<span class="flow-file">' + esc(n.file) + '</span>' : ''}
        </div>
      </div>
    </div>`;
  });
  if (path.length > 50) html += `<div class="flow-more">+${path.length - 50} more nodes in path</div>`;
  el.innerHTML = html;
}

// ── structure tree ──
function buildTree() {
  const kids = {};
  RAW.edges.forEach(e => {
    if (e.relation !== 'contains') return;
    (kids[e.from] = kids[e.from] || []).push(e.to);
  });
  const icons = { project:'🏠', package:'📁', file:'📄', class:'🏛', function:'ƒ', method:'·', import:'📚' };
  const order = { package:0, file:1, class:2, function:3, method:4 };
  function renderNode(id) {
    const n = nodeMap[id]; if (!n) return '';
    const children = (kids[id] || []).filter(c => nodeMap[c] && nodeMap[c].kind !== 'import');
    children.sort((a, b) => (order[nodeMap[a].kind] ?? 9) - (order[nodeMap[b].kind] ?? 9) || nodeMap[a].label.localeCompare(nodeMap[b].label));
    const openDefault = n.kind === 'project';
    const flags = (n.is_entry_point ? ' ⭐' : '') + (n.is_exit_point ? ' 🏁' : '') + (n.is_sensitive ? ' 🔴' : '');
    const caret = children.length ? `<span class="tree-caret${openDefault ? ' open' : ''}">▶</span>` : '<span class="tree-caret"></span>';
    let html = `<li><div class="tree-row${['function','method'].includes(n.kind) ? ' dim-lbl' : ''}" data-id="${id}">
        ${caret}<span class="tree-icon" style="color:${kindColors[n.kind]||'#888'}">${icons[n.kind]||'•'}</span>
        <span class="tree-label" title="${esc(firstLine(n))}">${esc(n.label)}${flags}</span>
        ${children.length ? `<span class="tree-count">${children.length}</span>` : ''}
      </div>`;
    if (children.length) html += `<ul class="tree-kids${openDefault ? ' open' : ''}">${children.map(renderNode).join('')}</ul>`;
    return html + '</li>';
  }
  document.getElementById('tree-pane').innerHTML = `<ul>${renderNode('__project__')}</ul>`;
  document.getElementById('tree-pane').addEventListener('click', ev => {
    const row = ev.target.closest('.tree-row'); if (!row) return;
    const caret = row.querySelector('.tree-caret');
    const kidsEl = row.parentElement.querySelector(':scope > .tree-kids');
    if (kidsEl) { kidsEl.classList.toggle('open'); caret.classList.toggle('open'); }
    focusNode(row.dataset.id, false);
  });
}
buildTree();

// ── focus ──
function focusNode(id, resetEntry) {
  if (!nodeMap[id]) return;
  currentNodeId = id;
  if (resetEntry) currentEntryId = ENTRY_SET.has(id) ? id : null;
  network.selectNodes([id]);
  network.focus(id, { scale: Math.max(network.getScale(), 0.9), animation: { duration: 350 } });
  renderDetails(nodeMap[id]);
  renderFlow(id, ENTRY_SET.has(id) ? id : (currentEntryId || null));
  if (resetEntry && ENTRY_SET.has(id)) switchTab('flow'); else switchTab('details');
}
network.on('click', p => { if (p.nodes.length) focusNode(p.nodes[0], false); });

// ── search ──
const searchEl = document.getElementById('search');
const resultsEl = document.getElementById('search-results');
searchEl.addEventListener('input', () => {
  const q = searchEl.value.toLowerCase().trim();
  resultsEl.innerHTML = '';
  if (!q) { resultsEl.style.display = 'none'; return; }
  const matches = RAW.nodes.filter(n => n.label.toLowerCase().includes(q) || (n.file||'').toLowerCase().includes(q)).slice(0, 30);
  if (!matches.length) { resultsEl.style.display = 'none'; return; }
  resultsEl.style.display = 'block';
  matches.forEach(n => {
    const div = document.createElement('div');
    div.className = 'search-item';
    const kc = kindColors[n.kind] || '#888';
    div.innerHTML = `<span style="color:${kc};font-size:10px;text-transform:uppercase;margin-right:6px">${n.kind}</span>${esc(n.label)}<span style="color:var(--faint);font-size:10px;margin-left:6px">${esc(n.file||'')}</span>`;
    div.onclick = () => { focusNode(n.id, false); resultsEl.style.display = 'none'; searchEl.value = ''; };
    resultsEl.appendChild(div);
  });
});
document.addEventListener('click', e => { if (!e.target.closest('#search-wrap')) resultsEl.style.display = 'none'; });
</script>
</body>
</html>
"""


def _safe_embed_json(graph: dict) -> str:
    """Serialise graph JSON for embedding inside a <script> tag.

    Summaries can legitimately contain </script, <, >, & or the JS line separators
    U+2028/U+2029 -- any of which would terminate the script tag early (blank graph)
    or break the JS string literal. Escaping them to \\uXXXX keeps the JSON parsing
    identical while making it impossible to break out of the tag.
    """
    s = json.dumps(graph, ensure_ascii=False)
    s = s.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    s = s.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return s


_PKG_COLOR = "#9C755F"
_PROJ_COLOR = "#B07AA1"


def _ensure_hierarchy(graph: dict, title: str) -> dict:
    """Guarantee project + folder (package) nodes with labels exist, synthesizing
    them from file paths when a graph.json (e.g. from an older scan) lacks them.
    Makes render-html show folder labels on any graph. Non-destructive."""
    nodes = graph.get("nodes", [])
    # Normalize Windows backslash paths to forward slashes (older Windows scans)
    for n in nodes:
        if n.get("file") and "\\" in n["file"]:
            n["file"] = n["file"].replace("\\", "/")
        if n.get("label") and "\\" in n["label"]:
            n["label"] = n["label"].replace("\\", "/")
    kinds = {n.get("kind") for n in nodes}
    if "package" in kinds:          # already has folders — nothing to do
        return graph
    ids = {n["id"] for n in nodes}
    files = [n for n in nodes if n.get("kind") == "file" and "/" in (n.get("file") or "")]
    if not files:
        return graph                # flat project, no folders to make

    new_nodes, new_edges = [], []
    root_id = "__project__"
    if root_id not in ids:
        new_nodes.append({"id": root_id, "label": title, "kind": "project", "file": "",
                          "line": 0, "summary": "", "sections": {}, "color": _PROJ_COLOR,
                          "shape": "hexagon", "size": 30, "is_entry_point": False,
                          "is_exit_point": False, "is_sensitive": False})
        ids.add(root_id)
    seen = set()
    for fn in files:
        parts = fn["file"].split("/")
        parent = root_id
        for depth in range(len(parts) - 1):
            pkg_path = "/".join(parts[:depth + 1])
            pkg_id = "__pkg__" + pkg_path.replace("/", "_").replace(".", "_").lower()
            if pkg_id not in seen and pkg_id not in ids:
                seen.add(pkg_id)
                new_nodes.append({"id": pkg_id, "label": parts[depth] + "/", "kind": "package",
                                  "file": pkg_path, "line": 0, "summary": "", "sections": {},
                                  "color": _PKG_COLOR, "shape": "hexagon", "size": 22,
                                  "is_entry_point": False, "is_exit_point": False,
                                  "is_sensitive": False})
            new_edges.append({"from": parent, "to": pkg_id, "relation": "contains",
                              "arrows": "to", "title": "contains"})
            parent = pkg_id
        new_edges.append({"from": parent, "to": fn["id"], "relation": "contains",
                          "arrows": "to", "title": "contains"})

    # de-dup contains edges we just added
    existing = {(e.get("from"), e.get("to"), e.get("relation")) for e in graph.get("edges", [])}
    graph["nodes"] = nodes + new_nodes
    graph["edges"] = graph.get("edges", []) + [
        e for e in new_edges if (e["from"], e["to"], e["relation"]) not in existing]
    return graph


def _vis_lib_tag() -> str:
    """Inline the bundled vis-network library so graph.html is fully self-contained
    — works offline and behind corporate proxies (file:// with no CDN access).
    Falls back to the CDN only if the bundled asset is missing."""
    import sys
    candidates = [Path(__file__).with_name("vis-network.min.js")]
    meipass = getattr(sys, "_MEIPASS", None)   # PyInstaller onefile extract dir
    if meipass:
        candidates.append(Path(meipass) / "jarvis_graphify" / "vis-network.min.js")
        candidates.append(Path(meipass) / "vis-network.min.js")
    lib = next((c for c in candidates if c.exists()), candidates[0])
    try:
        js = lib.read_text(encoding="utf-8")
        # guard: the library text can't contain a raw </script>; UMD builds don't,
        # but escape defensively so it never terminates the tag early.
        js = js.replace("</script", "<\\/script")
        return "<script>\n" + js + "\n</script>"
    except Exception:
        return ('<script src="https://unpkg.com/vis-network/standalone/umd/'
                'vis-network.min.js"></script>')


def _dedup_all(graph: dict) -> None:
    """Clean repeated summary text on every node (fixes existing graph.json via
    render-html; fresh scans are already deduped in build_graph)."""
    try:
        from .graph_builder import dedup_node
        for n in graph.get("nodes", []):
            dedup_node(n)
    except Exception:
        pass


def _slim_for_embed(graph: dict) -> dict:
    """Shrink the JSON embedded in graph.html WITHOUT losing anything shown when a
    node is opened — the details panel reads this embedded data (a file:// page
    cannot fetch graph.json on click), so the full sections MUST stay.

    The only removal is the `summary` field, which is a byte-for-byte duplicate of
    `sections` that the HTML never reads — ~half the payload, zero detail lost.
    Connection lists are capped to 60 entries (a node with hundreds of callers is
    noise in the sidebar; the graph edges still show every link).
    Only applies to large graphs where size actually hurts."""
    nodes = graph.get("nodes", [])
    if len(nodes) <= 250:
        return graph                     # small graph — embed everything as-is

    slim = []
    for n in nodes:
        m = dict(n)
        if isinstance(m.get("sections"), dict) and m["sections"]:
            m.pop("summary", None)                 # redundant duplicate of sections
        if isinstance(m.get("incoming"), list) and len(m["incoming"]) > 60:
            m["incoming"] = m["incoming"][:60]
        if isinstance(m.get("outgoing"), list) and len(m["outgoing"]) > 60:
            m["outgoing"] = m["outgoing"][:60]
        slim.append(m)
    return {**graph, "nodes": slim}


def write_graph_html(graph: dict, out_dir: Path, title: str = "Code Graph") -> Path:
    _dedup_all(graph)
    graph = _ensure_hierarchy(graph, title)
    embed = _slim_for_embed(graph)
    html = (_HTML
            .replace("__TITLE__", title)
            .replace("__VIS_LIB__", _vis_lib_tag())
            .replace("__GRAPH_JSON__", _safe_embed_json(embed)))
    out = out_dir / "graph.html"
    out.write_text(html, encoding="utf-8")
    return out


# ── Understanding markdown ─────────────────────────────────────────────────

_SECTION_ICONS = {
    "WHAT": "📌", "WHY": "🎯", "IMPACT": "⚡",
    "VULNERABILITIES": "🔴", "EXTEND": "🔧", "DECAY": "⏳",
}
_SECTION_KEYS = list(_SECTION_ICONS)

_SYNTH = ("__pkg__", "__project__")   # synthetic hierarchy nodes


def _parse_summary_sections(text: str) -> dict[str, str]:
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


def _summary_md(n: dict) -> list[str]:
    lines: list[str] = []
    secs_field = {k.upper(): v for k, v in (n.get("sections") or {}).items()}
    if secs_field:
        for key in _SECTION_KEYS:
            if key in secs_field:
                lines.append(f"**{_SECTION_ICONS[key]} {key}:** {secs_field[key]}")
        return lines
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
    return lines


def _connections_md(n: dict, limit: int = 12) -> list[str]:
    """Called-by / calls lists with the reason for every connection."""
    lines: list[str] = []
    inc = [x for x in n.get("incoming", []) if not x["id"].startswith(_SYNTH)]
    out = [x for x in n.get("outgoing", []) if not x["id"].startswith(_SYNTH)]
    if inc:
        lines.append("**⬅ Called / referenced by:**")
        for x in inc[:limit]:
            lines.append(f"- `{x['label']}` *(via {x['relation']})* — {x['reason']}")
        if len(inc) > limit:
            lines.append(f"- *…+{len(inc) - limit} more*")
    if out:
        lines.append("**➡ Calls / uses:**")
        for x in out[:limit]:
            lines.append(f"- `{x['label']}` *(via {x['relation']})* — {x['reason']}")
        if len(out) > limit:
            lines.append(f"- *…+{len(out) - limit} more*")
    return lines


def _node_block_md(n: dict, heading: str = "###") -> list[str]:
    flags = ""
    if n.get("is_entry_point"):
        flags += " ⭐`entry`"
    if n.get("is_exit_point"):
        flags += " 🏁`exit`"
    if n.get("is_sensitive"):
        flags += " 🔴`sensitive`"
    loc = f" — `{n['file']}:{n.get('line', 0)}`" if n.get("file") else ""
    lines = [f"{heading} `{n['label']}`{flags}{loc}", ""]
    if n.get("impact_pct", 0) > 0 and n.get("kind") not in ("project", "package", "import"):
        lines.append(f"**⚡ Structural impact:** ~{n['impact_pct']}% of code entities depend on this node.")
    lines += _summary_md(n)
    if n.get("kind") == "import" and n.get("lib_meta"):
        m = n["lib_meta"]
        if m.get("latest_version") or m.get("osv_vuln_count") is not None:
            lines.append("")
            lines.append("**📡 Live library intel** *(experimental — fetched from "
                         f"{m.get('registry', m.get('ecosystem', 'registry'))} + OSV.dev)*:")
            if m.get("latest_version"):
                lines.append(f"- Latest version: **{m['latest_version']}**"
                             + (f" (released {m['latest_released']})" if m.get("latest_released") else ""))
            if m.get("age_years") is not None:
                lines.append(f"- Library age: **{m['age_years']} years** (first release {m.get('first_released','?')})")
            if m.get("osv_vuln_count") is not None:
                lines.append(f"- Known vulnerabilities (OSV.dev): **{m['osv_vuln_count']}**")
            for v in (m.get("osv_vulns") or [])[:5]:
                fix = (f" — ✓ **fixed in {v['fixed_in']}**, upgrade to resolve"
                       if v.get("fixed_in") else " — ⚠ no fixed version published")
                lines.append(f"  - `{v['id']}`: {v['summary']}{fix}")
    conns = _connections_md(n)
    if conns:
        lines.append("")
        lines += conns
    lines.append("")
    return lines


def _project_tree_md(nodes: list[dict]) -> list[str]:
    """ASCII tree of the real project layout: packages → files → entity counts."""
    files = [n for n in nodes if n["kind"] == "file"]
    entity_count: dict[str, int] = defaultdict(int)
    for n in nodes:
        if n["kind"] in ("class", "function", "method"):
            entity_count[n["file"]] += 1

    tree: dict = {}
    for f in sorted(files, key=lambda x: x["file"]):
        parts = f["file"].split("/")
        cur = tree
        for p in parts[:-1]:
            cur = cur.setdefault(p + "/", {})
        cur[parts[-1]] = f

    lines: list[str] = ["```"]

    def _walk(subtree: dict, prefix: str):
        entries = sorted(subtree.items(), key=lambda kv: (not kv[0].endswith("/"), kv[0]))
        for i, (name, val) in enumerate(entries):
            last = i == len(entries) - 1
            branch = "└── " if last else "├── "
            if isinstance(val, dict) and not val.get("id"):
                lines.append(f"{prefix}{branch}📁 {name}")
                _walk(val, prefix + ("    " if last else "│   "))
            else:
                n = val
                marks = ""
                if n.get("is_entry_point"):
                    marks += " ⭐"
                if n.get("is_sensitive"):
                    marks += " 🔴"
                cnt = entity_count.get(n["file"], 0)
                cnt_s = f"  ({cnt} entities)" if cnt else ""
                lines.append(f"{prefix}{branch}📄 {name}{marks}{cnt_s}")

    _walk(tree, "")
    lines.append("```")
    return lines


def write_graph_understanding(graph: dict, out_dir: Path, project_path: str = ".") -> Path:
    _dedup_all(graph)
    nodes = graph["nodes"]
    edges = graph["edges"]
    entry_points = graph.get("entry_points", [])
    exit_points = graph.get("exit_points", [])
    traversals = graph.get("traversals", {})
    node_map = {n["id"]: n for n in nodes}
    real_nodes = [n for n in nodes if not n["id"].startswith(_SYNTH)]
    scan_meta = graph.get("scan_meta", {})

    lines: list[str] = [
        f"# Graph Understanding — `{project_path}`",
        "",
        f"**{len(real_nodes)} nodes** · **{len(edges)} edges** · "
        f"**{len(entry_points)} entry points** · **{len(exit_points)} exit points**"
        + (f" · version `{scan_meta['version_tag']}`" if scan_meta.get("version_tag") else ""),
        "",
        "> Structured for AI agents and humans: project tree first, then entry→exit",
        "> execution flows, then every entity per module with its summary and its",
        "> connections (who calls it and what it calls — with reasons).",
        "",
    ]

    # ── Where to start reading ───────────────────────────────────────────
    proj = next((n for n in nodes if n.get("kind") == "project"), None)
    if proj and proj.get("start_here"):
        sh = proj["start_here"]
        lines += [f"**▶ Start traversing the code at:** ⭐ `{sh['label']}` (`{sh.get('file','')}`)", ""]

    # ── Project structure ────────────────────────────────────────────────
    lines += ["---", "", "## 🗂 Project Structure", ""]
    lines += _project_tree_md(real_nodes)
    lines.append("")

    # ── Entry → exit ─────────────────────────────────────────────────────
    lines += ["---", "", "## ⭐ Entry Points → 🏁 Exit Points", "",
              "Execution enters the project at the entry points and terminates at the "
              "exit points (reachable code with no further internal calls).", ""]
    if entry_points:
        lines.append("**Entry points (where execution starts):**")
        for eid in entry_points:
            ep = node_map.get(eid)
            if ep:
                lines.append(f"- ⭐ `{ep['label']}` [{ep.get('entry_point_type','')}] — `{ep['file']}:{ep.get('line',0)}`")
    else:
        lines.append("*No entry points detected.*")
    lines.append("")
    if exit_points:
        lines.append("**Exit points (where execution terminates):**")
        for xid in exit_points:
            xn = node_map.get(xid)
            if xn:
                lines.append(f"- 🏁 `{xn['label']}` — `{xn['file']}:{xn.get('line',0)}`")
    else:
        lines.append("*No exit points detected.*")
    lines.append("")

    for eid in entry_points:
        ep = node_map.get(eid)
        if not ep:
            continue
        lines.append(f"### Flow from ⭐ `{ep['label']}`")
        path = traversals.get(eid, [])
        if path:
            steps = []
            for nid in path[:30]:
                n = node_map.get(nid)
                if not n:
                    continue
                mark = "🏁 " if nid in exit_points else ""
                steps.append(f"`{mark}{n['label']}`")
            lines.append(" → ".join(steps))
            if len(path) > 30:
                lines.append(f"*…+{len(path) - 30} more nodes*")
        else:
            lines.append("*No outgoing flow recorded.*")
        lines.append("")

    # ── Sensitive files ──────────────────────────────────────────────────
    sensitive_nodes = [n for n in real_nodes if n.get("is_sensitive")]
    if sensitive_nodes:
        lines += ["---", "", "## 🔴 Sensitive Files", "",
                  "> ⚠ These files contain (or by nature hold) credentials, PII, or secrets. "
                  "Never log, commit, or expose their values.", ""]
        for n in sensitive_nodes:
            lines.append(f"### 🔴 `{n['label']}` — {n.get('sensitive_meta', {}).get('worst_severity', 'high').upper()}")
            for f in n.get("sensitive_meta", {}).get("findings", []):
                loc = f" (line {f['line']})" if f.get("line") else ""
                lines.append(f"- **{f['category']}**{loc}: {f['description']}")
            lines.append("")
    else:
        lines += ["---", "", "## ✅ Sensitive Files", "",
                  "No hardcoded credentials, PII, or secrets detected.", ""]

    # ── Modules: package-wise, mirroring the project layout ─────────────
    lines += ["---", "", "## 📦 Modules (package-wise, mirrors the project layout)", ""]
    files = [n for n in real_nodes if n["kind"] == "file"]
    by_dir: dict[str, list[dict]] = defaultdict(list)
    for f in files:
        d = "/".join(f["file"].split("/")[:-1]) or "(project root)"
        by_dir[d].append(f)

    entities_by_file: dict[str, list[dict]] = defaultdict(list)
    for n in real_nodes:
        if n["kind"] in ("class", "function", "method"):
            entities_by_file[n["file"]].append(n)

    pkg_by_path = {n.get("file", ""): n for n in nodes if n.get("kind") == "package"}
    for d in sorted(by_dir):
        lines.append(f"### 📁 `{d}/`" if d != "(project root)" else "### 📁 project root")
        pkg = pkg_by_path.get(d)
        if pkg and pkg.get("summary"):
            lines.append(f"*{pkg['summary'].splitlines()[0]}*")
        lines.append("")
        for f in sorted(by_dir[d], key=lambda x: x["file"]):
            lines += _node_block_md(f, heading="####")
            ents = sorted(entities_by_file.get(f["file"], []),
                          key=lambda x: (x.get("line", 0), x["label"]))
            for e in ents:
                lines += _node_block_md(e, heading="#####")

    # ── Libraries ────────────────────────────────────────────────────────
    imports = [n for n in real_nodes if n["kind"] == "import"]
    if imports:
        lines += ["---", "", "## 📚 Libraries & Dependencies", ""]
        for n in sorted(imports, key=lambda x: x["label"]):
            lines += _node_block_md(n, heading="###")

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
