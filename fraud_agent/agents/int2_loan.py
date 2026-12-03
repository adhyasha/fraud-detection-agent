"""INT-2 Loan & Mortgage sub-agent (Category 2, internal fraud by lending staff)."""
from __future__ import annotations

import pandas as pd

from ..core import links
from ..core.derive import implied_gross_income
from .base_agent import BaseAgent, ev, money, rule

RATE_FIELDS = ["interest_rate", "balance", "term_months", "amortization", "principal", "approved_amount"]


def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce")


class LoanMortgageAgent(BaseAgent):
    agent_id = "INT-2"
    name = "Loan & Mortgage"
    category = "Internal"

    # ---------------------------------------------------------------- C2-01
    @rule("INT2-R01", "C2-01", "Stated income raised after application without support",
          ("loan_change_log", "loans", "transactions"))
    def income_falsification(self, data, p, ctx):
        lc, loans = data["loan_change_log"], data["loans"]
        inc_pct = p.get("min_increase_pct", 25) / 100
        implied = implied_gross_income(data, p.get("net_to_gross", 0.72))
        c = lc[lc.field.astype(str).str.contains("income", case=False)].copy()
        c["old"], c["new"] = _num(c.old_value), _num(c.new_value)
        c = c[(c.new / c.old - 1) >= inc_pct]
        c = c.merge(loans[["loan_id", "customer_id", "officer_id", "approver_id", "approved_amount", "requested_amount"]],
                    on="loan_id", how="left")
        out = []
        for r in c.itertuples():
            imp = implied.get(r.customer_id)
            ratio = r.new / imp if imp else None
            contradicts = ratio is not None and ratio >= p.get("deposit_ratio", 1.5)
            no_doc = pd.isna(r.document_ref)
            if not (no_doc or contradicts):
                continue
            self_approved = r.employee_id in (r.officer_id, r.approver_id)
            sev = "Critical" if no_doc and contradicts else "High"
            out.append(dict(
                entity_type="Employee", entity_id=r.employee_id, severity=sev,
                reason=(f"Raised stated income on loan {r.loan_id} from {money(r.old)} to {money(r.new)} "
                        f"(+{r.new / r.old - 1:.0%})" + (" with no supporting document" if no_doc else "")
                        + (f"; payroll deposits imply only ~{money(imp)}/yr ({ratio:.1f}x gap)" if contradicts else "")
                        + ("; the same employee originated/approved the loan" if self_approved else "") + "."),
                evidence=ev("loans", r.loan_id) + ev("loan_change_log", r.loan_change_id), event_time=r.timestamp,
                amount=r.approved_amount if pd.notna(r.approved_amount) else r.requested_amount,
                customer_id=r.customer_id, account_id=None))
        return out

    # ---------------------------------------------------------------- C2-02
    @rule("INT2-R02", "C2-02", "Borrower shares an employee's home address or household phone",
          ("loans", "customers", "employees", "accounts"))
    def fictitious_application(self, data, p, ctx):
        loans, cust = data["loans"], data["customers"]
        phones, addrs = links.household_contacts(data)
        own = links.employee_customers(data)
        a = loans.merge(cust[["customer_id", "phone", "address", "customer_since", "last_name"]], on="customer_id", how="left")
        a["k_phone"], a["k_addr"] = links.norm(a.phone), links.norm(a.address)
        hits = pd.concat([a.merge(phones, left_on="k_phone", right_on="key").assign(via="phone"),
                          a.merge(addrs, left_on="k_addr", right_on="key").assign(via="home address")])
        hits = hits.merge(own, on=["customer_id", "employee_id"], how="left", indicator=True)
        hits = hits[hits["_merge"] == "left_only"]  # the employee's own household is not 'fictitious'
        out = []
        new_days = p.get("new_customer_days", 60)
        for (lid, emp), g in hits.groupby(["loan_id", "employee_id"]):
            r = g.iloc[0]
            is_officer = emp in (r.officer_id, r.approver_id)
            new = pd.notna(r.customer_since) and (r.application_date - r.customer_since).days <= new_days
            if not (is_officer or new):
                continue
            sev = "Critical" if is_officer else "High"
            out.append(dict(
                entity_type="Employee", entity_id=r.officer_id if is_officer else emp, severity=sev,
                reason=(f"Applicant {r.customer_id} on loan {lid} ({money(r.requested_amount)}) shares the "
                        f"{' and '.join(sorted(set(g.via)))} of employee {emp}'s household but is not a known household member"
                        + (", and that employee handled the loan" if is_officer else "")
                        + (f"; customer relationship only {(r.application_date - r.customer_since).days} days old" if new else "")
                        + (f"; loan now in {r.status}" if r.status in ("Default", "Arrears") else "") + "."),
                evidence=ev("loans", lid) + ev("customers", r.customer_id), event_time=r.application_date,
                amount=r.approved_amount, customer_id=r.customer_id, account_id=None))
        return out

    # ---------------------------------------------------------------- C2-03
    @rule("INT2-R03", "C2-03", "Loan approved with no credit bureau pull", ("loans", "access_log"))
    def no_credit_check(self, data, p, ctx):
        loans, al = data["loans"], data["access_log"]
        ap = loans[loans.decision == "Approved"]
        pulls = al[al.event_type == "Credit Bureau Pull"]
        by_ref = set(pulls.linked_reference.dropna())
        m = ap.merge(pulls[["customer_id", "timestamp"]], on="customer_id", how="left")
        near = m[(m.timestamp >= m.application_date - pd.Timedelta(days=30))
                 & (m.timestamp <= m.decision_date.fillna(m.application_date) + pd.Timedelta(days=1))].loan_id
        miss = ap[(ap.credit_bureau_pulled.astype("boolean").eq(False).fillna(False).astype(bool))
                  | (~ap.loan_id.isin(by_ref) & ~ap.loan_id.isin(near))]
        return [dict(entity_type="Employee", entity_id=r.approver_id if pd.notna(r.approver_id) else r.officer_id,
                     severity="High",
                     reason=(f"Loan {r.loan_id} ({r.product}, {money(r.approved_amount)}) was approved with no credit "
                             f"bureau pull recorded for the applicant around the application date."),
                     evidence=ev("loans", r.loan_id), event_time=r.application_date, amount=r.approved_amount,
                     customer_id=r.customer_id, account_id=None) for r in miss.itertuples()]

    @rule("INT2-R03B", "C2-03", "Loan approved above the approver's authority limit", ("loans", "employees"))
    def above_authority(self, data, p, ctx):
        loans, emp = data["loans"], data["employees"]
        lim = emp.set_index("employee_id").approval_limit
        ap = loans[(loans.decision == "Approved") & loans.approver_id.notna()].copy()
        ap["limit"] = ap.approver_id.map(lim)
        bad = ap[ap.limit.notna() & (ap.approved_amount > ap.limit)]
        return [dict(entity_type="Employee", entity_id=r.approver_id, severity="High",
                     reason=(f"Approved loan {r.loan_id} for {money(r.approved_amount)}, above their authority limit "
                             f"of {money(r.limit)}."),
                     evidence=ev("loans", r.loan_id), event_time=r.decision_date, amount=r.approved_amount,
                     customer_id=r.customer_id, account_id=None) for r in bad.itertuples()]

    # ---------------------------------------------------------------- C2-04
    @rule("INT2-R04", "C2-04", "Borrower pays the loan officer's household after funding",
          ("loans", "transactions", "customers", "employees", "accounts"))
    def kickback_payment(self, data, p, ctx):
        loans, tx = data["loans"], data["transactions"]
        days = p.get("kickback_days", 60)
        ea = links.employee_accounts(data)
        ap = loans[loans.funded_date.notna()]
        d = tx[(tx.direction == "Debit") & tx.counterparty_account.isin(ea.account_id)]
        m = ap.merge(d[["txn_id", "customer_id", "counterparty_account", "timestamp", "amount"]], on="customer_id")
        m = m[(m.timestamp >= m.funded_date) & (m.timestamp <= m.funded_date + pd.Timedelta(days=days))]
        m = m.merge(ea[["account_id", "employee_id", "relation"]], left_on="counterparty_account", right_on="account_id")
        m = m[m.employee_id.eq(m.officer_id) | m.employee_id.eq(m.approver_id)]
        return [dict(entity_type="Employee", entity_id=r.employee_id, severity="Critical",
                     reason=(f"Borrower {r.customer_id} sent {money(r.amount)} to the employee's {r.relation} account "
                             f"{r.counterparty_account} {(r.timestamp - r.funded_date).days} days after loan {r.loan_id} "
                             f"({money(r.approved_amount)}) handled by this employee was funded."),
                     evidence=ev("transactions", r.txn_id) + ev("loans", r.loan_id), event_time=r.timestamp,
                     amount=r.amount, customer_id=r.customer_id, account_id=None) for r in m.itertuples()]

    @rule("INT2-R04B", "C2-04", "Officer's approved loans default far above the bank average", ("loans",))
    def default_concentration(self, data, p, ctx):
        ap = data["loans"][data["loans"].decision == "Approved"]
        bank = (ap.status == "Default").mean()
        g = ap.groupby("officer_id").agg(n=("loan_id", "size"), d=("status", lambda s: (s == "Default").sum()))
        g["rate"] = g.d / g.n
        bad = g[(g.d >= p.get("min_defaults", 3)) & (g.rate >= p.get("default_rate_multiple", 3.0) * bank)]
        out = []
        for emp, r in bad.iterrows():
            ids = ap[(ap.officer_id == emp) & (ap.status == "Default")].loan_id
            out.append(dict(entity_type="Employee", entity_id=emp, severity="Medium",
                            reason=(f"{int(r.d)} of {int(r.n)} loans originated by this officer defaulted ({r.rate:.0%}) "
                                    f"vs a bank average of {bank:.1%}, a pattern seen with borrower collusion."),
                            evidence=ev("loans", ids), event_time=None, amount=None, customer_id=None, account_id=None))
        return out

    # ---------------------------------------------------------------- C2-05
    @rule("INT2-R05", "C2-05", "Inflated appraisals concentrated on one officer-appraiser pair",
          ("loans", "branches"))
    def valuation_manipulation(self, data, p, ctx):
        loans, br = data["loans"], data["branches"]
        x = loans[loans.property_value.notna()].merge(br[["branch_id", "region"]], on="branch_id", how="left")
        x["area"] = x.region.fillna(x.property_postal_fsa)
        x["median"] = x.groupby("area").property_value.transform("median")
        x["ratio"] = x.property_value / x["median"]
        hi = x[x.ratio >= p.get("value_to_median", 1.35)]
        k = p.get("min_pair_loans", 3)
        out = []
        for (off, apr), g in hi.groupby(["officer_id", "appraiser_id"]):
            if len(g) < k:
                continue
            brokers = g.broker_id.dropna()
            out.append(dict(
                entity_type="Employee", entity_id=off, severity="Critical" if len(g) >= 2 * k else "High",
                reason=(f"{len(g)} property valuations by appraiser {apr} on this officer's loans were "
                        f"{g.ratio.min():.2f}-{g.ratio.max():.2f}x the area median"
                        + (f"; most came through broker {brokers.mode().iloc[0]}" if len(brokers) else "")
                        + f"; {int((g.status == 'Default').sum())} have defaulted."),
                evidence=ev("loans", g.loan_id), event_time=g.application_date.min(), amount=g.approved_amount.sum(),
                customer_id=None, account_id=None))
        return out

    # ---------------------------------------------------------------- C2-06
    @rule("INT2-R06", "C2-06", "Loan rate/balance changed without a second approver", ("loan_change_log", "employees"))
    def unauthorized_modification(self, data, p, ctx):
        lc, emp = data["loan_change_log"], data["employees"]
        roles = emp.set_index("employee_id").role
        credit = set(self.general.get("credit_roles", []))
        c = lc[lc.field.isin(RATE_FIELDS) & lc.second_approver_id.isna()]
        out = []
        for r in c.itertuples():
            role = roles.get(r.employee_id, "unknown role")
            outside = role not in credit
            out.append(dict(
                entity_type="Employee", entity_id=r.employee_id, severity="Critical" if outside else "High",
                reason=(f"Changed {r.field} on loan {r.loan_id} from {r.old_value} to {r.new_value} with no second "
                        f"approver" + (" or supporting document" if pd.isna(r.document_ref) else "")
                        + (f"; the employee's role ({role}) is outside the credit function" if outside else "") + "."),
                evidence=ev("loan_change_log", r.loan_change_id), event_time=r.timestamp, amount=None,
                customer_id=None, account_id=None))
        return out

    # ---------------------------------------------------------------- C2-07
    @rule("INT2-R07", "C2-07", "Loan proceeds paid to someone other than the borrower", ("loans", "customers", "accounts"))
    def disbursement_fraud(self, data, p, ctx):
        loans = data["loans"]
        allowed = set(p.get("allowed_owners", ["Lawyer Trust Account"]))
        ap = loans[loans.disbursement_account_owner.notna()]
        bad = ap[(ap.disbursement_account_owner != ap.customer_id) & ~ap.disbursement_account_owner.isin(allowed)]
        ec = links.employee_customers(data)
        out = []
        for r in bad.itertuples():
            l = ec[(ec.customer_id == r.disbursement_account_owner) & ec.employee_id.isin([r.officer_id, r.approver_id])]
            out.append(dict(
                entity_type="Employee", entity_id=r.officer_id, severity="Critical" if len(l) else "High",
                reason=(f"Loan {r.loan_id} ({money(r.approved_amount)}) was paid into account {r.disbursement_account_id} "
                        f"owned by {r.disbursement_account_owner}, not the borrower {r.customer_id}"
                        + (f"; that owner is the {l.relation.iloc[0]} of the loan officer" if len(l) else "") + "."),
                evidence=ev("loans", r.loan_id), event_time=r.funded_date, amount=r.approved_amount,
                customer_id=r.customer_id, account_id=r.disbursement_account_id))
        return out

    # ---------------------------------------------------------------- C2-09
    @rule("INT2-R09", "C2-09", "Credit limit raised by staff outside credit or with no request",
          ("account_change_log", "employees"))
    def credit_limit_manipulation(self, data, p, ctx):
        ch, emp = data["account_change_log"], data["employees"]
        roles = emp.set_index("employee_id").role
        credit = set(self.general.get("credit_roles", []))
        c = ch[(ch.change_type == "Credit Limit Change") & ch.employee_id.notna()]
        out = []
        for r in c.itertuples():
            role = roles.get(r.employee_id, "unknown role")
            outside, no_req = role not in credit, pd.isna(r.request_ticket)
            if not (outside or no_req):
                continue
            out.append(dict(
                entity_type="Employee", entity_id=r.employee_id, severity="Critical" if outside and no_req else "High",
                reason=(f"Raised the credit limit on {r.account_id} from {r.old_value} to {r.new_value}"
                        + (f" although their role ({role}) has no credit authority" if outside else "")
                        + (", with no customer request or credit review on file" if no_req else "") + "."),
                evidence=ev("account_change_log", r.change_id), event_time=r.timestamp, amount=_num(pd.Series([r.new_value])).iloc[0],
                customer_id=r.customer_id, account_id=r.account_id))
        return out

    # ---------------------------------------------------------------- C2-10
    @rule("INT2-R10", "C2-10", "Repeated payment deferrals with no second approver", ("loan_change_log", "loans"))
    def concealed_default(self, data, p, ctx):
        lc, loans = data["loan_change_log"], data["loans"]
        c = lc[lc.field.astype(str).str.contains("due", case=False) & lc.second_approver_id.isna()]
        st = loans.set_index("loan_id")
        out = []
        for (lid, emp), g in c.groupby(["loan_id", "employee_id"]):
            if len(g) < p.get("min_deferrals", 2):
                continue
            status = st.status.get(lid)
            out.append(dict(
                entity_type="Employee", entity_id=emp, severity="Critical" if status == "Current" else "High",
                reason=(f"Pushed the due date on loan {lid} forward {len(g)} times with no second approver or "
                        f"document" + (f"; the loan now shows as '{status}', hiding the arrears" if status == "Current" else "")
                        + "."),
                evidence=ev("loan_change_log", g.loan_change_id), event_time=g.timestamp.min(), amount=None,
                customer_id=st.customer_id.get(lid), account_id=None))
        return out
