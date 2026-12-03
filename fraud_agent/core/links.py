"""Relationship helpers shared by sub-agents: who owns which account, and which
customers and accounts are linked to an employee (own or same-household).

A household link is a customer with the same surname and home address as an
employee. It is a lead, not proof of a family relationship.
"""
from __future__ import annotations

import pandas as pd


def _norm(s: pd.Series) -> pd.Series:
    return s.astype("string").str.lower().str.replace(r"[^a-z0-9]", "", regex=True)


def employee_customers(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """customer_id, employee_id, relation ('own' or 'household')."""
    cust, emp = data["customers"], data["employees"]
    own = cust.loc[cust.employee_id.notna(), ["customer_id", "employee_id"]].assign(relation="own")
    e = emp[["employee_id", "last_name", "home_address"]].dropna()
    e = e.assign(k_last=_norm(e.last_name), k_addr=_norm(e.home_address))
    c = cust[["customer_id", "last_name", "address"]].dropna()
    c = c.assign(k_last=_norm(c.last_name), k_addr=_norm(c.address))
    hh = c.merge(e[["employee_id", "k_last", "k_addr"]], on=["k_last", "k_addr"])[["customer_id", "employee_id"]]
    hh = hh[~hh.customer_id.isin(own.customer_id)].assign(relation="household")
    return pd.concat([own, hh], ignore_index=True).drop_duplicates(["customer_id", "employee_id"])


def employee_accounts(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """account_id, customer_id, employee_id, relation for accounts owned by staff or their households."""
    links = employee_customers(data)
    acc = data["accounts"][["account_id", "customer_id"]]
    return acc.merge(links, on="customer_id")


def account_owner(data: dict[str, pd.DataFrame]) -> pd.Series:
    acc = data["accounts"]
    return acc.set_index("account_id").customer_id


def household_contacts(data: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(phones, addresses) known for each employee's own household: columns key, employee_id."""
    emp, cust = data["employees"], data["customers"]
    links = employee_customers(data)
    hh = cust.drop(columns=["employee_id"], errors="ignore").merge(links, on="customer_id")
    phones = pd.concat([emp[["phone", "employee_id"]], hh[["phone", "employee_id"]]]).dropna()
    phones = phones.assign(key=_norm(phones.phone))[["key", "employee_id"]].drop_duplicates()
    addrs = pd.concat([emp[["home_address", "employee_id"]].rename(columns={"home_address": "a"}),
                       hh[["address", "employee_id"]].rename(columns={"address": "a"})]).dropna()
    addrs = addrs.assign(key=_norm(addrs.a))[["key", "employee_id"]].drop_duplicates()
    return phones, addrs


def norm(s: pd.Series) -> pd.Series:
    return _norm(s)


def after_hours(ts: pd.Series, business_hours: list[int]) -> pd.Series:
    h = ts.dt.hour + ts.dt.minute / 60
    return (h < business_hours[0]) | (h >= business_hours[1]) | (ts.dt.day_of_week >= 5)
