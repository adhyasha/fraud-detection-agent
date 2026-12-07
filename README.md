# Fraud Detection Agent: Aurora Maple Bank (fictional)

**Portfolio project by Sharmila Adhya, PMP.** An explainable, multi-agent fraud detection engine for a Canadian bank, built on fully synthetic data and aligned to OSFI, FINTRAC and Three Lines expectations.

> **Synthetic data, fictional bank.** "Aurora Maple Bank" does not exist. No real bank, employee or customer data was used. A flag is a lead for human review, not proof of fraud. People appear by ID and role only.

### ▶ [Open the interactive dashboard](https://adhyasha.github.io/fraud-detection-agent/dashboard.html) · [Open the interactive project page](https://adhyasha.github.io/fraud-detection-agent/)

[![Headline results: click to open the interactive project page](portfolio/readme_stats.svg)](https://adhyasha.github.io/fraud-detection-agent/)

[![Who each sub-agent flagged: click to open the interactive dashboard](portfolio/readme_chart.svg)](https://adhyasha.github.io/fraud-detection-agent/dashboard.html)

*Click the numbers or the chart to open the live versions: hover any bar or number for detail, filter by tier, sub-agent or branch, and click a row for the plain-English reasons. It works on phones too. GitHub plays these animations but does not run scripts on a repository page, so the fully interactive versions are published with GitHub Pages.*

**Want to use it?** Start with the [Getting Started guide](docs/07_Getting_Started.md): run it on the demo bank in about 10 minutes, or on your own data with no code changes.

**Downloads:** [Fraud Risk Assessment (PDF)](outputs/reports/Fraud_Risk_Assessment.pdf) · [Word](outputs/reports/Fraud_Risk_Assessment.docx) · [Analyst workbook (Excel)](outputs/reports/Fraud_Risk_Workbook.xlsx) · [Dashboard as a file to open offline](outputs/reports/Fraud_Dashboard.html)

---

## The problem
Canadian banks fight fraud from two directions: **internal** (employees misusing access) and **external** (customers or criminals attacking through payments, money laundering and false applications). Teams and tools are usually siloed by fraud type, so schemes that cross the line, such as an insider feeding account details to an outside ring, are easy to miss.

## What the agent does
- **Reads any bank's data** through a schema map (YAML): rename columns and recode values; no code changes.
- **Runs specialist sub-agents**, one per fraud family, each with explainable rules from a written Fraud Scenario Catalogue.
- **Links internal and external cases** (collusion linker): an employee who looked up several customers shortly before each was hit by an account takeover.
- **Scores every employee and customer 0-100**: 70% rule evidence + 30% Isolation Forest anomaly (compared with peers in the same role). An anomaly alone can never exceed *Low*.
- **Explains every flag in plain English** with the record IDs behind it, and recommends an action by tier.
- **Remembers between runs (case memory)**: labels each flag New, Repeat, Rising, Returned or Reopened; applies reviewer decisions (a case cleared as a false positive is held back until new evidence appears); keeps an append-only audit trail; and reports which rules produce the most false positives. Nothing is retuned automatically.
- **Produces bank-ready deliverables**: an Employees to Review list, an executive report (Word/PDF), an analyst workbook (Excel) and an offline interactive dashboard.

| Sub-agent | Covers | Rules |
|---|---|---|
| INT-1 Account & Transaction | Unauthorized withdrawals, dormant accounts, contact-change takeovers, teller skimming, reversals, refunds | 8 |
| INT-2 Loan & Mortgage | Falsified income, fictitious loans, kickbacks, valuation fraud, limit and due-date manipulation | 11 |
| INT-5 Confidential Info & Insider | Data exfiltration, shared credentials, unauthorized credit checks, insider trading, customer profiling | 6 |
| EXT-1 Payments & Card | Account takeover, card testing, new-payee scams on seniors, impossible travel | 4 |
| EXT-2 AML | Structuring under $10,000, funnel (mule) accounts, higher-risk jurisdictions | 3 |
| EXT-3 Identity & Applications | Synthetic identities, thin files with large requests, inflated income | 3 |
| Collusion linker | Insider look-ups that precede external attacks | 1 |

Wave 2 (planned plug-ins): payroll and expenses, financial reporting, vendors and procurement, cyber and digital channel.

## Results on the synthetic test bank
500 staff, 10,063 customers, 186,739 transactions, 12 months, 41 Ontario branches.

| Measure | Result |
|---|---|
| Planted fraud records found (recall) | **99.6%** of 1,942 |
| Findings that were real planted fraud (precision) | **99.3%** |
| Planted insiders on the Employees to Review list | **20 / 20**, no false accusations |
| External victims, mules and fraudulent applicants flagged | **260 / 263** |
| Run time | about 8 seconds end to end |

**Honest caveat:** the rules and the planted fraud come from the same catalogue, so these numbers prove the pipeline works end to end, not how it would perform on real data. In a real bank, expect lower precision at first and plan threshold tuning with the first line. Validation follows OSFI E-23 practice: the detection code never reads the answer key; a separate evaluation step does.

## Standards it is built around
OSFI E-21 (operational risk), OSFI B-13 (technology and cyber), OSFI E-23 (model risk), FINTRAC / PCMLTFA (LCTR, STR, EFTR), the Three Lines model, COSO 2013 and the ACFE Fraud Tree. Every scenario maps to a preventive control, a detective control, an owning line of defence and a Canadian reference.

## Run it
```bash
pip install -r requirements.txt
python run.py                                 # generates synthetic data on first run (~45 s), detects, writes outputs/ and outputs/reports/
python -m fraud_agent.evaluation.evaluate     # separate step: precision/recall vs the answer key; adds Model Validation to the reports
python -m pytest -q                           # 63 tests: one per rule, schema, scoring, case memory, reports
```
**Record reviewer decisions:** after a run, add rows to `outputs/memory/decisions.csv` (`entity_id, decision, reason, reviewer, decided_on, review_by`; decision is Confirmed fraud, Under investigation, False positive or Cleared). The next run applies them and shows the result in the Case memory tab, the workbook and the report. `--no-memory` runs without memory.

**Use your own data:** copy `fraud_agent/config/schema_map.yaml`, map your columns, then `python run.py --data-dir <folder> --config-dir <folder>`. Rules whose tables are missing are skipped, not failed. Thresholds live in `thresholds.yaml`. Step-by-step instructions, which tables each sub-agent needs, and what a bank needs before real-world use: [Getting Started guide](docs/07_Getting_Started.md).

## How it was delivered (project and product view)
| Phase | Product deliverable | Project management focus |
|---|---|---|
| 1. Discovery & scoping | [Charter](docs/01_Project_Charter.md), [PRD](docs/02_Product_Brief_PRD.md), [Fraud Scenario Catalogue](docs/03_Fraud_Scenario_Catalogue.md) | Scope, out-of-scope, risks, regulatory alignment, success measures |
| 2. Synthetic data | Realistic bank with planted fraud and legitimate look-alikes | Data privacy by design; answer key kept separate |
| 3. Detection engine | 6 sub-agents + linker, scoring, orchestrator, tests | Wave plan, decision log, test-per-rule quality gate |
| 4. Stakeholder review | First Employees to Review list | Threshold and watchlist decisions recorded |
| 5. Reporting | Excel, Word/PDF, interactive dashboard | Audience-specific outputs; names masked |
| 6. Showcase | GitHub repository and portfolio page | Packaging, licence, publishing |
| 7. Wave 2 | Four more sub-agents as plug-ins | Backlog prioritisation |

Decisions and status: [docs/00_Project_Status.md](docs/00_Project_Status.md). Why each design choice was made, as a decision tree, and every security guardrail: [Design Decisions and Guardrails](docs/08_Design_Decisions_and_Guardrails.md) ([PDF](docs/08_Design_Decisions_and_Guardrails.pdf), [Word](docs/08_Design_Decisions_and_Guardrails.docx)).

## Limitations and what is out of scope
- Rules find only the patterns they describe; new schemes need new rules.
- Household links (same surname and address) are leads, not proof of a relationship.
- Amounts are values on flagged records, not confirmed losses.
- Every finding needs human review before any employment or customer action.
- Case memory is a light audit trail and decision log, not a case-management system; it is stored locally in SQLite. The demo's database is included in `outputs/memory/` (synthetic IDs only), so a fresh clone starts with one earlier run remembered. Use `--memory-dir` to keep your own data's memory elsewhere.
- Out of scope: real data, live feeds, full case management, and automated actions against people or accounts.

## Repository map
```
fraud_agent/config/     schema_map.yaml, thresholds.yaml
fraud_agent/core/       schema, loader (refuses the answer key), links, scoring, case memory
fraud_agent/agents/     one file per sub-agent + collusion linker
fraud_agent/reports/    Excel, Word/PDF, dashboard builders
fraud_agent/evaluation/ precision/recall against the answer key
fraud_agent/data_gen/   synthetic bank generator
portfolio/              stand-alone project page (GitHub Pages)
tests/                  pytest suite
```

## Licence
MIT. See [LICENSE](LICENSE).
