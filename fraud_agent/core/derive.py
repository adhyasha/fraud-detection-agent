"""Derived values used by several sub-agents (computed from the mapped data only)."""
from __future__ import annotations

import pandas as pd

OUTFLOW_TYPES = ["e-Transfer Out", "Wire Out", "Bill Payment", "Internal Transfer", "Cash Withdrawal"]


def implied_gross_income(data: dict[str, pd.DataFrame], net_to_gross: float = 0.72, min_deposits: int = 3) -> pd.Series:
    """Annual gross income implied by payroll deposits (assumes monthly pay), by customer_id."""
    tx = data["transactions"]
    pay = tx[tx.txn_type == "Payroll Deposit"]
    g = pay.groupby("customer_id").amount.agg(["size", "mean"])
    g = g[g["size"] >= min_deposits]
    return (g["mean"] * 12 / net_to_gross).rename("implied_income")


def device_first_seen(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """First time each (customer_id, device_id) pair appears in transactions or account changes."""
    parts = []
    tx = data["transactions"]
    parts.append(tx.loc[tx.device_id.notna(), ["customer_id", "device_id", "timestamp"]])
    if "account_change_log" in data:
        ch = data["account_change_log"]
        parts.append(ch.loc[ch.device_id.notna(), ["customer_id", "device_id", "timestamp"]])
    d = pd.concat(parts, ignore_index=True)
    return d.groupby(["customer_id", "device_id"], as_index=False).timestamp.min().rename(columns={"timestamp": "first_seen"})


def customer_vulnerability(data: dict[str, pd.DataFrame], age: int, high_balance: float) -> pd.DataFrame:
    """customer_id, age, home_branch_id, is_vulnerable (elderly, high balance or dormant account)."""
    cust = data["customers"][["customer_id", "age", "home_branch_id"]].copy()
    acc = data["accounts"]
    agg = acc.groupby("customer_id").agg(max_balance=("balance", "max"),
                                         any_dormant=("status", lambda s: (s == "Dormant").any()))
    cust = cust.merge(agg, left_on="customer_id", right_index=True, how="left")
    cust["is_vulnerable"] = (cust.age >= age) | (cust.max_balance >= high_balance) | cust.any_dormant.fillna(False).astype(bool)
    return cust
