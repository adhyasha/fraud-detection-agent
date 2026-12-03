# Project Charter: Fraud Detection Agent

**Project:** Enterprise Fraud Detection Agent (portfolio project)
**Project lead:** Sharmila Adhya
**Version:** 0.1 DRAFT (Phase 1, Discovery & Scoping)
**Date:** 3 December 2026
**Status:** For review

> All data in this project is synthetic. "Aurora Maple Bank" is a fictional institution. Any resemblance to a real bank, employee or customer is coincidental.

---

## 1. Purpose and business case

Canadian banks face fraud from two directions: **internal fraud**, where employees misuse their access, and **external fraud**, where customers or criminals attack the bank through payments, money laundering or false applications. Fraud teams typically work in separate silos (cards, AML, HR/insider risk) and use separate tools, so patterns that cross those boundaries are often missed.

This project builds a **fraud detection agent** that:

1. Analyzes bank data through four specialist **sub-agents**, one per fraud category.
2. Combines the results into one **enterprise risk register**.
3. Names the **employees and accounts that should be reviewed**, and explains why for each.
4. Recommends **preventive controls**, mapped to recognized Canadian and international frameworks.
5. Produces outputs a Canadian bank's 2nd line (Risk/Compliance) and 3rd line (Internal Audit) would recognize: Excel, PDF, Word and an interactive dashboard.

**Why it matters (business value):**
- Earlier detection lowers fraud losses and regulatory exposure (OSFI, FINTRAC).
- Explainable flags shorten investigation time.
- A single view across fraud types catches patterns that cross silos, such as an employee helping an external fraud ring.
- The design is reusable: a configuration file adapts it to a new dataset without code changes.

## 2. Objectives and success criteria

| # | Objective | Success measure |
|---|---|---|
| O1 | Detect planted fraud scenarios in the synthetic data | Recall ≥ 85% of planted scenarios across sub-agents |
| O2 | Keep false alarms manageable for investigators | Precision ≥ 60% on the "High" and "Critical" risk tiers |
| O3 | Every flag is explainable | 100% of flags carry a plain-English reason and the rule or model that fired |
| O4 | Prioritized employee review list | Ranked list with risk score, reasons, and a recommended next action |
| O5 | Reusable on other data | Runs end-to-end on a second, differently-shaped dataset by changing only `schema_map.yaml` |
| O6 | Credible, portfolio-ready outputs | Excel, PDF, Word and dashboard produced in one command; published on sharmila-adhya.com and GitHub |

## 3. Approach

1. **Synthetic data first.** Generate a realistic fictional bank with known ("planted") fraud cases, so detection accuracy can be measured. No real or confidential data is used.
2. **Standard data schema plus mapping.** Every dataset is translated into a standard layout (employees, customers, accounts, transactions, access logs, applications, expenses). New datasets only need a new column mapping.
3. **Sub-agents by fraud category.** Each sub-agent is a self-contained module with the same interface (`run(data) → findings`), so categories can be added or removed independently.
4. **Rules plus machine learning.**
   - *Rules:* red flags that auditors can explain, e.g. "employee approved their own transaction" or "cash deposits just under $10,000."
   - *Anomaly model:* an Isolation Forest finds unusual behaviour the rules don't cover.
   - The two combine into a **0–100 risk score** and tiers: Low, Medium, High, Critical.
5. **Framework alignment.** Every finding maps to a fraud type in the ACFE Fraud Tree, a COSO control principle and the relevant Canadian guideline (OSFI E-21, B-13, E-23; FINTRAC/PCMLTFA). Ownership follows the Three Lines model.
6. **Human-in-the-loop.** The agent produces *leads for review*, not conclusions. Investigators decide.

## 4. Sub-agents (fraud categories)

| Sub-agent | Category | Example red flags |
|---|---|---|
| **A. Internal / Employee** | Internal fraud (ACFE: asset misappropriation, corruption) | Self-approval; segregation-of-duties breach; employee accessing dormant or relatives' accounts; after-hours access; unauthorized fee reversals; ghost employees on payroll; expense splitting under approval limits |
| **B. Payments & Card** | External fraud | Account takeover (new device + password reset + large transfer); spending velocity spikes; new payee then immediate large e-Transfer or wire; geographic impossibility |
| **C. AML** | External fraud / money laundering | Structuring (repeated cash just under $10,000); rapid movement of funds in and out; round-amount transfers; high-risk jurisdictions; funnel accounts |
| **D. Identity & Applications** | External fraud (first-party / synthetic ID) | Shared phone, address or SIN across "different" applicants; thin credit file with large loan request; income inconsistent with deposits; application approved by the same employee repeatedly |

**Update (Phase 1 check-in):** Internal fraud is now split into **7 sub-agents**, one per category in the Fraud Scenario Catalogue (Account & Transaction, Loan & Mortgage, Payroll & Expense, Financial Reporting & Data, Confidential Info & Insider, Vendor & Third Party, Cyber & Digital Channel). With the 3 external sub-agents that makes **10 sub-agents**, built in two waves. Wave 1: Categories 1, 2 and 5 plus external. Wave 2: Categories 3, 4, 6 and 7. See *03_Fraud_Scenario_Catalogue* for all 79 scenarios. The table above is the original summary.

*Cross-agent link:* if an external fraud case (B, C or D) touches accounts that a flagged employee (A) opened, approved or accessed, the agent raises a **collusion indicator**.

## 5. Fictional bank profile (proposed)

| Item | Proposed value |
|---|---|
| Name | Aurora Maple Bank (fictional) |
| Head office | Toronto, ON |
| Branches | 40 across Ontario: Toronto, GTA, Ottawa, Southwestern Ontario and Northern Ontario |
| Employees | ~500: tellers, personal bankers, loan officers, branch managers, operations/back office, accounts payable, IT administrators, HR/payroll |
| Customers | ~10,000 retail and small-business customers |
| Transactions | ~200,000 over 12 months (Dec 2025 – Nov 2026): cash, debit/credit card, Interac e-Transfer, wire, bill payment, internal transfer, fee and fee reversal |
| Other data | Employee system-access logs, loan/credit applications, employee expense claims, payroll register |
| Planted fraud | ~2–3% of employees involved in internal scenarios; ~1% of transactions linked to external scenarios |

## 6. Requirements

### Functional
- F1. Load CSV or Excel input; validate it against the standard schema and report missing or invalid columns.
- F2. Generate the synthetic dataset with a fixed random seed, so results can be reproduced.
- F3. Run four sub-agents independently or together.
- F4. Score every entity (employee, customer, account) and every flagged event 0–100, with tiers.
- F5. Produce: Excel workbook + CSV files; PDF Executive Fraud Risk Report; Word Investigation Memo; interactive HTML dashboard.
- F6. Produce a ranked "Employees to Review" list, with reasons and recommended actions.
- F7. Produce control recommendations mapped to COSO, OSFI and FINTRAC.
- F8. Measure detection performance against planted labels (precision, recall, false-positive rate).

### Non-functional
- N1. **Explainability:** every flag includes its reason and rule ID (supports OSFI E-23 model-risk expectations).
- N2. **Reusability:** thresholds and column mappings live in YAML config files, not in code.
- N3. **Privacy by design:** synthetic data only, and the dashboard masks PII (partial names and IDs).
- N4. **Performance:** a full run on 200,000 transactions completes in under 5 minutes on a laptop.
- N5. **Portability:** the dashboard is a single HTML file that needs no server.
- N6. **Quality:** automated tests cover schema validation and each detection rule.

## 7. Scope

### In scope
- Synthetic data generation for a fictional Canadian bank
- Four detection sub-agents, scoring and an orchestrator
- Reports (Excel/CSV, PDF, Word) and an interactive dashboard
- Project and product documentation (charter, PRD, roadmap, RACI, risk register)
- A reusability demonstration on a second dataset
- GitHub repository, GitHub Pages and a portfolio page for sharmila-adhya.com

### Out of scope
- Use of real bank, employee or customer data
- Real-time or production deployment, 24/7 monitoring or alerting
- Integration with core banking, SIEM, HR or case-management systems
- Legal determination of fraud, disciplinary decisions, or law-enforcement referral
- Filing regulatory reports (STR, LCTR, EFTR) with FINTRAC
- Formal model validation by an independent model-risk team
- French-language outputs (could be a later enhancement)

## 8. Assumptions and constraints
- **Assumptions:** synthetic data with planted scenarios is enough to show the method; the reviewer audience is familiar with Canadian banking risk terms; Python 3.12 is available.
- **Constraints:** a single developer/PM; no budget for paid tools or APIs; nothing confidential may appear on the public website; dashboard file size must suit web hosting (< 15 MB).

## 9. Stakeholders (Three Lines model)

| Role | Line | Interest in the agent |
|---|---|---|
| Branch and operations managers | 1st line (business) | Act on flagged employees and accounts; strengthen local controls |
| Fraud Analytics / Financial Crimes | 2nd line | Primary users: triage and investigate flags |
| AML Compliance (CAMLO office) | 2nd line | AML sub-agent findings; STR decisions |
| Model Risk Management | 2nd line | Validate the scoring model (OSFI E-23) |
| Internal Audit | 3rd line | Independent assurance on controls and the agent itself |
| HR / Employee Relations | Support | Process for employee reviews |
| Portfolio audience (recruiters, hiring managers) | n/a | Evidence of PM, risk and analytics capability |

## 10. High-level risks

| Risk | Impact | Mitigation |
|---|---|---|
| Synthetic data looks unrealistic | Low credibility | Base the patterns on published FINTRAC and ACFE typologies; vary noise and seasonality |
| Too many false positives | Investigator fatigue | Tiered scoring; tune thresholds in Phase 4 |
| Website content mistaken for a real bank | Reputational/legal | "Fictional" labels on every output; neutral, invented bank name and branding |
| Scope creep (more fraud types, live data) | Schedule slip | Change control at each phase check-in |
| Model is a "black box" | Fails banking review | Rules first; the anomaly score is shown alongside its top contributing features |

## 11. Phases and milestones

| Phase | Deliverable | Check-in |
|---|---|---|
| 1. Discovery & scoping | Charter, PRD | Confirm scope, bank profile, scenarios |
| 2. Synthetic data | Datasets + data dictionary | Review samples and fraud mix |
| 3. Sub-agents | 4 sub-agents, scoring, orchestrator | Review thresholds and first flags |
| 4. Validation | Performance report | Tune thresholds |
| 5. Reporting | Excel, PDF, Word, dashboard | Look and feel, wording |
| 6. Reusability | Run on a second dataset | Confirm the proof is enough |
| 7. Portfolio packaging | README, GitHub, Pages, case study | Approval before anything is made public |

## 12. Approval

| Name | Role | Decision | Date |
|---|---|---|---|
| Sharmila Adhya | Project lead / Product owner | ☐ Approved ☐ Changes requested | |
