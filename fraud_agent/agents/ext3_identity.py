"""EXT-3 Identity & Applications sub-agent (application fraud by outsiders)."""
from __future__ import annotations

import pandas as pd

from ..core import links
from ..core.derive import implied_gross_income
from .base_agent import BaseAgent, ev, money, rule


class IdentityAgent(BaseAgent):
    agent_id = "EXT-3"
    name = "Identity & Applications"
    category = "External"

    # ---------------------------------------------------------------- E3-01
    @rule("EXT3-R01", "E3-01", "Applicants sharing phone, address or SIN with unrelated people", ("loans", "customers"))
    def synthetic_identity(self, data, p, ctx):
        loans, cust = data["loans"], data["customers"]
        applicants = set(loans.customer_id)
        c = cust[["customer_id", "last_name", "phone", "address", "sin_token"]].copy()
        c["k_last"] = links.norm(c.last_name)
        hits = {}
        for col, label in (("phone", "phone"), ("address", "address"), ("sin_token", "SIN")):
            k = links.norm(c[col])
            ck = c.assign(k=k)[k.notna() & (k != "")]
            ck = ck[ck.k.duplicated(keep=False)]
            grp = ck.groupby("k")
            for key, g in grp:
                if len(g) < p.get("min_group", 2) or g.k_last.nunique() < 2 and label != "SIN":
                    continue
                apps = g[g.customer_id.isin(applicants)]
                if not len(apps):
                    continue
                for cid in apps.customer_id:
                    others = [x for x in g.customer_id if x != cid]
                    hits.setdefault(cid, []).append((label, others))
        out = []
        for cid, shared in hits.items():
            labels = sorted({l for l, _ in shared})
            others = sorted({o for _, os in shared for o in os})
            ln = loans[loans.customer_id == cid]
            sev = "Critical" if "SIN" in labels else "High" if len(others) >= 2 else "Medium"
            out.append(dict(
                entity_type="Customer", entity_id=cid, severity=sev,
                reason=(f"Loan applicant shares {' and '.join(labels)} with {len(others)} other customer(s) with a "
                        f"different surname ({', '.join(others[:5])}); "
                        f"{int(ln.status.isin(['Default', 'Arrears']).sum())} of their {len(ln)} loan(s) are in arrears/default."),
                evidence=ev("loans", ln.loan_id) + ev("customers", [cid]), event_time=ln.application_date.min(),
                amount=ln.approved_amount.sum(), customer_id=cid, account_id=None))
        return out

    # ---------------------------------------------------------------- E3-02
    @rule("EXT3-R02", "E3-02", "Thin credit file with a large loan request", ("loans", "customers"))
    def thin_file(self, data, p, ctx):
        loans, cust = data["loans"], data["customers"]
        x = loans.merge(cust[["customer_id", "credit_history_months", "customer_since"]], on="customer_id", how="left")
        x = x[(x.credit_history_months < p.get("max_history_months", 12)) & (x.requested_amount >= p.get("min_amount", 40000))]
        out = []
        for r in x.itertuples():
            new = pd.notna(r.customer_since) and (r.application_date - r.customer_since).days <= 90
            out.append(dict(
                entity_type="Customer", entity_id=r.customer_id, severity="High" if new else "Medium",
                reason=(f"Requested {money(r.requested_amount)} ({r.product}) with only {r.credit_history_months:.0f} "
                        f"months of credit history" + (", and became a customer less than 90 days earlier" if new else "")
                        + f"; decision: {r.decision}."),
                evidence=ev("loans", r.loan_id), event_time=r.application_date, amount=r.requested_amount,
                customer_id=r.customer_id, account_id=None))
        return out

    # ---------------------------------------------------------------- E3-03
    @rule("EXT3-R03", "E3-03", "Stated income far above income seen in deposits", ("loans", "transactions"))
    def income_mismatch(self, data, p, ctx):
        loans = data["loans"]
        implied = implied_gross_income(data, p.get("net_to_gross", 0.72), p.get("min_payroll_deposits", 3))
        x = loans.assign(implied=loans.customer_id.map(implied)).dropna(subset=["implied"])
        x = x.assign(ratio=x.stated_income_final / x.implied)
        x = x[x.ratio >= p.get("income_ratio", 1.8)]
        return [dict(entity_type="Customer", entity_id=r.customer_id, severity="Critical" if r.ratio >= 3 else "High",
                     reason=(f"Loan {r.loan_id} states income of {money(r.stated_income_final)}, {r.ratio:.1f}x the "
                             f"~{money(r.implied)}/yr implied by the customer's payroll deposits."),
                     evidence=ev("loans", r.loan_id), event_time=r.application_date, amount=r.requested_amount,
                     customer_id=r.customer_id, account_id=None) for r in x.itertuples()]
