# Getting Started: using the Fraud Detection Agent

This guide is for anyone who wants to try the agent or run it on their own data.

> **Before you start.** This is a portfolio project built on synthetic data for a fictional bank ("Aurora Maple Bank"). It is a working proof of concept, not a finished product. Every flag is a lead for human review, not proof of fraud.

| I want to... | Go to |
|---|---|
| See what it does, without installing anything | [Live project page and dashboard](https://adhyasha.github.io/fraud-detection-agent/) |
| Run it on the demo bank | [Path 1](#path-1-run-it-on-the-demo-bank-about-10-minutes) |
| Run it on my own data | [Path 2](#path-2-run-it-on-your-own-data) |
| Know what a bank would need before using it | [Before real-world use](#before-real-world-use) |

## What you need
- **Python 3.12** ([python.org](https://www.python.org/downloads/)) and **Git** ([git-scm.com](https://git-scm.com/downloads))
- A Windows, macOS or Linux computer. No database and no internet access are needed once it's installed.

## Path 1: Run it on the demo bank (about 10 minutes)
1. **Download the code and install what it needs**
   ```
   git clone https://github.com/adhyasha/fraud-detection-agent
   cd fraud-detection-agent
   pip install -r requirements.txt
   ```
2. **Run the agent**
   ```
   python run.py
   ```
   The first run builds the synthetic bank (500 staff, about 10,000 customers, about 187,000 transactions; roughly 45 seconds). Then it runs every sub-agent and writes the results.
3. **Open the results** in `outputs/reports/`:

   | File | What it is |
   |---|---|
   | `Fraud_Dashboard.html` | Interactive dashboard: double-click to open in any browser |
   | `Fraud_Risk_Assessment.pdf` / `.docx` | Executive report with an analyst appendix |
   | `Fraud_Risk_Workbook.xlsx` | Every finding, score, rule and control, for analysts |

4. **Optional:** measure accuracy against the answer key, and run the test suite:
   ```
   python -m fraud_agent.evaluation.evaluate
   python -m pytest -q
   ```
   The evaluation step is the only code that reads the answer key (`data/ground_truth/`). The detection code never sees it.

## Path 2: Run it on your own data
No code changes are needed. You describe your data in one configuration file.

1. **Export your data as CSV files**, one per table. You don't need every table: a rule whose data is missing is skipped with a warning, and the rest still run.

   | Table | Used by |
   |---|---|
   | `transactions` | All external sub-agents; INT-1; INT-2 |
   | `customers`, `accounts` | Most sub-agents |
   | `employees` | All internal sub-agents and the collusion linker |
   | `account_change_log` | INT-1, INT-2, EXT-1 (contact changes, payees, password resets) |
   | `access_log` | INT-2, INT-5, collusion linker (who looked at which customer) |
   | `teller_cash_log` | INT-1 (teller cash drawers) |
   | `loans`, `loan_change_log` | INT-2, EXT-3 |
   | `employee_trades`, `restricted_list` | INT-5 (insider trading) |
   | `branches` | INT-2 |

   The smallest useful start is `transactions` alone. That turns on the AML sub-agent (structuring, mule accounts, higher-risk jurisdictions) and two payment-fraud rules (card testing, a card used in two countries too close in time). Adding `account_change_log` and `customers` turns on account-takeover and new-payee scam detection.

2. **Map your columns.** Make a config folder and copy both files from `fraud_agent/config/` into it. In `schema_map.yaml`:
   - point `source_dir` at your CSV folder;
   - for each table, set the right-hand side of each line to *your* column name (`standard_name: your_column`);
   - use `value_maps` to translate your codes, for example `"WD": "Cash Withdrawal"`.

   Leave out columns you don't have; optional ones are created empty.

3. **Set your thresholds.** In `thresholds.yaml`, adjust the values to your risk appetite: for example the dormancy period, the structuring band below $10,000, the new-payee window, and the risk tiers. Every rule reads its numbers from here.

4. **Run it**
   ```
   python run.py --data-dir <your CSV folder> --config-dir <your config folder> --out <results folder>
   ```
   The reports are written to `<results folder>/reports/`. Names are masked in every output; people appear by ID and role only.

5. **Review the first list with the people who know the business.** Expect some false positives at first. Tune thresholds in `thresholds.yaml` and re-run; each run takes seconds.

6. **Record what reviewers decided.** The agent keeps a case memory in `<results folder>/memory/`. Add one row per decision to `decisions.csv`:

   | Column | Example |
   |---|---|
   | `entity_id` | E0209 |
   | `decision` | Confirmed fraud, Under investigation, False positive or Cleared |
   | `reason` | Cash-outs were approved estate payouts |
   | `reviewer` | 2L Fraud analyst (a role is enough) |
   | `decided_on` | 2026-12-05 |
   | `review_by` | 2027-03-31 (optional; default 180 days) |

   On the next run, each flag is labelled New, Repeat, Rising, Returned or Reopened. A case marked False positive or Cleared is held back from the review list until its review date, unless new evidence appears. The Case memory tab, the workbook and the report show what changed, the decision log and which rules produce the most false positives. Run with `--no-memory` to start fresh without it.

## Before real-world use
The accuracy figures on the project page (for example, 99.6% of planted fraud found) come from synthetic data that was planted from the same scenario catalogue the rules were written from. They show the pipeline works end to end, not how it will perform on real data.

A bank or credit union would need, at a minimum:
- **Model validation** under OSFI Guideline E-23 (independent review, performance testing on real data, ongoing monitoring)
- **A privacy impact assessment** under PIPEDA and any provincial privacy law
- **An information security review**, and to run the agent inside its own environment, so customer data never leaves it
- **Clear ownership** under the Three Lines model: who reviews flags, who tunes rules, who signs off
- **Human review of every flag** before any action against an employee or a customer

What it does **not** include: live data feeds, full case management, alert workflow, or automated actions. Its case memory is a local decision log and audit trail, not a replacement for a case-management system. Those belong to the bank's existing fraud and AML platforms; the agent's outputs can feed them.

## Licence
MIT. You can use, change and share the code freely, including commercially, as long as you keep the copyright notice. See [LICENSE](../LICENSE). It comes with no warranty.

## Questions or ideas
Open an issue on the [GitHub repository](https://github.com/adhyasha/fraud-detection-agent/issues).
