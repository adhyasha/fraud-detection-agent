"""Collusion linker: connects internal and external findings.

Flags an employee who looked up several customers shortly before each of them
suffered an account takeover (C1-04 / C5-06 / C5-07). Runs after the other
sub-agents and reads their findings from `context["findings"]`.
"""
from __future__ import annotations

import pandas as pd

from .base_agent import BaseAgent, ev, rule

LOOKUPS = ["Profile View", "Customer Search"]


class CollusionLinker(BaseAgent):
    agent_id = "LINK"
    name = "Collusion Linker"
    category = "Linker"
    config_key = "COLLUSION"

    def params(self, scenario_id):  # one rule; thresholds live under LINK-01
        return dict(self.section.get("LINK-01") or {})

    @rule("LINK-R01", "C5-07", "Employee viewed several customers shortly before their account takeover",
          ("access_log", "employees", "customers"))
    def insider_ato_link(self, data, p, ctx):
        f = ctx.get("findings")
        if f is None or not len(f):
            return []
        ato = f[f.scenario_id == "E1-01"][["entity_id", "event_time"]].rename(columns={"entity_id": "customer_id"})
        ato["event_time"] = pd.to_datetime(ato.event_time)
        if not len(ato):
            return []
        days, k = p.get("lookback_days", 14), p.get("min_victims", 3)
        al, emp, cust = data["access_log"], data["employees"], data["customers"]
        v = al[al.event_type.isin(LOOKUPS)].merge(ato, on="customer_id")
        v = v[(v.timestamp < v.event_time) & (v.timestamp >= v.event_time - pd.Timedelta(days=days))]
        v = v.merge(emp[["employee_id", "branch_id", "role"]], on="employee_id")
        v = v.merge(cust[["customer_id", "home_branch_id"]], on="customer_id", how="left")
        out = []
        for e, g in v.groupby("employee_id"):
            victims = g.customer_id.nunique()
            if victims < k:
                continue
            outside = int((g.drop_duplicates("customer_id").home_branch_id != g.branch_id.iloc[0]).sum())
            no_reason = int(g.business_reason.isna().sum())
            out.append(dict(
                entity_type="Employee", entity_id=e, severity="Critical",
                reason=(f"Looked up {victims} customers within {days} days before each suffered an account takeover"
                        f" ({outside} outside the employee's own branch; {no_reason} look-ups with no business reason). "
                        f"Possible insider feeding an external fraud ring (C1-04 / C5-06 / C5-07)."),
                evidence=ev("access_log", g.event_id), event_time=g.timestamp.min(), amount=None,
                customer_id="; ".join(sorted(g.customer_id.unique())), account_id=None))
        return out
