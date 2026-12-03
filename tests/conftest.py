"""Tiny hand-built bank used by the rule tests. No dependency on the generated data."""
from __future__ import annotations

import itertools
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fraud_agent.core.loader import load_config  # noqa: E402
from fraud_agent.core.schema import TABLES, coerce_table, columns  # noqa: E402

T0 = pd.Timestamp("2026-03-02 10:00:00")  # a Monday


class Bank:
    """Builder: a minimal valid bank; tests add the rows that should (or should not) trigger a rule."""

    def __init__(self):
        self.rows = {t: [] for t in TABLES}
        self._ids = {}
        b = self.add
        for bid, region in (("B01", "Toronto"), ("B02", "Ottawa"), ("HQ", "Toronto")):
            b("branches", branch_id=bid, branch_name=bid, city=region, region=region)
        staff = [("E1", "Teller", "B01"), ("E2", "Personal Banker", "B01"), ("E3", "Loan Officer", "B01"),
                 ("E4", "Operations Specialist", "HQ"), ("E5", "Call Centre Agent", "HQ"),
                 ("E6", "Credit Adjudicator", "HQ"), ("E7", "Finance & Accounting", "HQ"),
                 ("E8", "Personal Banker", "B02"), ("E9", "Operations Specialist", "HQ")]
        for i, (eid, role, br) in enumerate(staff):
            b("employees", employee_id=eid, first_name="Emp", last_name=f"Staff{eid}", role=role, branch_id=br,
              status="Active", approval_limit=500_000 if role == "Loan Officer" else 2_000_000 if "Adjud" in role else 5_000,
              phone=f"416-555-90{i:02d}", home_address=f"{i + 1} Staff Street", home_postal="M1M 1M1")
        self.customer("C1")
        self.customer("C2")
        self.customer("C3")
        self.customer("C4")
        self.customer("CE2", last_name="StaffE2", address="2 Staff Street", is_employee=True, employee_id="E2")
        self.customer("REL3", last_name="StaffE3", address="3 Staff Street")   # household of E3
        self.customer("REL4", last_name="StaffE4", address="4 Staff Street")   # household of E4
        for cid, aid, typ in (("C1", "A1", "Chequing"), ("C2", "A2", "Chequing"), ("C4", "ACARD", "Credit Card"),
                              ("CE2", "AE2", "Chequing"), ("REL3", "AREL3", "Chequing"), ("REL4", "AREL4", "Chequing")):
            self.account(aid, cid, typ)
        self.account("ADORM", "C3", "Savings", status="Dormant", last_customer_activity=T0 - pd.Timedelta(days=700),
                     assigned_advisor_id="E8", balance=50_000)

    # ------------------------------------------------------------ builders
    def nid(self, prefix):
        self._ids[prefix] = self._ids.get(prefix, 0) + 1
        return f"{prefix}{self._ids[prefix]:05d}"

    def add(self, table, **kw):
        self.rows[table].append(kw)
        return kw

    def customer(self, cid, **kw):
        row = dict(customer_id=cid, first_name="Cust", last_name=f"Name{cid}", age=40, address=f"{cid} Main St",
                   city="Toronto", postal_code="M2M 2M2", phone=f"416-555-{1000 + len(self.rows['customers']):04d}",
                   email=f"{cid.lower()}@maplemail.ca", sin_token=f"TKN-{cid}", home_branch_id="B01",
                   customer_since=T0 - pd.Timedelta(days=2000), annual_income=60_000, credit_score=720,
                   credit_history_months=120, is_employee=False, employee_id=None)
        row.update(kw)
        return self.add("customers", **row)

    def account(self, aid, cid, typ="Chequing", **kw):
        row = dict(account_id=aid, customer_id=cid, account_type=typ, branch_id="B01", open_date=T0 - pd.Timedelta(days=1500),
                   status="Active", balance=5_000, assigned_advisor_id="E2")
        row.update(kw)
        return self.add("accounts", **row)

    def tx(self, account_id, txn_type, amount, ts, channel="Online", **kw):
        cust = next(a["customer_id"] for a in self.rows["accounts"] if a["account_id"] == account_id)
        credit = txn_type in ("Cash Deposit", "e-Transfer In", "Fee Reversal", "Payroll Deposit", "Wire In")
        row = dict(txn_id=self.nid("T"), account_id=account_id, customer_id=cust, branch_id="B01", txn_type=txn_type,
                   channel=channel, timestamp=ts, amount=amount, direction="Credit" if credit else "Debit",
                   auth_method={"Branch": "ID Verified", "POS": "Chip/Tap"}.get(channel, "Password + MFA"),
                   country="Canada" if channel in ("Branch", "POS") else None)
        row.update(kw)
        return self.add("transactions", **row)

    def change(self, account_id, change_type, ts, **kw):
        cust = next(a["customer_id"] for a in self.rows["accounts"] if a["account_id"] == account_id)
        row = dict(change_id=self.nid("CH"), timestamp=ts, customer_id=cust, account_id=account_id,
                   change_type=change_type, initiated_by="Employee" if kw.get("employee_id") else "Customer",
                   verification_passed=True)
        row.update(kw)
        return self.add("account_change_log", **row)

    def access(self, employee_id, event_type, ts, **kw):
        row = dict(event_id=self.nid("AL"), timestamp=ts, employee_id=employee_id, event_type=event_type,
                   records_count=1, location="B01", device_id=f"WS-{employee_id}", business_reason="Customer Request")
        row.update(kw)
        return self.add("access_log", **row)

    def loan(self, customer_id, officer_id="E3", **kw):
        row = dict(loan_id=self.nid("L"), customer_id=customer_id, product="Personal Loan", branch_id="B01",
                   application_date=T0, officer_id=officer_id, approver_id=officer_id, requested_amount=30_000,
                   approved_amount=30_000, stated_income_initial=60_000, stated_income_final=60_000, credit_score=720,
                   credit_bureau_pulled=True, decision="Approved", decision_date=T0 + pd.Timedelta(days=2),
                   funded_date=T0 + pd.Timedelta(days=4), disbursement_account_owner=customer_id, status="Current",
                   days_past_due=0)
        row.update(kw)
        self.add("loans", **row)
        if row["credit_bureau_pulled"] and kw.get("_no_pull_log") is None:
            self.access(officer_id, "Credit Bureau Pull", row["application_date"] + pd.Timedelta(hours=1),
                        customer_id=customer_id, linked_reference=row["loan_id"], business_reason="Loan Application")
        return row

    def data(self) -> dict[str, pd.DataFrame]:
        out = {}
        for t, rows in self.rows.items():
            cols = list(columns(t))
            df = pd.DataFrame([{k: v for k, v in r.items() if k in cols} for r in rows], columns=cols)
            out[t] = coerce_table(t, df)
        return out


@pytest.fixture
def bank():
    return Bank()


@pytest.fixture(scope="session")
def thresholds():
    return load_config()[1]


def fired(df: pd.DataFrame, entity: str) -> pd.DataFrame:
    return df[df.entity_id == entity]
