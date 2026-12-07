"""Self-contained interactive dashboard (one HTML file, Plotly embedded, works offline and on GitHub Pages).

Data is embedded as JSON; names are never included (IDs + role only).
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import plotly

from .catalogue import rule_catalogue, scenario_summary
from .common import BANK, CREDIT, NOTICE, PROJECT, SEQ_BLUE, SERIES, SERIES_DARK, TIER_COLOR, TIER_TEXT, Inputs, counted_once, scenario_family
from .controls import PROGRAMME, controls_table


def _records(df: pd.DataFrame, cols=None) -> list[dict]:
    if df is None or df.empty:
        return []
    d = df[[c for c in (cols or df.columns) if c in df.columns]].copy()
    for c in d.columns:
        if pd.api.types.is_float_dtype(d[c]):
            d[c] = d[c].round(3)
    return json.loads(d.to_json(orient="records", date_format="iso"))


def payload(inp: Inputs, thresholds: dict) -> dict:
    f = inp.findings.copy()
    f["family"] = f.scenario_id.map(scenario_family)
    f.loc[f.category == "Linker", "family"] = "Collusion linker"
    internal = f.category.isin(["Internal", "Linker"])
    f["counted"] = pd.concat([counted_once(f[internal]), counted_once(f[~internal])]).reindex(f.index).fillna(False)
    reg = inp.register.copy()
    fam = f.groupby(["entity_type", "entity_id"]).family.agg(lambda s: sorted(set(s)))
    reg["families"] = [fam.get((t, e), []) for t, e in zip(reg.entity_type, reg.entity_id)]
    ag = f.groupby(["entity_type", "entity_id"]).agent_id.agg(lambda s: sorted(set(s)))
    reg["agent_ids"] = [ag.get((t, e), []) for t, e in zip(reg.entity_type, reg.entity_id)]
    v = inp.validation
    return dict(
        meta=dict(project=PROJECT, bank=BANK, credit=CREDIT, notice=NOTICE),
        kpi=inp.kpi,
        register=_records(reg),
        findings=_records(f, ["finding_id", "agent_id", "family", "category", "entity_type", "entity_id", "rule_id",
                              "rule_name", "scenario_id", "scenario_name", "severity", "reason", "evidence",
                              "evidence_count", "event_time", "amount", "counted"]),
        scenarios=_records(scenario_summary(inp.findings, v)),
        controls=_records(controls_table()),
        programme=[dict(area=a, measure=b, reference=c) for a, b, c in PROGRAMME],
        rules=_records(rule_catalogue(thresholds)),
        agents=inp.summary.get("agents", []),
        validation=None if not v else dict(summary=v["summary"], by_scenario=_records(v["by_scenario"])),
        validation_note=inp.validation_note,
        memory=None if not inp.memory else dict(
            summary=inp.memory["summary"], runs=_records(inp.memory["runs"]),
            decisions=_records(inp.memory["decisions"]), feedback=_records(inp.memory["feedback"])),
        style=dict(tier=TIER_COLOR, tier_text=TIER_TEXT, series=SERIES, series_dark=SERIES_DARK, seq=SEQ_BLUE),
    )


def build_dashboard(inp: Inputs, thresholds: dict, path: Path) -> Path:
    data = json.dumps(payload(inp, thresholds), default=str).replace("</", "<\\/")
    html = (TEMPLATE.replace("__TITLE__", f"{PROJECT}: {BANK}")
            .replace("__PLOTLY__", plotly.offline.get_plotlyjs())
            .replace("__DATA__", data))
    path.write_text(html, encoding="utf-8")
    return path


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
:root{color-scheme:light;--page:#f9f9f9;--surface:#ffffff;--ink:#191919;--ink2:#666666;--grid:#e7e7e7;--axis:#c2c2c2;
--border:rgba(11,11,11,.10);--accent:#1F3A5F;--s1:#257de0;--s2:#f47230;--wash:rgba(37,125,224,.08);--notice:#eef5f7;--notice-ink:#1f5f6b}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])){color-scheme:dark;--page:#0b0b0b;--surface:#191919;--ink:#efefef;
--ink2:#9c9c9c;--grid:#303030;--axis:#474747;--border:rgba(255,255,255,.10);--accent:#84b9f3;--s1:#338ced;--s2:#e76624;
--wash:rgba(51,140,237,.14);--notice:#13262b;--notice-ink:#9fd3dc}}
:root[data-theme="dark"]{color-scheme:dark;--page:#0b0b0b;--surface:#191919;--ink:#efefef;--ink2:#9c9c9c;--grid:#303030;
--axis:#474747;--border:rgba(255,255,255,.10);--accent:#84b9f3;--s1:#338ced;--s2:#e76624;--wash:rgba(51,140,237,.14);
--notice:#13262b;--notice-ink:#9fd3dc}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
header{background:var(--surface);border-bottom:1px solid var(--border);padding:18px 28px 0}
.top{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap}
h1{font-size:20px;margin:0;color:var(--accent)} .sub{color:var(--ink2);font-size:13px;margin-top:2px}
.notice{margin:12px 0 0;padding:8px 12px;background:var(--notice);color:var(--notice-ink);border-radius:6px;font-size:12.5px}
nav{display:flex;flex-wrap:wrap;gap:4px;margin-top:14px}
nav button{border:0;background:none;color:var(--ink2);padding:10px 14px;font:inherit;cursor:pointer;border-bottom:2px solid transparent;white-space:nowrap}
nav button[aria-selected="true"]{color:var(--ink);border-bottom-color:var(--s1);font-weight:600}
nav button:hover{background:var(--wash)}
.btn{border:1px solid var(--border);background:var(--surface);color:var(--ink);border-radius:6px;padding:6px 10px;font:inherit;font-size:13px;cursor:pointer}
.filters{display:flex;gap:12px;align-items:end;flex-wrap:wrap;padding:14px 28px;border-bottom:1px solid var(--border);background:var(--page);position:sticky;top:0;z-index:5}
.filters label{display:flex;flex-direction:column;font-size:12px;color:var(--ink2);gap:3px}
select,input{font:inherit;font-size:13px;padding:6px 8px;border:1px solid var(--border);border-radius:6px;background:var(--surface);color:var(--ink);min-width:150px}
.count{color:var(--ink2);font-size:12.5px;margin-left:auto}
main{padding:20px 28px 40px;max-width:1400px;margin:0 auto}
section[hidden]{display:none}
.grid{display:grid;gap:16px} .g2{grid-template-columns:repeat(auto-fit,minmax(min(460px,100%),1fr))}
.grid>*,.two>*{min-width:0}
.tw{overflow-x:auto;-webkit-overflow-scrolling:touch} .g6{grid-template-columns:repeat(3,minmax(0,1fr))} @media(min-width:1280px){.g6{grid-template-columns:repeat(6,minmax(0,1fr))}} @media(max-width:640px){.g6{grid-template-columns:repeat(2,minmax(0,1fr))}}
.card{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:16px 18px}
.card h2{font-size:15px;margin:0 0 2px} .card .desc{color:var(--ink2);font-size:12.5px;margin:0 0 10px}
.tile .v{font-size:28px;font-weight:600;margin-top:4px} .tile .l{color:var(--ink2);font-size:12.5px} .tile .n{color:var(--ink2);font-size:12px;margin-top:2px}
table{width:100%;border-collapse:collapse;font-size:13px}
th{text-align:left;color:var(--ink2);font-weight:600;border-bottom:1px solid var(--axis);padding:7px 8px;position:sticky;top:0;background:var(--surface)}
td{border-bottom:1px solid var(--grid);padding:7px 8px;vertical-align:top} td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
tbody tr.click{cursor:pointer} tbody tr.click:hover,tbody tr.click:focus{background:var(--wash);outline:none} tr.sel{background:var(--wash)}
.scroll{max-height:560px;overflow:auto}
.chip{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600;white-space:nowrap}
.chip::before{content:attr(data-icon);margin-right:4px}
.bar{height:6px;border-radius:3px;background:var(--grid);min-width:70px;margin-top:6px} .bar>span{display:block;height:6px;border-radius:3px;background:var(--s1)}
details{margin-top:10px} summary{cursor:pointer;color:var(--ink2);font-size:12.5px}
.evid{font-family:Consolas,ui-monospace,monospace;font-size:11.5px;color:var(--ink2);word-break:break-all}
.two{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:16px} @media(max-width:1000px){.two{grid-template-columns:1fr}}
.tag{display:inline-block;padding:1px 8px;border:1px solid var(--axis);border-radius:10px;font-size:12px;color:var(--ink);white-space:nowrap} .tag.hot{font-weight:600;border-color:var(--ink2)} .tag.quiet{color:var(--ink2);border-style:dashed}
.muted{color:var(--ink2)} .small{font-size:12.5px} ul.tight{margin:6px 0;padding-left:18px} ul.tight li{margin:3px 0}
footer{color:var(--ink2);font-size:12px;text-align:center;padding:20px}
.legend{display:flex;gap:14px;font-size:12.5px;color:var(--ink2);margin:0 0 6px} .legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
/* phones: every tab visible, filters scroll away, tighter padding, wide tables scroll inside their card */
@media (max-width:640px){
  header{padding:14px 16px 0} h1{font-size:18px}
  nav{flex-wrap:wrap;overflow:visible;gap:2px 0}
  nav button{padding:8px 10px;font-size:13.5px}
  .filters{position:static;padding:12px 16px;gap:8px 10px}
  .filters label{flex:1 1 calc(50% - 10px)} select,input{min-width:0;width:100%}
  .count{margin-left:0;width:100%}
  main{padding:14px 12px 32px}
  .card{padding:14px 12px}
  .scroll{max-height:70vh}
  .legend{flex-wrap:wrap}
}
/* a table too wide for its card turns into one stacked block per row (set by fitTables) */
.tw.stack thead{display:none}
.tw.stack table,.tw.stack tbody{display:block}
.tw.stack tr{display:block;padding:8px 2px;border-bottom:1px solid var(--grid)}
.tw.stack td{display:flex;gap:10px;border:0;padding:3px 4px;text-align:left}
.tw.stack td::before{content:attr(data-label);flex:0 0 36%;color:var(--ink2);font-size:12px;font-weight:600}
.tw.stack td:not([data-label])::before,.tw.stack td[data-label=""]::before{display:none}
.tw.stack td>*{min-width:0} .tw.stack .bar{flex:1}
</style>
</head>
<body>
<header>
  <div class="top">
    <div><h1 id="title"></h1><div class="sub" id="subtitle"></div></div>
    <button class="btn" id="theme" title="Switch colour theme">Theme: Auto</button>
  </div>
  <div class="notice" id="notice"></div>
  <nav role="tablist" id="tabs"></nav>
</header>
<div class="filters" role="search">
  <label>Risk tier<select id="f-tier"><option>All</option><option>Critical</option><option>High</option><option>Medium</option></select></label>
  <label>Sub-agent<select id="f-agent"><option value="All">All</option></select></label>
  <label>Branch<select id="f-branch"><option value="All">All</option></select></label>
  <label>Search ID<input id="f-q" placeholder="e.g. E0209 or C001234"></label>
  <button class="btn" id="f-reset">Reset</button>
  <span class="count" id="f-count"></span>
</div>
<main>
<section id="overview">
  <div class="grid g6" id="tiles"></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h2>Who each sub-agent flagged</h2><p class="desc">Distinct employees or customers with at least one finding.</p>
      <div class="legend"><span><i style="background:var(--s1)"></i>Internal (employees)</span><span><i style="background:var(--s2)"></i>External (customers)</span></div>
      <div id="c-agents"></div><details><summary>Table view</summary><div id="t-agents"></div></details></div>
    <div class="card"><h2>Risk tier mix</h2><p class="desc">Flagged entities by tier. Critical: escalate within 24h. High: review within 5 business days. Medium: watchlist.</p>
      <div id="t-tiers"></div>
      <h2 style="margin-top:18px">Branch hotspots</h2><p class="desc">Flagged entities by home branch and sub-agent (darker = more).</p>
      <div id="c-heat"></div><details><summary>Table view</summary><div id="t-heat" class="scroll"></div></details></div>
  </div>
</section>
<section id="employees" hidden>
  <div class="two">
    <div class="card"><h2>Employees to Review</h2><p class="desc">High and Critical tiers by default; the tier filter can widen it to the Medium watchlist. Select a row for the case detail.</p>
      <div class="scroll" id="t-emp"></div>
      <details><summary>Score chart</summary><div id="c-emp"></div></details></div>
    <div class="card" id="detail"><h2>Case detail</h2><p class="desc">Select an employee.</p></div>
  </div>
</section>
<section id="typologies" hidden>
  <div class="card"><h2>Flagged entities by fraud scenario</h2><p class="desc">Each bar is a scenario from the Fraud Scenario Catalogue.</p>
    <div class="legend"><span><i style="background:var(--s1)"></i>Internal</span><span><i style="background:var(--s2)"></i>External</span></div>
    <div id="c-scen"></div><details><summary>Table view</summary><div id="t-scen"></div></details></div>
</section>
<section id="external" hidden>
  <div class="grid g6" id="ext-tiles"></div>
  <div class="two" style="margin-top:16px">
    <div class="card"><h2>Customers flagged</h2><p class="desc">External fraud: likely victims, AML subjects and suspected applicant fraud. Select a row for detail.</p><div class="scroll" id="t-cust"></div></div>
    <div class="card" id="cdetail"><h2>Customer detail</h2><p class="desc">Select a customer.</p></div>
  </div>
</section>
<section id="controls" hidden>
  <div class="card"><h2>Recommended preventive measures</h2><p class="desc">Per scenario: preventive control, the detective control this agent automates, the owning line of defence (Three Lines), COSO component and Canadian reference. Filtered to scenarios with findings in the current view.</p><div class="scroll" id="t-ctl"></div></div>
  <div class="card" style="margin-top:16px"><h2>Programme-level measures</h2><div id="t-prog"></div></div>
</section>
<section id="memory" hidden>
  <div id="mem"></div>
</section>
<section id="validation" hidden>
  <div id="val"></div>
</section>
<section id="about" hidden>
  <div class="grid g2">
    <div class="card"><h2>How the agent works</h2><div class="small" id="about-how"></div></div>
    <div class="card"><h2>Sub-agents and rules</h2><div class="scroll" id="t-rules"></div></div>
  </div>
</section>
</main>
<footer id="foot"></footer>
<script>__PLOTLY__</script>
<script type="application/json" id="data">__DATA__</script>
<script>
const D = JSON.parse(document.getElementById('data').textContent);
const S = D.style, TIERS = ['Critical','High','Medium','Low'], ICON = {Critical:'▲',High:'▲',Medium:'●',Low:'○'};
const state = {tab:'overview', tier:'All', agent:'All', branch:'All', q:'', emp:null, cust:null};
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt$ = x => x==null||isNaN(x) ? '' : (Math.abs(x)>=1e6 ? '$'+(x/1e6).toFixed(2)+'M' : '$'+Math.round(x).toLocaleString('en-CA'));
const pct = x => x==null ? 'n/a' : (x*100).toFixed(1)+'%';
const chip = t => t ? `<span class="chip" data-icon="${ICON[t]||''}" style="background:${S.tier[t]};color:${S.tier_text[t]}">${esc(t)}</span>` : '';
const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const dark = () => css('--surface') !== '#ffffff';
const series = () => dark() ? S.series_dark : S.series;
const CFG = {displayModeBar:false, responsive:true};
function layout(x){ const L = Object.assign({paper_bgcolor:'rgba(0,0,0,0)', plot_bgcolor:'rgba(0,0,0,0)',
  font:{family:'system-ui,-apple-system,Segoe UI,sans-serif', size:12, color:css('--ink')}, margin:{l:8,r:30,t:6,b:36},
  xaxis:{gridcolor:css('--grid'), linecolor:css('--axis'), zeroline:false, automargin:true, tickfont:{color:css('--ink2')}},
  yaxis:{showgrid:false, linecolor:css('--axis'), automargin:true, ticks:''},
  hoverlabel:{bgcolor:css('--surface'), bordercolor:css('--axis'), font:{color:css('--ink'), size:12}}, showlegend:false, bargap:0.35}, x||{});
  // no drag-to-zoom: a swipe over a chart scrolls the page on phones; a tap or hover still shows the values
  L.dragmode = false;
  L.xaxis = Object.assign({}, L.xaxis, {fixedrange:true}); L.yaxis = Object.assign({}, L.yaxis, {fixedrange:true});
  return L; }
// phones: shorter chart labels so the bars get room (tap a bar for the full name)
const PHONE = matchMedia('(max-width:640px)');
function shortLab(id, name){ const s = id+'  '+name; return PHONE.matches && s.length > 24 ? s.slice(0,23).trimEnd()+'…' : s; }
PHONE.addEventListener('change', () => render());
// tables wider than their card become stacked rows (one block per row, label beside each value)
function fitTables(){ document.querySelectorAll('.tw').forEach(w => { const t = w.querySelector('table'); if (!t || !w.offsetParent) return;
  w.classList.remove('stack'); if (STACK.matches && t.scrollWidth > w.clientWidth + 2) w.classList.add('stack'); }); }
const STACK = matchMedia('(max-width:760px)');   // wider screens keep normal tables (scrolling sideways if needed)
let fitT; const fitSoon = () => { clearTimeout(fitT); fitT = setTimeout(fitTables, 60); };
addEventListener('resize', fitSoon);
new MutationObserver(fitSoon).observe(document.documentElement, {childList:true, subtree:true, attributes:true, attributeFilter:['hidden','open']});
function tbl(cols, rows, opts={}){
  const h = cols.map(c => `<th class="${c.num?'num':''}">${esc(c.h)}</th>`).join('');
  const b = rows.map((r,i) => `<tr ${opts.click?`class="click${opts.sel&&opts.sel(r)?' sel':''}" tabindex="0" data-i="${i}"`:''}>` +
    cols.map(c => `<td class="${c.num?'num':''}" data-label="${esc(c.h)}">${c.f ? c.f(r) : esc(r[c.k])}</td>`).join('') + '</tr>').join('');
  return `<div class="tw"><table><thead><tr>${h}</tr></thead><tbody>${b || `<tr><td colspan="${cols.length}" class="muted">Nothing matches the current filters.</td></tr>`}</tbody></table></div>`;
}
// on one-column layouts the detail card sits below the list: bring it into view after a selection
function toDetail(id){ if (matchMedia('(max-width:1000px)').matches) document.getElementById(id).scrollIntoView({behavior:'smooth', block:'start'}); }
function bindRows(el, rows, fn){ el.querySelectorAll('tr.click').forEach(tr => { const go = () => fn(rows[+tr.dataset.i]);
  tr.addEventListener('click', go); tr.addEventListener('keydown', e => { if(e.key==='Enter'||e.key===' '){e.preventDefault(); go();} }); }); }

// ------------------------------------------------------------------ filters
function reg(){ const q = state.q.trim().toUpperCase();
  return D.register.filter(r => (state.tier==='All' || r.tier===state.tier) && (state.agent==='All' || r.agent_ids.includes(state.agent))
    && (state.branch==='All' || r.branch_id===state.branch) && (!q || String(r.entity_id).toUpperCase().includes(q))); }
function finds(rs){ const keys = new Set(rs.map(r => r.entity_type+'|'+r.entity_id));
  return D.findings.filter(f => keys.has(f.entity_type+'|'+f.entity_id) && (state.agent==='All' || f.agent_id===state.agent)); }

// ------------------------------------------------------------------ views
function overview(rs, fs){
  const k = D.kpi, emp = rs.filter(r => r.entity_type==='Employee'), cus = rs.filter(r => r.entity_type==='Customer');
  const rev = emp.filter(r => (r.tier==='Critical'||r.tier==='High') && !r.held_back), held = emp.filter(r => r.held_back).length, sum = (a,t) => a.filter(f=>f.category===t && f.counted).reduce((s,f)=>s+(+f.amount||0),0);
  const tiles = [['Employees to Review', rev.length, `of ${k.staff.toLocaleString()} staff (High + Critical)` + (held ? `; ${held} held back after review` : '')],
    ['Critical employees', emp.filter(r=>r.tier==='Critical').length, 'escalate within 24 hours'],
    ['Customers flagged', cus.length, `${cus.filter(r=>r.tier==='Critical').length} Critical`],
    ['Findings', fs.length, `${new Set(fs.map(f=>f.rule_id)).size} rules fired`],
    ['Indicative internal amount', fmt$(sum(fs,'Internal')+sum(fs,'Linker')), 'on flagged records, not confirmed losses'],
    ['Indicative external amount', fmt$(sum(fs,'External')), 'on flagged records, not confirmed losses']];
  document.getElementById('tiles').innerHTML = tiles.map(t => `<div class="card tile"><div class="l">${t[0]}</div><div class="v">${t[1]}</div><div class="n">${t[2]}</div></div>`).join('');
  // who each sub-agent flagged
  const agg = {}; fs.forEach(f => { const key = f.family; agg[key] = agg[key] || {cat: f.category==='External'?'External':'Internal', ids:new Set()}; agg[key].ids.add(f.entity_id); });
  const rows = Object.entries(agg).map(([fam,v]) => ({fam, cat:v.cat, n:v.ids.size})).sort((a,b) => a.n-b.n);
  const sc = series();
  Plotly.react('c-agents', ['Internal','External'].map(cat => { const r = rows.filter(x => x.cat===cat);
    return {type:'bar', orientation:'h', name:cat, y:r.map(x=>x.fam), x:r.map(x=>x.n), marker:{color:sc[cat]}, text:r.map(x=>x.n), textposition:'outside',
      textfont:{color:css('--ink')}, cliponaxis:false, hovertemplate:'%{y}<br>%{x} flagged<extra>'+cat+'</extra>'}; }),
    layout({height: 60 + 34*Math.max(rows.length,1), barmode:'overlay', yaxis:{categoryorder:'array', categoryarray:rows.map(x=>x.fam), automargin:true, showgrid:false, linecolor:css('--axis')}}), CFG);
  document.getElementById('t-agents').innerHTML = tbl([{h:'Sub-agent',k:'fam'},{h:'Type',k:'cat'},{h:'Flagged',k:'n',num:1}], rows.slice().reverse());
  // tier mix table
  const mix = ['Employee','Customer'].map(t => { const r = {type: t==='Employee'?'Employees':'Customers'}; TIERS.slice(0,3).forEach(x => r[x] = rs.filter(e => e.entity_type===t && e.tier===x).length); return r; });
  document.getElementById('t-tiers').innerHTML = tbl([{h:'',k:'type'}, ...TIERS.slice(0,3).map(t => ({h:t, num:1, f:r => `${chip(t)} <b>${r[t]}</b>`}))], mix);
  // heatmap
  const fams = [...new Set(D.findings.map(f=>f.family))].sort(), br = [...new Set(rs.map(r=>r.branch_id).filter(Boolean))].sort();
  const z = br.map(b => fams.map(fm => { const n = rs.filter(r => r.branch_id===b && r.families.includes(fm)).length; return n || null; }));
  const ramp = dark() ? S.seq.slice().reverse() : S.seq;
  Plotly.react('c-heat', [{type:'heatmap', x:fams.map(f=>f.split(' ')[0]), y:br, z, colorscale:ramp.map((c,i)=>[i/(ramp.length-1), c]), xgap:2, ygap:2,
      hovertemplate:'Branch %{y}<br>%{x}: %{z} flagged<extra></extra>', colorbar:{thickness:10, outlinewidth:0, tickfont:{color:css('--ink2')}}}],
    layout({height: 80 + 15*br.length, margin:{l:8,r:8,t:30,b:8}, xaxis:{side:'top', automargin:true, tickfont:{color:css('--ink2')}, showgrid:false}, yaxis:{autorange:'reversed', automargin:true, tickfont:{size:10}, showgrid:false}}), CFG);
  document.getElementById('t-heat').innerHTML = tbl([{h:'Branch',k:'b'}, ...fams.map((f,i) => ({h:f.split(' ')[0], num:1, f:r => r.z[i] ?? ''}))], br.map((b,i) => ({b, z:z[i]})));
}

function employees(rs, fs){
  let emp = rs.filter(r => r.entity_type==='Employee');
  if (state.tier==='All') emp = emp.filter(r => (r.tier==='Critical' || r.tier==='High') && !r.held_back);
  const el = document.getElementById('t-emp');
  el.innerHTML = tbl([{h:'#', f:r => r.rank, num:1}, {h:'Employee', f:r => `<b>${esc(r.entity_id)}</b>`}, {h:'Role',k:'role'}, {h:'Branch',k:'branch_id'},
    {h:'Score', num:1, f:r => `${r.risk_score.toFixed(0)}<div class="bar"><span style="width:${r.risk_score}%"></span></div>`},
    {h:'Tier', f:r => chip(r.tier)}, {h:'Scenarios', k:'scenarios'}, ...memCol()], emp, {click:1, sel:r => r.entity_id===state.emp});
  bindRows(el, emp, r => { state.emp = r.entity_id; employees(reg(), finds(reg())); toDetail('detail'); });
  const srt = emp.slice().sort((a,b) => a.risk_score-b.risk_score);
  Plotly.react('c-emp', [{type:'bar', orientation:'h', y:srt.map(r=>r.entity_id+'  '+r.role), x:srt.map(r=>r.risk_score), marker:{color:srt.map(r=>S.tier[r.tier])},
    text:srt.map(r=>r.risk_score.toFixed(0)+' '+r.tier), textposition:'outside', cliponaxis:false, textfont:{color:css('--ink')},
    hovertemplate:'%{y}<br>Score %{x:.1f}<extra></extra>'}], layout({height:60+24*Math.max(srt.length,1), xaxis:{range:[0,115], gridcolor:css('--grid'), zeroline:false}}), CFG);
  const d = document.getElementById('detail'), r = emp.find(x => x.entity_id===state.emp) || D.register.find(x => x.entity_type==='Employee' && x.entity_id===state.emp);
  if (!r) { d.innerHTML = '<h2>Case detail</h2><p class="desc">Select an employee to see every finding, its plain-English reason and the evidence records.</p>'; return; }
  d.innerHTML = caseDetail(r, D.findings.filter(f => f.entity_type==='Employee' && f.entity_id===r.entity_id));
}
function caseDetail(r, fs){
  return `<h2>${esc(r.entity_id)} ${chip(r.tier)}</h2><p class="desc">${esc(r.role)} | Branch ${esc(r.branch_id)} | ${esc(r.perspective)}</p>
  <table><tbody><tr><td>Risk score</td><td class="num"><b>${r.risk_score.toFixed(1)}</b></td></tr>
  <tr><td>Rule score (70%)</td><td class="num">${r.rule_score.toFixed(0)}</td></tr><tr><td>Anomaly percentile (30%)</td><td class="num">${r.anomaly_score.toFixed(0)}</td></tr>
  <tr><td>Scenarios</td><td class="num">${esc(r.scenarios)}</td></tr></tbody></table>
  <p style="margin:12px 0 4px"><b>Recommended action:</b> ${esc(r.recommended_action)}</p>
  ${r.memory_status ? `<p style="margin:8px 0 4px"><b>Case memory:</b> ${memTag(r)} ${esc(r.memory_note)}</p>` : ''}
  <h2 style="margin-top:14px">Findings (${fs.length})</h2>` + fs.map(f => `<div style="border-top:1px solid var(--grid);padding:8px 0">
    <div>${chip(f.severity)} <b>${esc(f.rule_id)}</b> <span class="muted">${esc(f.scenario_id)} ${esc(f.scenario_name)}</span></div>
    <div style="margin:4px 0">${esc(f.reason)}</div>
    <details><summary>Evidence: ${f.evidence_count} record(s)</summary><div class="evid">${esc(f.evidence)}</div></details></div>`).join('');
}

function typologies(rs, fs){
  const by = {}; fs.forEach(f => { const k = f.scenario_id; by[k] = by[k] || {id:k, name:f.scenario_name, cat:f.category==='External'?'External':'Internal', ids:new Set(), crit:0, amt:0};
    by[k].ids.add(f.entity_id); by[k].crit += f.severity==='Critical'; by[k].amt += (+f.amount||0); });
  const rows = Object.values(by).map(x => ({...x, n:x.ids.size, label:shortLab(x.id, x.name), full:x.id+'  '+x.name})).sort((a,b) => b.id.localeCompare(a.id));
  const sc = series();
  Plotly.react('c-scen', ['Internal','External'].map(cat => { const r = rows.filter(x=>x.cat===cat);
    return {type:'bar', orientation:'h', name:cat, y:r.map(x=>x.label), x:r.map(x=>x.n), customdata:r.map(x=>x.full), marker:{color:sc[cat]}, text:r.map(x=>x.n), textposition:'outside',
      cliponaxis:false, textfont:{color:css('--ink')}, hovertemplate:'%{customdata}<br>%{x} flagged<extra>'+cat+'</extra>'}; }),
    layout({height:60+22*Math.max(rows.length,1), barmode:'overlay', yaxis:{categoryorder:'array', categoryarray:rows.map(x=>x.label), automargin:true, showgrid:false, tickfont:{size:11}}}), CFG);
  document.getElementById('t-scen').innerHTML = tbl([{h:'Scenario',k:'id'},{h:'Name',k:'name'},{h:'Type',k:'cat'},{h:'Flagged',k:'n',num:1},{h:'Critical findings',k:'crit',num:1},{h:'Indicative amount',num:1,f:r=>fmt$(r.amt)}], rows.slice().reverse());
}

function external(rs){
  const cus = rs.filter(r => r.entity_type==='Customer'), groups = {};
  cus.forEach(r => { groups[r.perspective] = (groups[r.perspective]||0)+1; });
  document.getElementById('ext-tiles').innerHTML = Object.entries(groups).map(([p,n]) => `<div class="card tile"><div class="l">${esc(p)}</div><div class="v">${n}</div></div>`).join('');
  const el = document.getElementById('t-cust');
  el.innerHTML = tbl([{h:'Customer', f:r => `<b>${esc(r.entity_id)}</b>`},{h:'Branch',k:'branch_id'},{h:'Score',num:1,f:r=>r.risk_score.toFixed(0)},{h:'Tier',f:r=>chip(r.tier)},
    {h:'Group',k:'perspective'},{h:'Scenarios',k:'scenarios'},{h:'Amount',num:1,f:r=>fmt$(r.total_amount)}, ...memCol()], cus, {click:1, sel:r => r.entity_id===state.cust});
  bindRows(el, cus, r => { state.cust = r.entity_id; external(reg()); toDetail('cdetail'); });
  const r = cus.find(x => x.entity_id===state.cust), d = document.getElementById('cdetail');
  d.innerHTML = r ? caseDetail(r, D.findings.filter(f => f.entity_type==='Customer' && f.entity_id===r.entity_id)) : '<h2>Customer detail</h2><p class="desc">Select a customer.</p>';
}

function controls(fs){
  const ids = new Set(fs.map(f=>f.scenario_id)), rows = D.controls.filter(c => ids.has(c.scenario_id));
  document.getElementById('t-ctl').innerHTML = tbl([{h:'Scenario',k:'scenario_id'},{h:'Preventive control',k:'preventive_control'},{h:'Detective control (this agent)',k:'detective_control'},
    {h:'Owner',k:'owner'},{h:'COSO',k:'coso'},{h:'Reference',k:'reference'}], rows);
  document.getElementById('t-prog').innerHTML = tbl([{h:'Area',k:'area'},{h:'Measure',k:'measure'},{h:'Reference',k:'reference'}], D.programme);
}

function validation(){
  const el = document.getElementById('val'), V = D.validation;
  if (!V) { el.innerHTML = `<div class="card"><h2>Model validation</h2><p>${esc(D.validation_note)}</p></div>`; return; }
  const s = V.summary;
  const tiles = [['Record recall', pct(s.overall_record_recall), `of ${s.labelled_records.toLocaleString()} planted fraud records found`],
    ['Finding precision', pct(s.overall_finding_precision), 'findings backed by planted fraud'],
    ['Insiders on review list', `${s.insiders_in_review_list} / ${s.planted_insiders}`, `review-list precision ${pct(s.review_list_precision)}`],
    ['External cases flagged', `${s.external_customers_flagged} / ${s.external_customers_planted}`, `${s.customers_flagged_not_planted} customer look-alikes for triage`]];
  const all = V.by_scenario.filter(r => r.record_recall!=null), low = all.filter(r => r.record_recall<1 || (r.precision!=null && r.precision<1)).sort((a,b)=>b.scenario_id.localeCompare(a.scenario_id));
  el.innerHTML = `<div class="grid g6">${tiles.map(t => `<div class="card tile"><div class="l">${t[0]}</div><div class="v">${t[1]}</div><div class="n">${t[2]}</div></div>`).join('')}</div>
   <div class="notice" style="margin:16px 0">OSFI E-23 style validation: the agent never reads the answer key; a separate evaluation step compares its findings with it. Caveat: rules and planted data come from the same catalogue, so this shows the pipeline works end to end, not production accuracy.</div>
   <div class="two"><div class="card"><h2>Scenarios below 100%</h2><p class="desc">The other ${all.length-low.length} scenarios scored 100% recall and precision.</p>
     <div class="legend"><span><i style="background:var(--s1);border-radius:50%"></i>Recall</span><span><i style="background:var(--s2);transform:rotate(45deg)"></i>Precision</span></div><div id="c-val"></div></div>
   <div class="card"><h2>All scenarios</h2><div class="scroll">${tbl([{h:'Scenario',k:'scenario_id'},{h:'Name',k:'scenario_name'},{h:'Records',num:1,f:r=>`${r.records_detected}/${r.labelled_records}`},
     {h:'Recall',num:1,f:r=>pct(r.record_recall)},{h:'Entity recall',num:1,f:r=>pct(r.entity_recall)},{h:'Precision',num:1,f:r=>pct(r.precision)}], V.by_scenario)}</div></div></div>`;
  const sc = series(), y = low.map(r => shortLab(r.scenario_id, r.scenario_name)), full = low.map(r => r.scenario_id+'  '+r.scenario_name);
  Plotly.react('c-val', [
    {type:'scatter', mode:'markers', name:'Recall', y, customdata:full, x:low.map(r=>r.record_recall*100), marker:{size:11, color:sc.Internal, line:{color:css('--surface'), width:2}}, hovertemplate:'%{customdata}<br>Recall %{x:.1f}%<extra></extra>'},
    {type:'scatter', mode:'markers', name:'Precision', y, customdata:full, x:low.map(r=>r.precision==null?null:r.precision*100), marker:{size:11, symbol:'diamond', color:sc.External, line:{color:css('--surface'), width:2}}, hovertemplate:'%{customdata}<br>Precision %{x:.1f}%<extra></extra>'}],
    layout({height:70+46*Math.max(low.length,1), xaxis:{range:[80,101.5], ticksuffix:'%', gridcolor:css('--grid'), zeroline:false}, yaxis:{automargin:true, showgrid:false}}), CFG);
}

// ------------------------------------------------------------------ case memory
const MEM_HOT = ['Rising','Returned','Reopened','Review due'];
function memTag(r){ if (!r.memory_status) return '';
  const cls = MEM_HOT.includes(r.memory_status) ? 'tag hot' : (r.memory_status==='Held back' ? 'tag quiet' : 'tag');
  const ch = r.score_change!=null && r.score_change!==0 ? ` ${r.score_change>0?'+':''}${Math.round(r.score_change)}` : '';
  return `<span class="${cls}" title="${esc(r.memory_note)}">${esc(r.memory_status)}${ch}</span>`; }
function memCol(){ return D.memory ? [{h:'Since last run', f:memTag}] : []; }
function memory(rs){
  const el = document.getElementById('mem'), M = D.memory;
  if (!M) { el.innerHTML = `<div class="card"><h2>Case memory</h2><p>Case memory was off for this run (python run.py --no-memory).</p></div>`; return; }
  const count = s => rs.filter(r => r.memory_status===s).length, s = M.summary;
  const tiles = [['Earlier runs remembered', s.previous_runs, 'compared with this run'], ['New', count('New'), 'first time flagged'],
    ['Rising', count('Rising'), 'score up since last flagged'], ['Returned or reopened', count('Returned')+count('Reopened')+count('Review due'), 'back after a gap, new evidence or review date'],
    ['Held back', count('Held back'), 'cleared by a reviewer, no new evidence'], ['Reviewer decisions', M.decisions.length, 'kept in the audit trail']];
  const order = ['Reopened','Rising','Returned','Review due','New','Held back','Repeat'];
  const changed = rs.filter(r => r.memory_status && r.memory_status!=='Repeat').sort((a,b) => order.indexOf(a.memory_status)-order.indexOf(b.memory_status) || b.risk_score-a.risk_score);
  el.innerHTML = `<div class="grid g6">${tiles.map(t => `<div class="card tile"><div class="l">${t[0]}</div><div class="v">${t[1]}</div><div class="n">${t[2]}</div></div>`).join('')}</div>
   <div class="notice" style="margin:16px 0">The agent remembers every earlier run and every reviewer decision (outputs/memory/). Reviewers record outcomes in <b>decisions.csv</b>: Confirmed fraud, Under investigation, False positive or Cleared. A cleared case is held back until its review date unless new evidence appears. Rules are never retuned automatically: rule feedback suggests, a person decides.</div>
   <div class="two"><div class="card"><h2>What changed since the last run</h2><p class="desc">${changed.length ? 'Everyone except straight repeats, most urgent first. Hover a label for the full note.' : (s.previous_runs ? 'No changes: every flagged entity was also flagged last run.' : 'This is the first run memory has seen, so everyone is new.')}</p>
     <div class="scroll">${tbl([{h:'ID', f:r => `<b>${esc(r.entity_id)}</b>`}, {h:'Type', k:'entity_type'}, {h:'Status', f:memTag}, {h:'Score', num:1, f:r => r.risk_score.toFixed(0)}, {h:'Tier', f:r => chip(r.tier)}, {h:'Note', k:'memory_note'}], changed.slice(0, 200))}</div></div>
   <div class="card"><h2>Reviewer decisions (audit trail)</h2><p class="desc">Append-only: a changed decision is a new row. Applied on the run after it is recorded.</p>
     <div class="scroll">${M.decisions.length ? tbl([{h:'ID',k:'entity_id'},{h:'Decision',k:'decision'},{h:'Reason',k:'reason'},{h:'Reviewer',k:'reviewer'},{h:'Decided',k:'decided_on'},{h:'Review by',k:'review_by'}], M.decisions.slice().reverse()) : '<p class="muted">No decisions recorded yet.</p>'}</div>
     <h2 style="margin-top:16px">Rule feedback</h2><p class="desc">For each rule: reviewed cases it flagged and how many were confirmed or false positives.</p>
     ${M.feedback.length ? tbl([{h:'Rule',k:'rule_id'},{h:'Reviewed',num:1,k:'reviewed_cases'},{h:'Confirmed',num:1,k:'confirmed'},{h:'False pos.',num:1,k:'false_positive_or_cleared'},{h:'Suggestion',k:'suggestion'}], M.feedback) : '<p class="muted">Appears once reviewers record decisions.</p>'}
     <h2 style="margin-top:16px">Run history</h2>${tbl([{h:'Run',num:1,k:'run_id'},{h:'Run at',f:r => esc(String(r.run_at).replace('T',' '))},{h:'Findings',num:1,k:'findings'},{h:'Flagged',num:1,k:'flagged'}], M.runs.slice().reverse().slice(0, 12))}</div></div>`;
}

function about(){
  const a = D.agents.map(x => `<li><b>${esc(x.agent_id)} ${esc(x.agent)}</b>: ${x.rules} rules, ${x.findings} findings</li>`).join('');
  document.getElementById('about-how').innerHTML = `<p>Each sub-agent applies <b>explainable rules</b> from the Fraud Scenario Catalogue. Every finding states its reason in plain English and lists the evidence record IDs. An <b>Isolation Forest</b> scores how unusual each employee is compared with role peers.
   <b>Risk score = 70% rules + 30% anomaly</b>, so an anomaly alone never rises above Low. Tiers: Low &lt;40, Medium 40-64, High 65-84, Critical 85+.</p>
   <ul class="tight">${a}</ul>
   <p><b>Aligned to:</b> OSFI E-21 (operational risk), B-13 (technology and cyber), E-23 (model risk); FINTRAC / PCMLTFA; Three Lines model; COSO 2013; ACFE Fraud Tree.</p>
   <p><b>Case memory:</b> the agent remembers earlier runs and reviewer decisions, labels each flag New, Repeat, Rising, Returned or Reopened, holds back cases cleared by a reviewer until new evidence appears, and keeps an append-only audit trail (see the Case memory tab).</p>
   <p><b>Limitations:</b> rules find only the patterns they describe; household links are leads, not proof; thresholds need tuning on real outcomes; amounts are indicative; every flag needs human review before any action.</p>
   <p class="muted">Data run ${esc(D.kpi.run_at)} | ${esc(D.kpi.dataset)} | ${esc(D.kpi.period)}</p>`;
  document.getElementById('t-rules').innerHTML = tbl([{h:'Rule',k:'rule_id'},{h:'Scenario',k:'scenario_id'},{h:'Rule',k:'rule'},{h:'Thresholds',f:r=>`<span class="evid">${esc(r.thresholds==='{}'?'fixed logic':r.thresholds)}</span>`}], D.rules);
}

// ------------------------------------------------------------------ shell
const TABS = [['overview','Overview'],['employees','Employees to Review'],['typologies','Fraud typologies'],['external','External cases'],['controls','Preventive measures'],['memory','Case memory'],['validation','Model validation'],['about','About']];
function render(){
  const rs = reg(), fs = finds(rs);
  document.getElementById('f-count').textContent = `${rs.length} flagged entities, ${fs.length} findings in view`;
  TABS.forEach(([id]) => document.getElementById(id).hidden = id!==state.tab);
  if (state.tab==='overview') overview(rs, fs); if (state.tab==='employees') employees(rs, fs); if (state.tab==='typologies') typologies(rs, fs);
  if (state.tab==='external') external(rs); if (state.tab==='controls') controls(fs); if (state.tab==='validation') validation(); if (state.tab==='about') about();
  if (state.tab==='memory') memory(rs);
}
function init(){
  const m = D.meta; document.getElementById('title').textContent = `${m.project}: ${m.bank}`;
  document.getElementById('subtitle').textContent = `${m.credit} | Run ${D.kpi.run_at} | Activity ${D.kpi.period}`;
  document.getElementById('notice').textContent = m.notice + ' People are shown by ID and role only.';
  document.getElementById('foot').textContent = `${m.project} | ${m.credit} | Synthetic data, fictional bank`;
  const nav = document.getElementById('tabs');
  nav.innerHTML = TABS.map(([id,l]) => `<button role="tab" data-t="${id}" aria-selected="${id===state.tab}">${l}</button>`).join('');
  nav.querySelectorAll('button').forEach(b => b.onclick = () => { state.tab = b.dataset.t; nav.querySelectorAll('button').forEach(x => x.setAttribute('aria-selected', x===b)); render(); });
  const ag = [...new Set(D.findings.map(f => f.agent_id))].sort(), br = [...new Set(D.register.map(r => r.branch_id).filter(Boolean))].sort();
  document.getElementById('f-agent').innerHTML += ag.map(a => `<option>${esc(a)}</option>`).join('');
  document.getElementById('f-branch').innerHTML += br.map(a => `<option>${esc(a)}</option>`).join('');
  const bind = (id, key, ev='change') => document.getElementById(id).addEventListener(ev, e => { state[key] = e.target.value; render(); });
  bind('f-tier','tier'); bind('f-agent','agent'); bind('f-branch','branch'); bind('f-q','q','input');
  document.getElementById('f-reset').onclick = () => { Object.assign(state, {tier:'All', agent:'All', branch:'All', q:''});
    ['f-tier','f-agent','f-branch'].forEach(i => document.getElementById(i).value='All'); document.getElementById('f-q').value=''; render(); };
  const modes = ['auto','light','dark'], tb = document.getElementById('theme');
  let mode = 'auto'; tb.onclick = () => { mode = modes[(modes.indexOf(mode)+1)%3];
    if (mode==='auto') document.documentElement.removeAttribute('data-theme'); else document.documentElement.setAttribute('data-theme', mode);
    tb.textContent = 'Theme: ' + mode[0].toUpperCase()+mode.slice(1); render(); };
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', render);
  render();
}
init();
</script>
</body>
</html>
"""
