"""Generate the synthetic Aurora Maple Bank dataset (fictional) with planted fraud.

Usage:
    python -m fraud_agent.data_gen.generate                # full size (~10k customers)
    python -m fraud_agent.data_gen.generate --scale 0.2    # quick test

Writes:
    data/synthetic/*.csv              tables the agent analyses
    data/ground_truth/fraud_labels.csv answer key (never read by the agent)
    data/data_dictionary.csv
    outputs/Phase2_Synthetic_Data_Review.xlsx
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import pandas as pd

from .baseline import Baseline
from .scenarios import Injector

ROOT = Path(__file__).resolve().parents[2]

TABLE_INFO = {
    "branches": "40 fictional Ontario branches plus head office",
    "employees": "Staff master: role, branch, manager, status, leave, approval limit, home address/phone (HR view)",
    "customers": "Customer master (synthetic people): demographics, contact details, SIN token, credit profile",
    "accounts": "Deposit, card and credit accounts, incl. dormant status and assigned advisor",
    "transactions": "All money movement for 12 months (Dec 2025 - Nov 2026), incl. staff-processed items",
    "teller_cash_log": "Branch cash: amount on the customer's slip vs amount posted, and end-of-day drawer result",
    "account_change_log": "Changes to contact details, payees, limits, instructions, passwords and dormant status",
    "access_log": "Employee system activity: logins, profile views, searches, credit pulls and report exports",
    "loans": "Loan and mortgage applications, decisions, appraisals, brokers and disbursements",
    "loan_change_log": "Edits to loans after application: income, rate, balance, due date, with approvals",
    "employee_trades": "Employees' personal securities trades (fictional tickers)",
    "restricted_list": "Securities restricted because of confidential deals (fictional)",
}

COLUMN_INFO = {
    "processed_by": "Employee who keyed the transaction (blank for self-service channels)",
    "approved_by": "Supervisor who approved it, when approval applies",
    "reference_ticket": "Customer request / CRM ticket number supporting the action",
    "auth_method": "How the customer was authenticated (ID Verified, Chip & PIN, Password + MFA, ...)",
    "reversed_txn_id": "For reversals: the transaction that was reversed",
    "slip_amount": "Cash amount on the customer's deposit/withdrawal slip",
    "posted_amount": "Amount the teller posted to the account",
    "variance": "slip_amount minus posted_amount",
    "drawer_balanced_eod": "Whether the teller's cash drawer balanced at end of day",
    "initiated_by": "Customer (self-service) or Employee",
    "request_ticket": "Customer request supporting an employee-made change",
    "verification_passed": "Whether the caller/customer passed identity verification",
    "business_reason": "Reason code entered for accessing the record (blank = none given)",
    "linked_reference": "Application or request the access relates to (e.g. loan ID)",
    "records_count": "Number of customer records in the view or export",
    "stated_income_initial": "Income stated on the original application",
    "stated_income_final": "Income on file at decision time",
    "second_approver_id": "Second person who approved the change (four-eyes control)",
    "document_ref": "Supporting document reference",
    "sin_token": "Tokenized SIN (never a real number)",
    "last_customer_activity": "Last customer-initiated activity (dormant accounts)",
    "preclearance_id": "Compliance pre-clearance for the personal trade",
    "ltv": "Loan-to-value ratio",
    "status": "Record status (account: Active/Dormant; loan: Current/Arrears/Default/Declined; employee: Active/Terminated)",
}


def data_dictionary(tables):
    rows = []
    for name, df in tables.items():
        for col in df.columns:
            sample = df[col].dropna()
            rows.append(dict(table=name, column=col, dtype=str(df[col].dtype),
                             description=COLUMN_INFO.get(col, col.replace("_", " ").capitalize()),
                             example=str(sample.iloc[0])[:60] if len(sample) else "",
                             null_pct=round(df[col].isna().mean() * 100, 1)))
    return pd.DataFrame(rows)


def review_workbook(tables, labels, dd, path):
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        overview = pd.DataFrame([dict(table=k, rows=len(v), columns=len(v.columns), description=TABLE_INFO.get(k, ""))
                                 for k, v in tables.items()])
        overview.to_excel(xw, sheet_name="Overview", index=False)
        mix = (labels.groupby(["sub_agent", "scenario_id", "scenario_name"])
               .agg(records=("label_id", "count"), employees=("employee_id", "nunique"), customers=("customer_id", "nunique"),
                    amount=("amount", "sum"))
               .reset_index())
        mix.to_excel(xw, sheet_name="Planted fraud mix", index=False)
        emp = tables["employees"].set_index("employee_id")
        insiders = (labels.dropna(subset=["employee_id"]).groupby("employee_id")
                    .agg(scenarios=("scenario_id", lambda s: ", ".join(sorted(set(s)))), records=("label_id", "count"))
                    .reset_index())
        insiders.insert(1, "role", insiders.employee_id.map(emp.role))
        insiders.insert(2, "branch_id", insiders.employee_id.map(emp.branch_id))
        insiders.to_excel(xw, sheet_name="Planted insiders", index=False)
        dd.to_excel(xw, sheet_name="Data dictionary", index=False)
        for name, df in tables.items():
            df.head(200).to_excel(xw, sheet_name=f"Sample - {name}"[:31], index=False)
        for ws in xw.book.worksheets:
            for col in ws.columns:
                width = max(len(str(c.value or "")) for c in col[:50])
                ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 60)
            ws.freeze_panes = "A2"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--out", default=str(ROOT / "data"))
    ap.add_argument("--review", default=str(ROOT / "outputs" / "Data_Review.xlsx"))
    a = ap.parse_args(argv)
    t0 = time.time()
    base = Baseline(a.seed, a.scale)
    base.build()
    print(f"baseline built in {time.time() - t0:.0f}s")
    tables, labels = Injector(base, a.seed + 1).run()
    tables = {k: v for k, v in tables.items()}
    out = Path(a.out)
    (out / "synthetic").mkdir(parents=True, exist_ok=True)
    (out / "ground_truth").mkdir(parents=True, exist_ok=True)
    for k, df in tables.items():
        df.to_csv(out / "synthetic" / f"{k}.csv", index=False)
    labels.to_csv(out / "ground_truth" / "fraud_labels.csv", index=False)
    dd = data_dictionary(tables)
    dd.to_csv(out / "data_dictionary.csv", index=False)
    Path(a.review).parent.mkdir(parents=True, exist_ok=True)
    review_workbook(tables, labels, dd, Path(a.review))
    summary = {"seed": a.seed, "scale": a.scale, "rows": {k: len(v) for k, v in tables.items()},
               "labels": len(labels), "scenarios": int(labels.scenario_id.nunique()),
               "insiders": int(labels.employee_id.nunique()), "seconds": round(time.time() - t0)}
    (out / "generation_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
