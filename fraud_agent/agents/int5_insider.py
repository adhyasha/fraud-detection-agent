"""INT-5 Confidential Information & Insider sub-agent (Category 5)."""
from __future__ import annotations

import pandas as pd

from ..core import links
from ..core.derive import customer_vulnerability
from .base_agent import BaseAgent, ev, rule

LOOKUPS = ["Profile View", "Customer Search"]


class InsiderAgent(BaseAgent):
    agent_id = "INT-5"
    name = "Confidential Info & Insider"
    category = "Internal"

    def _roles(self, data):
        return data["employees"].set_index("employee_id").role

    # ---------------------------------------------------------------- C5-02
    @rule("INT5-R02", "C5-02", "Bulk customer export far above role baseline", ("access_log", "employees"))
    def data_theft(self, data, p, ctx):
        al, roles = data["access_log"], self._roles(data)
        allowed = set(self.general.get("export_roles", []))
        x = al[al.event_type == "Report Export"].assign(role=lambda d: d.employee_id.map(roles))
        x = x[x.role.isin(allowed)]
        q, mult = p.get("role_percentile", 0.99), p.get("multiple", 2.0)
        prefixes = tuple(p.get("removable_device_prefixes", ["USB"]))
        bh = self.general.get("business_hours", [8, 18])
        out = []
        for emp, g in x.groupby("employee_id"):
            peers = x[(x.role == g.role.iloc[0]) & (x.employee_id != emp)].records_count
            limit = peers.quantile(q) * mult if len(peers) >= 20 else float("inf")
            usb = g.device_id.astype(str).str.startswith(prefixes)
            bad = g[(g.records_count > limit) | usb]
            if not len(bad):
                continue
            ah = int(links.after_hours(bad.timestamp, bh).sum())
            n_usb = int(usb[bad.index].sum())
            sev = "Critical" if n_usb or len(bad) >= 3 else "High"
            out.append(dict(
                entity_type="Employee", entity_id=emp, severity=sev,
                reason=(f"{len(bad)} report export(s) of {int(bad.records_count.sum()):,} customer records in total; "
                        f"peers in the same role rarely exceed {peers.quantile(q):,.0f} records per export"
                        + (f"; {n_usb} written to a removable device" if n_usb else "")
                        + (f"; {ah} after hours" if ah else "")
                        + ("; no business reason given" if bad.business_reason.isna().all() else "") + "."),
                evidence=ev("access_log", bad.event_id), event_time=bad.timestamp.min(), amount=None,
                customer_id=None, account_id=None))
        return out

    # ---------------------------------------------------------------- C5-03
    @rule("INT5-R03", "C5-03", "Credit bureau pull with no application or request", ("access_log", "employees"))
    def unauthorized_credit_check(self, data, p, ctx):
        al = data["access_log"]
        x = al[(al.event_type == "Credit Bureau Pull") & al.linked_reference.isna()]
        loans = data.get("loans")
        if loans is not None:  # a pull for a customer with an application that day is still legitimate
            app = loans[["customer_id", "application_date"]].dropna()
            j = x.merge(app, on="customer_id", how="left")
            ok = j[(j.timestamp - j.application_date).abs() <= pd.Timedelta(days=14)].event_id
            x = x[~x.event_id.isin(ok)]
        out = []
        for emp, g in x.groupby("employee_id"):
            n = len(g)
            out.append(dict(
                entity_type="Employee", entity_id=emp, severity="High" if n >= 3 else "Medium",
                reason=(f"{n} credit bureau pull(s) on {g.customer_id.nunique()} customer(s) with no linked loan or card "
                        f"application" + (" and no business reason" if g.business_reason.isna().all() else "") + "."),
                evidence=ev("access_log", g.event_id), event_time=g.timestamp.min(), amount=None,
                customer_id="; ".join(g.customer_id.dropna().unique()[:10]), account_id=None))
        return out

    # ---------------------------------------------------------------- C5-04
    @rule("INT5-R04", "C5-04", "Personal trade in a restricted security before announcement",
          ("employee_trades", "restricted_list"))
    def restricted_trading(self, data, p, ctx):
        tr, rl = data["employee_trades"], data["restricted_list"]
        m = tr.merge(rl, on="ticker")
        end = m.removed_date.fillna(m.announcement_date).fillna(pd.Timestamp.max)
        m = m[(m.timestamp >= m.added_date) & (m.timestamp <= end)]
        out = []
        for r in m.itertuples():
            days = (r.announcement_date - r.timestamp).days if pd.notna(r.announcement_date) else None
            out.append(dict(
                entity_type="Employee", entity_id=r.employee_id,
                severity="Critical" if pd.isna(r.preclearance_id) else "High",
                reason=(f"{r.side} {r.quantity:,.0f} shares of {r.ticker} while it was on the restricted list"
                        + (f" ({r.deal_codename})" if getattr(r, "deal_codename", None) else "")
                        + (f", {days} days before the deal announcement" if days is not None and days >= 0 else "")
                        + ("; no compliance pre-clearance" if pd.isna(r.preclearance_id) else "") + "."),
                evidence=ev("employee_trades", r.trade_id), event_time=r.timestamp,
                amount=(r.quantity or 0) * (r.price or 0), customer_id=None, account_id=None))
        return out

    # ---------------------------------------------------------------- C5-05
    @rule("INT5-R05", "C5-05", "Logins while on leave, after termination, or from two places at once",
          ("access_log", "employees"))
    def credential_sharing(self, data, p, ctx):
        al, emp = data["access_log"], data["employees"]
        lg = al[al.event_type == "Login"].merge(
            emp[["employee_id", "branch_id", "leave_start", "leave_end", "termination_date"]], on="employee_id", how="left")
        day = lg.timestamp.dt.normalize()
        on_leave = (day >= lg.leave_start) & (day <= lg.leave_end)
        after_term = day >= lg.termination_date
        usual = lg.groupby("employee_id").device_id.agg(lambda s: s.mode().iloc[0] if len(s.mode()) else None)
        odd = (lg.device_id != lg.employee_id.map(usual)) & (lg.location.astype(str) != lg.branch_id.astype(str))
        lg = lg.assign(day=day, on_leave=on_leave.fillna(False), after_term=after_term.fillna(False), odd=odd)
        # concurrent: an unusual-device login on a day with another login elsewhere within N hours
        hrs = p.get("concurrent_hours", 12)
        pair = lg.merge(lg[["employee_id", "day", "event_id", "timestamp", "location"]], on=["employee_id", "day"],
                        suffixes=("", "_o"))
        pair = pair[(pair.event_id != pair.event_id_o) & (pair.location != pair.location_o)
                    & ((pair.timestamp - pair.timestamp_o).abs() <= pd.Timedelta(hours=hrs))]
        lg["concurrent"] = lg.event_id.isin(pair.event_id) & lg.odd
        bad = lg[lg.on_leave | lg.after_term | lg.concurrent | lg.odd]
        out = []
        for e, g in bad.groupby("employee_id"):
            nl, nt, nc, no = int(g.on_leave.sum()), int(g.after_term.sum()), int(g.concurrent.sum()), int(g.odd.sum())
            sev = "Critical" if (nl or nt) and no else "High" if (nl or nt or nc) else "Medium"
            parts = []
            if nl:
                parts.append(f"{nl} login(s) while on approved leave")
            if nt:
                parts.append(f"{nt} login(s) after termination")
            if nc:
                parts.append(f"{nc} login(s) from a second location on the same day as a normal login")
            if no:
                parts.append(f"{no} login(s) from an unregistered device away from the home location "
                             f"({', '.join(g.device_id.astype(str).unique()[:3])})")
            out.append(dict(entity_type="Employee", entity_id=e, severity=sev,
                            reason="Possible shared credentials: " + "; ".join(parts) + ".",
                            evidence=ev("access_log", g.event_id), event_time=g.timestamp.min(), amount=None,
                            customer_id=None, account_id=None))
        return out

    # ---------------------------------------------------------------- C5-08
    @rule("INT5-R08", "C5-08", "Bulk look-ups of vulnerable customers outside own book",
          ("access_log", "employees", "customers", "accounts"))
    def customer_profiling(self, data, p, ctx):
        al, emp = data["access_log"], data["employees"]
        vul = customer_vulnerability(data, self.general.get("vulnerable_age", 65), self.general.get("high_balance", 40000))
        x = al[al.event_type.isin(LOOKUPS) & al.customer_id.notna()]
        x = x.merge(emp[["employee_id", "branch_id"]], on="employee_id").merge(vul, on="customer_id", how="left")
        bh = self.general.get("business_hours", [8, 18])
        x = x[(x.home_branch_id != x.branch_id) & x.is_vulnerable.fillna(False).astype(bool)
              & (x.business_reason.isna() | links.after_hours(x.timestamp, bh))]
        x = x.assign(day=x.timestamp.dt.date)
        daily = x.groupby(["employee_id", "day"]).event_id.transform("size")
        x = x[daily >= p.get("min_daily_lookups", 8)]
        out = []
        for e, g in x.groupby("employee_id"):
            days = g.day.nunique()
            out.append(dict(
                entity_type="Employee", entity_id=e, severity="Critical" if days >= 3 else "High",
                reason=(f"Looked up {g.customer_id.nunique()} elderly, high-balance or dormant customers outside their "
                        f"own branch on {days} day(s), with no business reason or after hours "
                        f"(median customer age {g.age.median():.0f})."),
                evidence=ev("access_log", g.event_id), event_time=g.timestamp.min(), amount=None,
                customer_id=None, account_id=None))
        return out

    # ---------------------------------------------------------------- C5-10
    @rule("INT5-R10", "C5-10", "Customer report downloaded by a role with no export entitlement",
          ("access_log", "employees"))
    def information_extraction(self, data, p, ctx):
        al, roles = data["access_log"], self._roles(data)
        allowed = set(self.general.get("export_roles", []))
        x = al[al.event_type == "Report Export"].assign(role=lambda d: d.employee_id.map(roles))
        x = x[~x.role.isin(allowed)]
        out = []
        for e, g in x.groupby("employee_id"):
            out.append(dict(
                entity_type="Employee", entity_id=e, severity="Critical" if len(g) >= 3 else "High",
                reason=(f"{len(g)} customer report download(s) ({int(g.records_count.sum()):,} records) by a "
                        f"{g.role.iloc[0]}, a role not entitled to export customer data."),
                evidence=ev("access_log", g.event_id), event_time=g.timestamp.min(), amount=None,
                customer_id=None, account_id=None))
        return out
