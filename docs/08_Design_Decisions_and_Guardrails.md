# Design Decisions and Security Guardrails

**Fraud Detection Agent: Aurora Maple Bank (fictional).** Portfolio project by Sharmila Adhya, PMP.

> Synthetic data, fictional bank. A flag is a lead for human review, not proof of fraud. People appear by ID and role only.

This document explains how the agent was built, as a decision tree, with the reason for each choice and what it cost. It then lists every security guardrail in the agent, where it lives in the code, how it is tested, and the gaps a bank would need to close before using it on real data.

## 1. Decision tree

![Decision tree: project phase, decision, option chosen and main alternative not chosen.](img/decision_tree.png)

## 2. The decisions and why

### Phase 1. Discovery and scoping

| # | Decision | Chosen | Why | Trade-off accepted |
|---|---|---|---|---|
| D1 | What data? | A synthetic, fictional bank ("Aurora Maple Bank": Ontario, 40 branches, 500 staff, about 10,000 customers, about 187,000 transactions over 12 months) with fraud deliberately planted and recorded in a separate answer key | No real customer or employee data can be published; PIPEDA and bank confidentiality rule it out. Planting fraud gives a known answer key, so accuracy can be measured. Legitimate look-alikes (overrides, reversals, travel, large cash) were added so the rules are tested against realistic noise | Results prove the pipeline works end to end, not production accuracy, because the rules and the planted fraud come from the same catalogue. This caveat appears on every results page |
| D2 | How much to build first? | Wave 1: six sub-agents plus the collusion linker (36 rules). Wave 2 (payroll and expenses, financial reporting, vendors, cyber) added later as plug-ins | Delivers the full pipeline (data, detection, scoring, reports, dashboard) early and proves the plug-in design. Wave 2 needs only a new class and one line in the config | Four internal fraud families are not covered yet |
| D3 | Which standards? | OSFI E-21 (operational risk), B-13 (technology and cyber), E-23 (model risk); FINTRAC and PCMLTFA; the Three Lines model; COSO 2013; the ACFE Fraud Tree | These are the frameworks Canadian bank risk, compliance and audit teams already use, so every finding maps to a control, an owner and a reference they recognise | Mapping is interpretive; a bank's own policies would refine it |

### Phase 2. Design

| # | Decision | Chosen | Why | Trade-off accepted |
|---|---|---|---|---|
| D4 | How to structure the agent? | One specialist sub-agent per fraud family (INT-1, INT-2, INT-5, EXT-1, EXT-2, EXT-3), a collusion linker that reads the others' findings, and an orchestrator that loads the agents from config | Mirrors how banks organise fraud, AML and insider-risk teams; each agent can be owned, tested and tuned on its own. The linker catches schemes that cross the internal and external line (an insider feeding account details to an outside ring), which siloed teams often miss | More moving parts than a single model; agents run in sequence |
| D5 | How to detect? | Explainable rules from a written Fraud Scenario Catalogue (70% of the score) plus an Isolation Forest anomaly score that compares each employee with peers in the same role (30%) | Investigators and regulators need a reason for every flag (OSFI E-23 explainability, procedural fairness for employees). Banks rarely have reliable fraud labels, so supervised ML was not an option. The anomaly score adds coverage for unusual behaviour the rules do not describe | Rules only find the patterns they describe; new schemes need new rules |
| D6 | How to rank and act? | A 0-100 risk score, four tiers (Critical 85+, High 65-84, Medium 40-64, Low under 40), a recommended action and time limit per tier. The Employees to Review list is High plus Critical | A ranked list with a clear next step fits how a fraud team triages; a fraud / not-fraud verdict would overstate certainty and could harm people wrongly flagged | Tier boundaries are defaults; a bank sets its own risk appetite |
| D7 | How to work on other data? | A YAML schema map (rename columns, recode values) and a thresholds file. A rule whose tables are missing is skipped with a warning, not failed | The same code runs on any bank's exports without programming. Starting with only a transactions file still turns on AML and two payment rules | Mapping a new dataset still takes an analyst's time |

### Phase 3. Build and validation

| # | Decision | Chosen | Why | Trade-off accepted |
|---|---|---|---|---|
| D8 | How to measure accuracy? | A separate evaluation step compares findings with the answer key. The detection code cannot read the answer key: the loader refuses the folder, and a test fails if any detection file even names it | OSFI E-23 expects independent validation. Keeping the answer key out of reach means the agent cannot "cheat", and the results stay credible | Two commands to run instead of one |
| D9 | How to show people? | Employee and customer IDs plus role only. Names are dropped when data is loaded into scoring and never reach any output | Need-to-know access and PIPEDA; reduces bias in review; a flag is a lead, not an accusation | Reviewers look names up in the bank's own systems |

### Phase 4. Delivery and showcase

| # | Decision | Chosen | Why | Trade-off accepted |
|---|---|---|---|---|
| D10 | What outputs? | An Excel analyst workbook, a Word and PDF risk assessment (executive summary plus analyst appendix), and a self-contained interactive HTML dashboard that works offline and on phones | These formats are accepted everywhere in Canadian banks and need no new software, servers or licences. The dashboard has no external calls, so it can be opened inside a locked-down network | No live refresh; a run produces a new set of files |
| D11 | How to showcase it? | A public GitHub repository (MIT licence), a live project page and dashboard on GitHub Pages, and a project card on sharmila-adhya.com | Shows the code, the method and the results in one place; anyone can run it in about 10 minutes | Everything published must be synthetic and free of personal data |

### Phase 5. Operations

| # | Decision | Chosen | Why | Trade-off accepted |
|---|---|---|---|---|
| D12 | How to learn from reviews? | Case memory: a local SQLite history of runs and findings, plus a decisions file reviewers fill in. Flags are labelled New, Repeat, Rising, Returned, Reopened, Review due or Held back. Rule feedback suggests threshold reviews; a person makes every change | Stops reviewers re-checking cleared cases, surfaces rising risk, and keeps an append-only audit trail (OSFI E-23 monitoring, FINTRAC record keeping). Keeping people in charge of tuning keeps the agent explainable | Not a full case-management system; no automatic learning |

## 3. Security guardrails in the agent

Each guardrail below is in the code today. The last column says how it is checked.

### Data protection and privacy

| Guardrail | What it does | Where | Checked by |
|---|---|---|---|
| Synthetic data only | No real bank, customer or employee data exists in the project. Every report, page and dashboard carries the synthetic-data notice | Data generator; every report builder | Review; notice text asserted in tests |
| Names never carried | Scoring keeps IDs and role only. Reports also drop any name column defensively | `core/scoring.py`, `reports/common.py` | `test_no_names_in_any_output`; portfolio test |
| No data in the repository | The synthetic data folder, raw run outputs and private working files are excluded from Git. Commits use a GitHub no-reply address | `.gitignore` | Review |
| Case memory stores IDs only | The memory database holds IDs, scores, rule IDs and decisions, never names | `core/memory.py` | Memory tests |

### Model integrity (OSFI E-23)

| Guardrail | What it does | Where | Checked by |
|---|---|---|---|
| Answer-key firewall | The loader raises an error for any path to the answer key, and no detection file may even mention its folder | `core/loader.py` | `test_loader_refuses_ground_truth`, `test_detection_code_never_mentions_ground_truth_folder` |
| Independent evaluation | Accuracy is measured in a separate step. Reports ignore evaluation results from an earlier run (run time stamps must match) | `evaluation/evaluate.py`, `reports/common.py` | `test_stale_validation_is_ignored`, `test_current_validation_is_used` |
| Anomaly cannot accuse on its own | The anomaly score is capped at 30% of the risk score, so without a rule hit an entity can never rise above Low | `core/scoring.py` | Scoring design; documented on every report |
| Evidence behind every flag | Each finding carries its plain-English reason, the evidence record IDs, and the exact thresholds used | `agents/base_agent.py` | One test per rule (36 rules) |
| Valid severities only | A finding with an unknown severity stops that rule | `agents/base_agent.py` | Rule tests |
| No double counting | Amounts on the same transaction or loan are counted once in totals | `reports/common.py` | `test_amounts_count_each_record_once` |
| Reproducible | Fixed random seeds for the data and the Isolation Forest; the exact thresholds recorded with every finding | Config and generator | Tests are deterministic |

### Reliability and input validation

| Guardrail | What it does | Where | Checked by |
|---|---|---|---|
| Schema validation | Required columns, types, blank IDs and duplicate keys are checked when data loads; source codes are translated through value maps | `core/schema.py`, `core/loader.py` | Five schema tests |
| Fail safe, not fail silent | One broken rule is logged and skipped while the others run; the run then exits with an error code so the failure is noticed | `agents/base_agent.py`, `run.py` | `test_orchestrator_runs_on_partial_data_without_errors` |
| Missing data is a warning | A rule whose tables are not supplied is skipped and listed, never guessed | `agents/base_agent.py` | `test_missing_table_is_a_warning_not_an_error` |
| Continuous testing | 63 automated tests run on every change, on GitHub as well as locally | `tests/`, GitHub Actions | Tests workflow |

### Human oversight and accountability

| Guardrail | What it does | Where | Checked by |
|---|---|---|---|
| Leads, not verdicts | Every output says a flag is a lead for human review. The agent recommends actions; it never takes them (no account blocks, no access changes, no messages) | Reports; no action code exists | Review |
| Reviewer decisions are validated | Only the four allowed decisions and real dates are accepted; anything else is rejected with a message | `core/memory.py` | `test_confirmed_stays_listed_bad_rows_rejected_and_log_is_append_only` |
| Append-only audit trail | A changed decision is a new row with the time it was recorded; nothing is overwritten | `core/memory.py` | Same test |
| Cleared cases come back when needed | A case cleared as a false positive returns automatically when new evidence appears or its review date passes | `core/memory.py` | Two memory tests |
| No automatic retuning | Rule feedback only suggests threshold reviews; a person edits the thresholds file | `core/memory.py` | `test_rule_feedback_flags_noisy_rules` |

### Output and web security

| Guardrail | What it does | Where | Checked by |
|---|---|---|---|
| Offline dashboard | One self-contained HTML file: the charting library is embedded, with no external scripts, fonts, tracking or network calls | `reports/dashboard.py` | Review |
| Escaped content | Every value shown in the dashboard is HTML-escaped, and the embedded data is escaped so it cannot close the script block | `reports/dashboard.py` | Review |
| Script-free README images | The animated README images contain no scripts | `reports/readme_svg.py` | Portfolio test |

## 4. Gaps to close before real-world use

These are not in the agent today. A bank would add them, mostly through its own platforms.

| Gap | Risk | Recommendation |
|---|---|---|
| No access control on outputs | Anyone who can open the dashboard, workbook or memory files can see every flagged ID | Store outputs in an access-controlled location (need-to-know groups); serve the dashboard behind the bank's single sign-on |
| Files are not encrypted | The memory database, CSV and Excel outputs are plain files | Run inside the bank's encrypted storage; encrypt at rest and in transit |
| Decisions file is not signed | Anyone with write access could clear a case | Maker-checker: a second reviewer approves each False positive or Cleared decision; or record decisions in the case-management system |
| "Every flag has a reason" is followed, not enforced | Every rule writes a reason today, but the code does not reject a finding with an empty reason or no evidence | Add a check in the base agent that rejects such a finding (small change) |
| Spreadsheet formula injection | Text from a bank's source data that starts with "=" could act as a formula when the workbook opens | Prefix such cells with an apostrophe when writing the workbook (small change) |
| Dependency versions are not pinned | A future library release could change behaviour or bring a vulnerability | Pin exact versions with hashes; scan them in CI |
| No record of who ran the agent | Runs are logged, but not by person | Run it under a service account with the bank's logging and monitoring |
| Retention | Memory keeps history indefinitely | Apply the bank's retention schedule (FINTRAC records: at least five years) and purge after it |
| Model governance | Thresholds are catalogue defaults | Independent validation, model inventory entry and annual review under OSFI E-23; a privacy impact assessment under PIPEDA; an information security review |
