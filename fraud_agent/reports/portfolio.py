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
from ..core.loader import ROOT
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
--serif:"Spectral",Georgia,serif;--sans:"Public Sans",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
@media (prefers-color-scheme:dark){:root{--paper:#0A1322;--surface:#121F35;--section:#0E1A2D;--ink:#F2F6FB;--body:#CDD7E4;--muted:#A3B1C6;--rule:#26385A;--accent:#4FD6C4;--accent-ink:#04221E;--tint:#0F3330;--deep:#050C18;--focus:#FBBF24}}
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
figure img{width:100%;height:auto;display:block}
figcaption{font-size:14px;color:var(--muted);margin-top:8px}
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
    <div class="stat" role="listitem"><div class="num">__RECALL__</div><div class="lab">of planted fraud records found</div></div>
    <div class="stat" role="listitem"><div class="num">__PRECISION__</div><div class="lab">of findings were real fraud</div></div>
    <div class="stat" role="listitem"><div class="num">__INSIDERS__</div><div class="lab">planted insiders on the review list</div></div>
    <div class="stat" role="listitem"><div class="num">__TXNS__</div><div class="lab">transactions analysed in about 8 seconds</div></div>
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
  <figure><img src="chart_subagents.png" alt="Bar chart of distinct employees or customers flagged by each sub-agent: __SUBAGENT_ALT__" loading="lazy" width="1400" height="640">
  <figcaption>Who each sub-agent flagged on the synthetic bank (__STAFF__ staff, __CUSTOMERS__ customers).</figcaption></figure>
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
  <table><tbody>
    <tr><td class="n">__REVIEW__</td><td>employees to review (High + Critical) out of __STAFF__, each with reasons and a recommended action</td></tr>
    <tr><td class="n">__EXTERNAL__</td><td>external victims, mule accounts and fraudulent applicants flagged out of __EXT_PLANTED__</td></tr>
    <tr><td class="n">__AMOUNT__</td><td>indicative amount on flagged records, each transaction counted once</td></tr>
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
  <div class="dl"><a class="btn" href="Fraud_Risk_Workbook.xlsx">Download the workbook (Excel)</a><a class="btn" href="Fraud_Risk_Assessment.docx">Download the report (Word)</a></div>
</div></section>
</main>
<footer><div class="wrap">Fraud Detection Agent &middot; Portfolio project by Sharmila Adhya &middot; Synthetic data, fictional bank &middot; Data run __RUN_AT__</div></footer>
</body>
</html>
"""


def build_portfolio(out_dir: str | Path | None = None, dest: str | Path | None = None,
                    repo_url: str | None = None) -> Path:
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
    f_ent = f.assign(fam=f.agent_id).groupby("fam").entity_id.nunique()
    cards = "".join(
        f'<div class="card"><div class="id">{aid}</div><h3>{html.escape(name)}</h3><p>{html.escape(desc)}</p>'
        f'<p>{stats.get(aid, {}).get("rules", "")} rules &middot; '
        f'{int(f_ent.get(aid, 0))} flagged</p></div>'
        for aid, name, desc in SUB_AGENTS)
    phases = "".join(f"<li><b>{html.escape(t)}</b><span>{html.escape(d)}</span></li>" for t, d in PHASES)
    alt = ", ".join(f"{a} {int(n)}" for a, n in f_ent.sort_values(ascending=False).items())
    repo = f'<a class="btn" href="{html.escape(repo_url)}">View the code on GitHub</a>' if repo_url else ""
    subs = {
        "__REPO_BUTTON__": repo,
        "__RECALL__": pct(v.get("overall_record_recall")), "__PRECISION__": pct(v.get("overall_finding_precision")),
        "__INSIDERS__": f'{v.get("insiders_in_review_list", "?")} / {v.get("planted_insiders", "?")}' if v else "n/a",
        "__TXNS__": f'{(k.get("transactions") or 0):,}', "__SCENARIOS__": str(len(SCENARIOS)),
        "__RULES__": str(sum(a.get("rules", 0) for a in stats.values())), "__CARDS__": cards, "__PHASES__": phases,
        "__STAFF__": f'{(k.get("staff") or 0):,}', "__CUSTOMERS__": f'{(k.get("customers") or 0):,}',
        "__REVIEW__": str(k.get("employees_to_review")),
        "__EXTERNAL__": str(v.get("external_customers_flagged", k.get("customers_flagged"))),
        "__EXT_PLANTED__": str(v.get("external_customers_planted", "planted cases")),
        "__AMOUNT__": money(k["exposure_internal"] + k["exposure_external"]),
        "__SUBAGENT_ALT__": html.escape(alt), "__RUN_AT__": html.escape(str(k.get("run_at"))),
    }
    page = TEMPLATE
    for key, val in subs.items():
        page = page.replace(key, val)
    (dest / "index.html").write_text(page, encoding="utf-8")
    (dest / ".nojekyll").write_text("")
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
