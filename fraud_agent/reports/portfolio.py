"""Build the stand-alone portfolio page (portfolio/) from the latest reports.

    python -m fraud_agent.reports.portfolio

Writes portfolio/index.html (styled to match sharmila-adhya.com), copies the dashboard and the downloadable
reports into portfolio/, and is what the GitHub Pages workflow publishes. Figures come from the current run.
"""
from __future__ import annotations

import html
import shutil
from pathlib import Path

from ..core.catalog import SCENARIOS
from ..core.loader import ROOT, load_config
from .catalogue import rule_catalogue
from .readme_svg import write_readme_svgs
from .common import load_inputs, money

FILES = {"Fraud_Dashboard.html": "dashboard.html", "Fraud_Risk_Assessment.pdf": "Fraud_Risk_Assessment.pdf",
         "Fraud_Risk_Assessment.docx": "Fraud_Risk_Assessment.docx", "Fraud_Risk_Workbook.xlsx": "Fraud_Risk_Workbook.xlsx",
         "chart_subagents.png": "chart_subagents.png"}

SUB_AGENTS = [
    ("INT-1", "Account & Transaction", "Unauthorized withdrawals, dormant accounts, contact-change takeovers, teller skimming"),
    ("INT-2", "Loan & Mortgage", "Falsified income, fictitious loans, kickbacks, valuation and limit manipulation"),
    ("INT-5", "Confidential Info & Insider", "Data exfiltration, shared credentials, unauthorized credit checks, insider trading"),
    ("EXT-1", "Payments & Card", "Account takeover, card testing, new-payee scams on seniors, impossible travel"),
    ("EXT-2", "AML", "Structuring under $10,000, funnel (mule) accounts, higher-risk jurisdictions"),
    ("EXT-3", "Identity & Applications", "Synthetic identities, thin files with large requests, inflated income"),
    ("LINK", "Collusion linker", "Employee look-ups that come shortly before external attacks on the same customers"),
]

PHASES = [
    ("Discovery & scoping", "Charter, PRD and a Fraud Scenario Catalogue aligned to OSFI, FINTRAC and ACFE"),
    ("Synthetic data", "A realistic Ontario bank with planted fraud, legitimate look-alikes and a separate answer key"),
    ("Detection engine", "Six sub-agents and a collusion linker, explainable scoring, one automated test per rule"),
    ("Stakeholder review", "First Employees to Review list, threshold and watchlist decisions logged"),
    ("Reporting", "Executive report, analyst workbook and this interactive dashboard; names masked"),
    ("Showcase", "Public repository and this page"),
    ("Wave 2", "Payroll and expenses, financial reporting, vendors, cyber: planned as plug-ins"),
]

TEMPLATE = """<!doctype html>
<html lang="en-CA">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fraud Detection Agent | Sharmila Adhya, PMP</title>
<meta name="description" content="Portfolio project by Sharmila Adhya: an explainable multi-agent fraud detection engine for a fictional Canadian bank, built on synthetic data and aligned to OSFI and FINTRAC.">
<meta name="author" content="Sharmila Adhya">
<meta property="og:title" content="Fraud Detection Agent | Portfolio project by Sharmila Adhya">
<meta property="og:description" content="Explainable internal and external fraud detection for a fictional Canadian bank. Synthetic data.">
<meta name="theme-color" content="#0B1B33">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600;700&family=Spectral:wght@400;500&display=swap">
<style>
:root{--paper:#FBFCFD;--surface:#FFFFFF;--section:#EAF4F1;--ink:#0B1B33;--body:#2C384B;--muted:#516073;--rule:#D3DCE4;--accent:#00796B;--accent-ink:#FFFFFF;--tint:#D8F0EA;--deep:#0B1B33;--deep-text:#F2F6FB;--deep-muted:#B4C1D4;--focus:#B45309;
--serif:"Spectral",Georgia,serif;--sans:"Public Sans",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;--ext:#B7791F}
@media (prefers-color-scheme:dark){:root{--ext:#F6B73C;--paper:#0A1322;--surface:#121F35;--section:#0E1A2D;--ink:#F2F6FB;--body:#CDD7E4;--muted:#A3B1C6;--rule:#26385A;--accent:#4FD6C4;--accent-ink:#04221E;--tint:#0F3330;--deep:#050C18;--focus:#FBBF24}}
*,*::before,*::after{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--body);font:17px/1.6 var(--sans);-webkit-font-smoothing:antialiased}
a{color:var(--accent);text-underline-offset:3px}
:focus-visible{outline:2px solid var(--focus);outline-offset:3px}
h1,h2,h3{font-family:var(--serif);color:var(--ink);font-weight:500;margin:0;letter-spacing:-.01em}
p{margin:0}
.wrap{max-width:1080px;margin:0 auto;padding:0 28px}
.top{border-bottom:1px solid var(--rule)}
.top .wrap{display:flex;align-items:center;justify-content:space-between;height:60px;gap:16px}
.brand{font-family:var(--serif);font-size:19px;color:var(--ink);text-decoration:none}
.back{font-size:14.5px;color:var(--muted);text-decoration:none}.back:hover{color:var(--ink)}
.notice{background:var(--tint);color:var(--ink);font-size:14.5px;padding:10px 0}
.hero{padding:72px 0 48px}
.kicker{font-size:15px;font-weight:600;color:var(--accent)}
.hero h1{font-size:clamp(34px,5vw,54px);line-height:1.1;margin-top:12px;max-width:20ch}
.lede{font-size:19px;margin-top:22px;max-width:62ch}
.ctas{display:flex;flex-wrap:wrap;gap:12px;margin-top:30px}
.btn{display:inline-flex;align-items:center;gap:8px;font:600 15.5px/1 var(--sans);padding:14px 18px;border-radius:6px;text-decoration:none;border:1px solid var(--rule);color:var(--ink);background:var(--surface)}
.btn:hover{border-color:var(--accent)}
.btn.primary{background:var(--accent);border-color:var(--accent);color:var(--accent-ink)}
.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:0;border:1px solid var(--rule);border-radius:10px;background:var(--surface);margin-top:52px}
.stat{padding:22px 24px;border-left:1px solid var(--rule)}.stat:first-child{border-left:0}
.num{font-family:var(--serif);font-size:38px;line-height:1.1;color:var(--ink)}
.lab{font-size:14.5px;color:var(--muted);margin-top:6px}
section{padding:64px 0;border-top:1px solid var(--rule)}
section.alt{background:var(--section)}
h2{font-size:clamp(28px,3.2vw,38px);line-height:1.2}
.intro{color:var(--muted);margin-top:10px;max-width:64ch}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:48px;align-items:start}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:14px;margin-top:28px}
.card{background:var(--surface);border:1px solid var(--rule);border-radius:10px;padding:20px 22px}
.card .id{font-size:13px;font-weight:700;color:var(--accent);letter-spacing:.04em}
.card h3{font-size:20px;margin-top:4px}
.card p{font-size:15px;color:var(--muted);margin-top:6px}
ul.ticks{list-style:none;padding:0;margin:22px 0 0;display:grid;gap:12px}
ul.ticks li{padding-left:28px;position:relative}
ul.ticks li::before{content:"";position:absolute;left:4px;top:6px;width:6px;height:11px;border-right:2px solid var(--accent);border-bottom:2px solid var(--accent);transform:rotate(45deg)}
figure{margin:28px 0 0;background:var(--surface);border:1px solid var(--rule);border-radius:10px;padding:16px}
figcaption{font-size:14px;color:var(--muted);margin-top:8px}
/* stats: hover or focus reveals what the number means */
.stat{position:relative;outline-offset:-2px;transition:background .2s}
.stat::before{content:"";position:absolute;left:0;right:0;top:0;height:3px;background:var(--accent);transform:scaleX(0);transform-origin:left;transition:transform .3s ease}
.stat:hover,.stat:focus-visible{background:var(--tint)}.stat:hover::before,.stat:focus-visible::before{transform:scaleX(1)}
.stat .more{font-size:13.5px;color:var(--body);line-height:1.45;max-height:0;opacity:0;overflow:hidden;transition:max-height .3s ease,opacity .3s ease,margin .3s ease}
.stat:hover .more,.stat:focus-visible .more{max-height:90px;opacity:1;margin-top:8px}
@media (hover:none){.stat .more{max-height:none;opacity:1;margin-top:8px}}
/* interactive bar chart */
.chart{position:relative;padding:22px 24px}
.chart-head{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:8px 20px;margin-bottom:14px}
.chart-head h3{font-size:20px}
.legend{display:flex;gap:18px;list-style:none;margin:0;padding:0;font-size:14px;color:var(--muted)}
.legend li{display:flex;align-items:center;gap:7px}
.sw{width:12px;height:12px;border-radius:3px;display:inline-block}
.sw.int,.bar.int .fill{background:var(--accent)}
.sw.ext,.bar.ext .fill{background:var(--ext)}
.bars{display:grid;gap:4px}
.bar{display:grid;grid-template-columns:minmax(150px,230px) 1fr;align-items:center;gap:14px;width:100%;padding:7px 8px;margin:0;border:0;border-radius:6px;background:none;font:inherit;color:inherit;text-align:left;cursor:pointer}
.bar:hover,.bar:focus-visible,.bar.on{background:var(--tint)}
.bar .name{font-size:14.5px;color:var(--ink);line-height:1.25}.bar .name b{color:var(--accent);font-size:12.5px;letter-spacing:.04em;margin-right:6px}
.bar .track{display:flex;align-items:center;gap:10px;min-width:0}
.bar .fill{height:18px;border-radius:0 4px 4px 0;width:0;transition:width .9s cubic-bezier(.2,.7,.2,1)}
.bar .val{font-family:var(--serif);font-size:18px;color:var(--ink);min-width:2ch}
.chart.in .fill{width:var(--w)}
.bars:hover .bar:not(:hover) .fill{opacity:.45}
.tip{position:absolute;z-index:2;max-width:280px;background:var(--deep);color:var(--deep-text);font-size:13.5px;line-height:1.45;padding:10px 12px;border-radius:8px;box-shadow:0 6px 24px rgba(11,27,51,.25);pointer-events:none}
.tip b{display:block;font-size:14.5px;margin-bottom:2px}
.tview{margin-top:12px;font-size:14px}.tview summary{cursor:pointer;color:var(--accent);font-weight:600}
.tview table{margin-top:10px}
.card{transition:border-color .2s,box-shadow .2s;position:relative}.card.hl{border-color:var(--accent);box-shadow:0 0 0 2px var(--accent)}
/* rules / flagged popovers on each sub-agent card */
.card.popping{z-index:6}
.card p.meta{color:var(--muted)}
.pop-btn{font:inherit;font-size:15px;color:var(--accent);background:none;border:0;padding:2px 0;cursor:pointer;text-decoration:underline dotted;text-underline-offset:4px}
.pop-btn:hover,.pop-btn[aria-expanded=true]{text-decoration-style:solid}
.pop{position:absolute;left:-1px;right:-1px;top:calc(100% + 6px);min-width:300px;background:var(--deep);color:var(--deep-text);border-radius:10px;padding:14px 16px;box-shadow:0 10px 30px rgba(11,27,51,.3);font-size:13.5px;line-height:1.45;max-height:340px;overflow:auto;animation:popin .18s ease-out}
.pop::before{content:"";position:absolute;top:-6px;left:28px;width:12px;height:12px;background:var(--deep);transform:rotate(45deg)}
@keyframes popin{from{opacity:0;transform:translateY(-4px)}to{opacity:1;transform:none}}
.card .pop p{color:var(--deep-text);margin-top:0;font-size:inherit}
.card .pop p.pn{color:var(--deep-muted);margin-top:10px;font-size:12px}
.card .pop p.ph2{margin-top:12px}
.pop .ph{font-weight:600;font-size:14px;display:flex;justify-content:space-between;gap:10px;margin-bottom:8px}
.pop .ph span{font-weight:400;color:var(--deep-muted);font-size:12.5px;align-self:end}
.pop .ph2{font-weight:600;margin:12px 0 6px}
.pop ul{list-style:none;margin:0;padding:0;display:grid;gap:7px}
.pop .rl li{display:grid;grid-template-columns:76px 1fr auto;gap:10px;align-items:baseline}
.pop .rid{font-size:12px;font-weight:700;letter-spacing:.03em;color:#5FD8C8}
.pop .rc{font-family:var(--serif);font-size:16px;text-align:right}.pop .rc.zero{color:var(--deep-muted)}
.pop .tcs{display:flex;flex-wrap:wrap;gap:6px}
.pop .tc{border-radius:999px;padding:3px 10px;background:rgba(255,255,255,.08);font-size:12.5px}
.pop .tc b{font-weight:700;margin-left:2px}
.pop .tc::before{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;background:var(--deep-muted)}
.pop .t-critical::before{background:#FF8A80}.pop .t-high::before{background:#FFB74D}.pop .t-medium::before{background:#FFE082}
.pop .cl li{display:grid;gap:2px;padding-bottom:7px;border-bottom:1px solid rgba(255,255,255,.1)}.pop .cl li:last-child{border:0;padding-bottom:0}
.pop .cid{font-weight:600;font-size:13px}.pop .cr{color:var(--deep-muted)}
.pop .pn{margin-top:10px;font-size:12px;color:var(--deep-muted)}
@media (prefers-reduced-motion:reduce){.pop{animation:none}}
@media (prefers-reduced-motion:reduce){.bar .fill,.stat::before,.stat .more{transition:none}}
@media (max-width:640px){.bar{grid-template-columns:1fr;gap:6px}}
table{width:100%;border-collapse:collapse;margin-top:24px;font-size:15.5px;background:var(--surface);border:1px solid var(--rule);border-radius:10px;overflow:hidden}
th,td{text-align:left;padding:12px 16px;border-bottom:1px solid var(--rule);vertical-align:top}
th{font-size:13.5px;color:var(--muted);font-weight:600}
td.n{font-family:var(--serif);font-size:20px;color:var(--ink);white-space:nowrap}
ol.phases{list-style:none;counter-reset:p;padding:0;margin:26px 0 0;display:grid;gap:0;border-top:1px solid var(--rule)}
ol.phases li{counter-increment:p;display:grid;grid-template-columns:44px 220px 1fr;gap:12px;padding:14px 0;border-bottom:1px solid var(--rule)}
ol.phases li::before{content:counter(p);width:28px;height:28px;border-radius:50%;border:1px solid var(--accent);color:var(--accent);font-size:13px;font-weight:600;display:flex;align-items:center;justify-content:center}
ol.phases b{color:var(--ink);font-weight:600}
.caveat{border-left:3px solid var(--accent);padding:12px 18px;background:var(--surface);margin-top:24px;font-size:15.5px}
.dl{display:flex;flex-wrap:wrap;gap:10px;margin-top:22px}
footer{padding:36px 0 48px;border-top:1px solid var(--rule);font-size:14px;color:var(--muted)}
@media (max-width:640px){.back .long{display:none}.brand{font-size:17px}}
@media (max-width:860px){.grid2{grid-template-columns:1fr;gap:28px}.stats{grid-template-columns:repeat(2,minmax(0,1fr))}.stat:nth-child(3){border-left:0}.stat:nth-child(n+3){border-top:1px solid var(--rule)}ol.phases li{grid-template-columns:40px 1fr}ol.phases li span{grid-column:2}}
</style>
</head>
<body>
<header class="top"><div class="wrap"><a class="brand" href="https://sharmila-adhya.com/">Sharmila Adhya, PMP</a><a class="back" href="https://sharmila-adhya.com/">&larr; Back<span class="long"> to sharmila-adhya.com</span></a></div></header>
<div class="notice"><div class="wrap">Synthetic data, fictional bank. &ldquo;Aurora Maple Bank&rdquo; does not exist; no real bank, employee or customer data was used.</div></div>
<main>
<div class="hero"><div class="wrap">
  <p class="kicker">Portfolio project &middot; Fraud risk &middot; AI agents</p>
  <h1>Fraud Detection Agent for a Canadian bank</h1>
  <p class="lede">An explainable, multi-agent engine that finds internal and external fraud, tells investigators <em>who</em> to review and <em>why</em> in plain English, and recommends the controls that would prevent it. Built around OSFI, FINTRAC and Three Lines expectations, and delivered as a product from charter to dashboard.</p>
  <div class="ctas">
    <a class="btn primary" href="dashboard.html">Open the interactive dashboard</a>
    <a class="btn" href="Fraud_Risk_Assessment.pdf">Read the risk assessment (PDF)</a>
    __REPO_BUTTON__
  </div>
  <div class="stats" role="list">
    <div class="stat" role="listitem" tabindex="0"><div class="num" data-count>__RECALL__</div><div class="lab">of planted fraud records found</div><div class="more">Recall: share of the __PLANTED_RECORDS__ planted fraud records that at least one rule caught.</div></div>
    <div class="stat" role="listitem" tabindex="0"><div class="num" data-count>__PRECISION__</div><div class="lab">of findings were real fraud</div><div class="more">Precision: findings backed by a planted record. The rest are look-alikes for analyst triage.</div></div>
    <div class="stat" role="listitem" tabindex="0"><div class="num" data-count>__INSIDERS__</div><div class="lab">planted insiders on the review list</div><div class="more">Planted insiders who scored High or Critical and so appear on the Employees to Review list.</div></div>
    <div class="stat" role="listitem" tabindex="0"><div class="num" data-count>__TXNS__</div><div class="lab">transactions analysed in about 8 seconds</div><div class="more">12 months of activity across __STAFF__ staff and __CUSTOMERS__ customers, end to end on a laptop.</div></div>
  </div>
</div></div>

<section><div class="wrap grid2">
  <div><h2>The problem</h2>
  <p class="intro">Banks fight fraud from two directions: employees who misuse their access, and outsiders who attack through payments, mule accounts and false applications. Teams and tools are split by fraud type, so the schemes that cross the line, like an insider feeding account details to an outside ring, are the ones most often missed.</p></div>
  <div><h2>The approach</h2>
  <ul class="ticks">
    <li><b>Specialist sub-agents</b>, one per fraud family, each running explainable rules from a written scenario catalogue.</li>
    <li><b>A collusion linker</b> connects employee look-ups to later attacks on the same customers.</li>
    <li><b>A 0-100 risk score</b>: 70% rule evidence, 30% anomaly versus peers in the same role. An anomaly alone never exceeds Low.</li>
    <li><b>Plain-English reasons</b> and record IDs for every flag, with a recommended action by tier.</li>
    <li><b>Reusable</b>: any bank's data plugs in through a column-mapping file; thresholds live in configuration.</li>
  </ul></div>
</div></section>

<section class="alt"><div class="wrap">
  <h2>Six sub-agents and a linker, one review list</h2>
  <p class="intro">Wave 1 covers __SCENARIOS__ fraud scenarios with __RULES__ rules. Wave 2 adds payroll and expenses, financial reporting, vendors and cyber as plug-ins.</p>
  <div class="cards">__CARDS__</div>
  <figure class="chart" aria-labelledby="chart-title">
    <div class="chart-head"><h3 id="chart-title">Who each sub-agent flagged</h3>
      <ul class="legend" aria-label="Legend"><li><i class="sw int"></i>Employees (internal)</li><li><i class="sw ext"></i>Customers (external)</li></ul></div>
    <div class="bars" role="list">__BARS__</div>
    <div class="tip" role="status" aria-live="polite" hidden></div>
    <figcaption>Distinct employees or customers with at least one finding, on the synthetic bank (__STAFF__ staff, __CUSTOMERS__ customers). Hover, tap or tab to a bar for detail; select it to jump to that sub-agent.</figcaption>
    <details class="tview"><summary>Table view</summary><table><thead><tr><th>Sub-agent</th><th>Flagged</th><th>Type</th></tr></thead><tbody>__BAR_ROWS__</tbody></table></details>
  </figure>
</div></section>

<section><div class="wrap grid2">
  <div><h2>What the bank gets</h2>
  <p class="intro">Each audience gets its own output, and all of them are built from the same findings, so the numbers always agree.</p>
  <table><thead><tr><th>Deliverable</th><th>For</th></tr></thead><tbody>
    <tr><td><a href="dashboard.html">Interactive dashboard</a></td><td>Managers: filter by tier, sub-agent and branch; drill into any case</td></tr>
    <tr><td><a href="Fraud_Risk_Assessment.pdf">Risk assessment</a> (<a href="Fraud_Risk_Assessment.docx">Word</a>)</td><td>Executives and audit: summary, controls, model validation</td></tr>
    <tr><td><a href="Fraud_Risk_Workbook.xlsx">Analyst workbook</a></td><td>Investigators: every finding, score and rule threshold</td></tr>
  </tbody></table></div>
  <div><h2>Results</h2>
  <table class="results"><tbody>
    <tr><td class="n" data-count>__REVIEW__</td><td>employees to review (High + Critical) out of __STAFF__, each with reasons and a recommended action</td></tr>
    <tr><td class="n" data-count>__EXTERNAL__</td><td>external victims, mule accounts and fraudulent applicants flagged out of __EXT_PLANTED__</td></tr>
    <tr><td class="n" data-count>__AMOUNT__</td><td>indicative amount on flagged records, each transaction counted once</td></tr>
  </tbody></table>
  <p class="caveat"><b>Honest caveat.</b> The rules and the planted fraud come from the same catalogue, so these figures prove the pipeline works end to end, not real-world accuracy. Validation follows OSFI E-23 practice: the detection code never sees the answer key.</p></div>
</div></section>

<section class="alt"><div class="wrap">
  <h2>Delivered like a product</h2>
  <p class="intro">Run as a phased project with a charter, PRD, decision log and a stakeholder check-in at every phase.</p>
  <ol class="phases">__PHASES__</ol>
  <p class="intro" style="margin-top:24px"><b>Standards:</b> OSFI E-21, B-13 and E-23; FINTRAC / PCMLTFA; Three Lines model; COSO 2013; ACFE Fraud Tree.</p>
</div></section>

<section><div class="wrap">
  <h2>Limitations</h2>
  <ul class="ticks">
    <li>Rules find only the patterns they describe; new schemes need new rules.</li>
    <li>Household links (same surname and address) are leads, not proof of a relationship.</li>
    <li>Amounts are values on flagged records, not confirmed losses.</li>
    <li>Every flag needs human review before any action against an employee or customer.</li>
  </ul>
  <div class="dl">__GUIDE_BUTTON__<a class="btn" href="Fraud_Risk_Workbook.xlsx">Download the workbook (Excel)</a><a class="btn" href="Fraud_Risk_Assessment.docx">Download the report (Word)</a></div>
</div></section>
</main>
<footer><div class="wrap">Fraud Detection Agent &middot; Portfolio project by Sharmila Adhya &middot; Synthetic data, fictional bank &middot; Data run __RUN_AT__</div></footer>
<script>
(function(){
  var reduce=window.matchMedia&&matchMedia("(prefers-reduced-motion: reduce)").matches;
  /* numbers count up when they come into view, like the figures on sharmila-adhya.com */
  function countText(el){
    var target=el.getAttribute("data-final")||el.textContent; el.setAttribute("data-final",target);
    if(reduce||!/\\d/.test(target))return;
    var t0=null,dur=1200;
    function step(ts){if(t0===null)t0=ts;var k=Math.min(1,(ts-t0)/dur),e=1-Math.pow(1-k,3);
      el.textContent=target.replace(/\\d[\\d,]*(\\.\\d+)?/g,function(m){var dec=(m.split(".")[1]||"").length,c=m.indexOf(",")>=0,v=parseFloat(m.replace(/,/g,""))*e;
        return c?Math.round(v).toLocaleString("en-CA"):v.toFixed(dec);});
      if(k<1)requestAnimationFrame(step);else el.textContent=target;}
    requestAnimationFrame(step);
  }
  var chart=document.querySelector(".chart");
  if("IntersectionObserver" in window){
    var io=new IntersectionObserver(function(es){es.forEach(function(en){
      if(!en.isIntersecting)return; var t=en.target; io.unobserve(t);
      if(t===chart)t.classList.add("in"); else t.querySelectorAll("[data-count]").forEach(countText);
    });},{threshold:.25});
    document.querySelectorAll(".stats,.results").forEach(function(b){io.observe(b);});
    if(chart)io.observe(chart);
  } else if(chart) chart.classList.add("in");
  if(!chart)return;
  /* bar tooltips (hover, tap or keyboard focus) and links to the sub-agent cards */
  var tip=chart.querySelector(".tip");
  function card(b){return document.getElementById("agent-"+b.getAttribute("data-id"));}
  function show(b){
    chart.querySelectorAll(".bar.on").forEach(function(x){x.classList.remove("on");});
    document.querySelectorAll(".card.hl").forEach(function(x){x.classList.remove("hl");});
    b.classList.add("on"); var c=card(b); if(c)c.classList.add("hl");
    tip.innerHTML=b.getAttribute("data-tip"); tip.hidden=false;
    var cr=chart.getBoundingClientRect(), vr=b.querySelector(".val").getBoundingClientRect(), rr=b.getBoundingClientRect();
    var x=vr.right-cr.left+16, y=rr.top-cr.top+rr.height/2-tip.offsetHeight/2;
    if(x+tip.offsetWidth>cr.width-12){x=Math.max(12,vr.right-cr.left-tip.offsetWidth);y=rr.bottom-cr.top+6;}  /* no room: drop below the bar */
    tip.style.left=x+"px"; tip.style.top=y+"px";
  }
  function hide(){tip.hidden=true;chart.querySelectorAll(".bar.on").forEach(function(x){x.classList.remove("on");});
    document.querySelectorAll(".card.hl").forEach(function(x){x.classList.remove("hl");});}
  chart.querySelectorAll(".bar").forEach(function(b){
    b.addEventListener("mouseenter",function(){show(b);});
    b.addEventListener("focus",function(){show(b);});
    b.addEventListener("mouseleave",hide); b.addEventListener("blur",hide);
    b.addEventListener("click",function(){var c=card(b); if(c){c.scrollIntoView({behavior:reduce?"auto":"smooth",block:"center"});
      c.classList.add("hl"); setTimeout(function(){c.classList.remove("hl");},1800);}});
  });
  document.querySelectorAll(".card[id^=agent-]").forEach(function(c){
    var b=chart.querySelector('.bar[data-id="'+c.id.slice(6)+'"]'); if(!b)return;
    c.addEventListener("mouseenter",function(){b.classList.add("on");});
    c.addEventListener("mouseleave",function(){b.classList.remove("on");});
  });
})();
(function(){
  /* sub-agent card popovers: hover or focus to peek, click/tap to pin, Esc or click elsewhere to close */
  var open=null,pinned=false,timer=null;
  function panel(b){return document.getElementById(b.getAttribute("aria-controls"));}
  function close(){if(!open)return;panel(open).hidden=true;open.setAttribute("aria-expanded","false");
    open.closest(".card").classList.remove("popping");open=null;pinned=false;}
  function show(b){clearTimeout(timer);if(open===b)return;close();panel(b).hidden=false;b.setAttribute("aria-expanded","true");
    b.closest(".card").classList.add("popping");open=b;}
  function later(){if(!pinned){clearTimeout(timer);timer=setTimeout(close,250);}}
  document.querySelectorAll(".pop-btn").forEach(function(b){var p=panel(b);
    b.addEventListener("mouseenter",function(){if(!pinned)show(b);});
    b.addEventListener("mouseleave",later);
    b.addEventListener("focus",function(){if(!pinned)show(b);});
    b.addEventListener("blur",function(e){if(!pinned&&!(e.relatedTarget&&p.contains(e.relatedTarget)))close();});
    b.addEventListener("click",function(){if(open===b&&pinned)close();else{show(b);pinned=true;}});
    p.addEventListener("mouseenter",function(){clearTimeout(timer);});
    p.addEventListener("mouseleave",later);
  });
  document.addEventListener("keydown",function(e){if(e.key==="Escape"&&open){var b=open;close();b.focus();}});
  document.addEventListener("click",function(e){if(open&&!e.target.closest(".pop,.pop-btn"))close();});
})();
</script>
</body>
</html>
"""


SEV = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
TIERS = ["Critical", "High", "Medium", "Low"]


def _short(text: str, n: int = 110) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n - 1].rstrip(" ,;") + "…"


def _card(aid, name, desc, rules_label, findings, register, rcat) -> str:
    """One sub-agent card with two popovers: its rules, and who it flagged (IDs and roles only)."""
    e = html.escape
    fa = findings[findings.agent_id == aid]
    n = int(fa.entity_id.nunique())
    kind = "customers" if aid.startswith("EXT") else "employees"
    # rules popover: every rule of the agent, with how many it flagged (0 if it never fired)
    per_rule = fa.groupby("rule_id").entity_id.nunique()
    rows = "".join(
        f'<li><span class="rid">{e(r.rule_id)}</span><span class="rn">{e(r.rule)}</span>'
        f'<span class="rc{" zero" if not per_rule.get(r.rule_id, 0) else ""}">{int(per_rule.get(r.rule_id, 0))}</span></li>'
        for r in rcat[rcat.agent_id == aid].itertuples())
    rules_pop = (f'<p class="ph">{e(rules_label.capitalize())} in {e(aid)} <span>{e(kind)} flagged</span></p>'
                 f'<ul class="rl">{rows}</ul>')
    # flagged popover: tier mix and the highest-scoring cases
    reg = register[register.entity_id.isin(fa.entity_id.unique())]
    tiers = reg.tier.value_counts()
    chips = "".join(f'<span class="tc t-{t.lower()}">{t} <b>{int(tiers[t])}</b></span>' for t in TIERS if tiers.get(t, 0))
    top = reg.sort_values(["risk_score", "total_amount"], ascending=False).head(3)
    cases = ""
    for r in top.itertuples():
        mine = fa[fa.entity_id == r.entity_id].assign(s=lambda d: d.severity.map(SEV)).sort_values(["s", "amount"], ascending=[True, False])
        reason = mine.reason.iloc[0] if len(mine) else r.top_reasons
        role = "" if str(r.role) == "Customer" else f" &middot; {e(str(r.role))}"
        cases += (f'<li><span class="cid">{e(r.entity_id)}{role} &middot; {e(r.tier)} {int(round(r.risk_score))}</span>'
                  f'<span class="cr">{e(_short(reason))}</span></li>')
    flag_pop = (f'<p class="ph">{n} {e(kind)} flagged by {e(aid)}</p><div class="tcs">{chips}</div>'
                + (f'<p class="ph2">Highest risk scores</p><ul class="cl">{cases}</ul>' if cases else "")
                + '<p class="pn">Shown by ID and role only. A flag is a lead for review, not proof of fraud.</p>')
    pid = f"pop-{aid}"
    return (f'<div class="card" id="agent-{aid}"><div class="id">{aid}</div><h3>{e(name)}</h3><p>{e(desc)}</p>'
            f'<p class="meta"><button type="button" class="pop-btn" aria-expanded="false" aria-controls="{pid}-r">{e(rules_label)}</button>'
            f' &middot; <button type="button" class="pop-btn" aria-expanded="false" aria-controls="{pid}-f">{n} flagged</button></p>'
            f'<div class="pop" id="{pid}-r" role="region" aria-label="{e(aid)} rules" hidden>{rules_pop}</div>'
            f'<div class="pop" id="{pid}-f" role="region" aria-label="{e(aid)} flagged" hidden>{flag_pop}</div></div>')


def build_portfolio(out_dir: str | Path | None = None, dest: str | Path | None = None,
                    repo_url: str | None = None, thresholds: dict | None = None) -> Path:
    out = Path(out_dir) if out_dir else ROOT / "outputs"
    dest = Path(dest) if dest else ROOT / "portfolio"
    reports = out / "reports"
    dest.mkdir(parents=True, exist_ok=True)
    for src, name in FILES.items():
        if (reports / src).exists():
            shutil.copy2(reports / src, dest / name)
    inp = load_inputs(out)
    k, v = inp.kpi, (inp.validation or {}).get("summary", {})
    pct = lambda x: f"{x:.1%}" if isinstance(x, (int, float)) else "n/a"  # noqa: E731
    stats = {a["agent_id"]: a for a in inp.summary.get("agents", [])}
    f = inp.findings
    rcat = rule_catalogue(thresholds or load_config()[1])
    f_ent = f.assign(fam=f.agent_id).groupby("fam").entity_id.nunique()
    def rules(aid):
        n = stats.get(aid, {}).get("rules", 0)
        return f'{n} rule{"" if n == 1 else "s"}'

    cards = "".join(_card(aid, name, desc, rules(aid), f, inp.register, rcat) for aid, name, desc in SUB_AGENTS)
    # interactive bar chart (largest first), employees vs customers
    total = {"int": 0, "ext": 0}
    rows = []
    for aid, name, desc in SUB_AGENTS:
        kind = "ext" if aid.startswith("EXT") else "int"
        n = int(f_ent.get(aid, 0))
        total[kind] += n
        rows.append((n, aid, name, kind))
    rows.sort(key=lambda r: -r[0])
    top = max([r[0] for r in rows] + [1])
    bars, bar_rows = [], []
    for n, aid, name, kind in rows:
        who = ("customer" if kind == "ext" else "employee") + ("" if n == 1 else "s")
        label = "Linker" if aid == "LINK" else aid
        share = n / total[kind] if total[kind] else 0
        side = "external" if kind == "ext" else "internal"
        tip = (f"<b>{html.escape(label)} {html.escape(name)}</b>{n} {who} flagged, using {rules(aid)}. "
               f"That is {share:.0%} of everyone flagged by the {side} agents. Select to see what it covers.")
        bars.append(
            f'<button class="bar {kind}" role="listitem" data-id="{aid}" data-tip="{html.escape(tip)}" '
            f'aria-label="{html.escape(label)} {html.escape(name)}: {n} {who} flagged">'
            f'<span class="name"><b>{html.escape(label)}</b>{html.escape(name)}</span>'
            f'<span class="track"><span class="fill" style="--w:{max(n / top * 85, 1.2):.1f}%"></span>'
            f'<span class="val">{n}</span></span></button>')
        bar_rows.append(f"<tr><td>{html.escape(label)} {html.escape(name)}</td><td>{n}</td>"
                        f"<td>{'Customers (external)' if kind == 'ext' else 'Employees (internal)'}</td></tr>")
    phases = "".join(f"<li><b>{html.escape(t)}</b><span>{html.escape(d)}</span></li>" for t, d in PHASES)
    repo = f'<a class="btn" href="{html.escape(repo_url)}">View the code on GitHub</a>' if repo_url else ""
    subs = {
        "__REPO_BUTTON__": repo,
        "__GUIDE_BUTTON__": (f'<a class="btn primary" href="{html.escape(repo_url.rstrip("/"))}/blob/main/docs/07_Getting_Started.md">'
                             'How to use it on your own data</a>') if repo_url else "",
        "__RECALL__": pct(v.get("overall_record_recall")), "__PRECISION__": pct(v.get("overall_finding_precision")),
        "__INSIDERS__": f'{v.get("insiders_in_review_list", "?")} / {v.get("planted_insiders", "?")}' if v else "n/a",
        "__TXNS__": f'{(k.get("transactions") or 0):,}', "__SCENARIOS__": str(len(SCENARIOS)),
        "__RULES__": str(sum(a.get("rules", 0) for a in stats.values())), "__CARDS__": cards, "__PHASES__": phases,
        "__STAFF__": f'{(k.get("staff") or 0):,}', "__CUSTOMERS__": f'{(k.get("customers") or 0):,}',
        "__REVIEW__": str(k.get("employees_to_review")),
        "__EXTERNAL__": str(v.get("external_customers_flagged", k.get("customers_flagged"))),
        "__EXT_PLANTED__": str(v.get("external_customers_planted", "planted cases")),
        "__AMOUNT__": money(k["exposure_internal"] + k["exposure_external"]),
        "__BARS__": "".join(bars), "__BAR_ROWS__": "".join(bar_rows),
        "__PLANTED_RECORDS__": f'{v["labelled_records"]:,}' if v.get("labelled_records") else "planted",
        "__RUN_AT__": html.escape(str(k.get("run_at"))),
    }
    page = TEMPLATE
    for key, val in subs.items():
        page = page.replace(key, val)
    (dest / "index.html").write_text(page, encoding="utf-8")
    (dest / ".nojekyll").write_text("")
    # animated images for the GitHub README (GitHub plays SVG animations but runs no scripts)
    tiles = []
    if isinstance(v.get("overall_record_recall"), (int, float)):
        tiles.append((v["overall_record_recall"] * 100, lambda x: f"{x:.1f}%", "Planted fraud found",
                      f'recall, {v["labelled_records"]:,} records' if v.get("labelled_records") else "recall"))
    if isinstance(v.get("overall_finding_precision"), (int, float)):
        tiles.append((v["overall_finding_precision"] * 100, lambda x: f"{x:.1f}%", "Findings that were real",
                      "precision"))
    if v.get("planted_insiders"):
        tiles.append((v.get("insiders_in_review_list", 0), lambda x, p=v["planted_insiders"]: f"{round(x)} / {p}",
                      "Insiders on review list", "no false accusations"))
    if v.get("external_customers_planted"):
        tiles.append((v.get("external_customers_flagged", 0), lambda x, p=v["external_customers_planted"]: f"{round(x)} / {p}",
                      "External cases flagged", "victims, mules, applicants"))
    if not tiles:   # no evaluation step run: show what the agent produced instead
        tiles = [(k.get("employees_to_review") or 0, lambda x: f"{round(x)}", "Employees to review", "High + Critical"),
                 (k.get("customers_flagged") or 0, lambda x: f"{round(x):,}", "Customers flagged", "external"),
                 (len(f), lambda x: f"{round(x):,}", "Findings", "each with a reason")]
    write_readme_svgs(dest, tiles, rows)
    return dest / "index.html"


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--outputs", default=str(ROOT / "outputs"))
    ap.add_argument("--repo-url", help="GitHub repository URL for the 'View the code' button")
    a = ap.parse_args(argv)
    print(build_portfolio(a.outputs, repo_url=a.repo_url))


if __name__ == "__main__":
    main()
