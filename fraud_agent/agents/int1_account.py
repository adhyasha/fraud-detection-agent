"""INT-1 Account & Transaction sub-agent (Category 1, internal fraud by staff)."""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from ..core import links
from ..core.derive import OUTFLOW_TYPES, device_first_seen
from .base_agent import BaseAgent, ev, money, rule

CASH_OUT = ["Cash Withdrawal", "Internal Transfer", "Wire Out", "e-Transfer Out", "Bill Payment"]


def _join(values, limit=10) -> str:
    v = list(dict.fromkeys(x for x in values if pd.notna(x)))
    return "; ".join(v[:limit]) + (f" (+{len(v) - limit} more)" if len(v) > limit else "")


class AccountTransactionAgent(BaseAgent):
    agent_id = "INT-1"
    name = "Account & Transaction"
    category = "Internal"

    # ---------------------------------------------------------------- C1-01
    @rule("INT1-R01", "C1-01", "Staff-keyed cash-out with no customer authentication", ("transactions",))
    def unauthorized_withdrawal(self, data, p, ctx):
        tx = data["transactions"]
        ok = self.general.get("accepted_branch_auth", ["ID Verified", "Chip & PIN", "Chip/Tap"])
        override = (tx.auth_method == "Supervisor Override") & tx.approved_by.notna()
        m = ((tx.channel == "Branch") & tx.processed_by.notna() & (tx.direction == "Debit")
             & tx.txn_type.isin(CASH_OUT) & ~tx.auth_method.isin(ok) & ~override)
        out = []
        for emp, g in tx[m].groupby("processed_by"):
            n, cust = len(g), g.customer_id.nunique()
            out.append(dict(
                entity_type="Employee", entity_id=emp, severity="Critical" if n >= 3 else "High",
                reason=(f"Processed {n} branch cash-out(s) totalling {money(g.amount.sum())} from {cust} customer "
                        f"account(s) with no customer ID verification and no supervisor override "
                        f"(auth recorded as '{g.auth_method.iloc[0]}')."),
                evidence=ev("transactions", g.txn_id), event_time=g.timestamp.min(), amount=g.amount.sum(),
                customer_id=_join(g.customer_id), account_id=_join(g.account_id)))
        return out

    # ---------------------------------------------------------------- C1-02
    @rule("INT1-R02", "C1-02", "Dormant account reactivated by staff, then funds removed",
          ("account_change_log", "accounts", "transactions"))
    def dormant_manipulation(self, data, p, ctx):
        ch, acc, tx = data["account_change_log"], data["accounts"], data["transactions"]
        months, days, hrs = p.get("dormant_months", 12), p.get("outflow_days", 7), p.get("prior_view_hours", 24)
        r = ch[(ch.change_type == "Account Reactivation") & ch.employee_id.notna()]
        r = r.merge(acc[["account_id", "status", "last_customer_activity", "assigned_advisor_id", "balance"]],
                    on="account_id", how="left")
        idle = (r.timestamp - r.last_customer_activity).dt.days >= months * 30.4
        r = r[idle | (r.status == "Dormant") | (r.old_value.astype(str) == "Dormant")]
        al = data.get("access_log")
        out = []
        for c in r.itertuples():
            w = tx[(tx.account_id == c.account_id) & (tx.direction == "Debit") & (tx.timestamp >= c.timestamp)
                   & (tx.timestamp <= c.timestamp + pd.Timedelta(days=days))]
            views = pd.DataFrame()
            if al is not None:
                views = al[(al.employee_id == c.employee_id) & (al.customer_id == c.customer_id)
                           & (al.timestamp <= c.timestamp) & (al.timestamp >= c.timestamp - pd.Timedelta(hours=hrs))]
            not_adv = c.assigned_advisor_id != c.employee_id
            no_ticket = pd.isna(c.request_ticket)
            if not (len(w) or not_adv or no_ticket):
                continue
            sev = "Critical" if len(w) and not_adv else "High" if len(w) else "Medium"
            idle_m = (c.timestamp - c.last_customer_activity).days / 30.4 if pd.notna(c.last_customer_activity) else None
            reason = (f"Reactivated dormant account {c.account_id}"
                      + (f" (no customer activity for {idle_m:.0f} months)" if idle_m else "")
                      + (" although not the assigned advisor" if not_adv else "")
                      + (", with no customer request on file" if no_ticket else "")
                      + (f"; viewed the profile {len(views)} time(s) in the {hrs}h before" if len(views) else "")
                      + (f"; {len(w)} debit(s) totalling {money(w.amount.sum())} left the account within {days} days."
                         if len(w) else "."))
            out.append(dict(entity_type="Employee", entity_id=c.employee_id, severity=sev, reason=reason,
                            evidence=ev("account_change_log", c.change_id) + ev("access_log", views.get("event_id", []))
                            + ev("transactions", w.txn_id),
                            event_time=c.timestamp, amount=w.amount.sum(), customer_id=c.customer_id, account_id=c.account_id))
        return out

    # ---------------------------------------------------------------- C1-03
    @rule("INT1-R03", "C1-03", "Transfer instruction redirected by staff", ("account_change_log", "transactions", "accounts"))
    def instruction_change(self, data, p, ctx):
        ch, tx, acc = data["account_change_log"], data["transactions"], data["accounts"]
        days = p.get("followup_days", 45)
        known = set(acc.account_id)
        owner = links.account_owner(data)
        emp_acc = links.employee_accounts(data)
        r = ch[(ch.change_type == "Transfer Instruction Change") & ch.employee_id.notna()]
        out = []
        for c in r.itertuples():
            toks = [t for t in re.findall(r"[A-Za-z0-9\-]+", str(c.new_value)) if t in known and t != c.account_id]
            dest = toks[0] if toks else None
            pays = tx[(tx.account_id == c.account_id) & (tx.direction == "Debit") & (tx.timestamp >= c.timestamp)
                      & (tx.timestamp <= c.timestamp + pd.Timedelta(days=days))]
            if dest:
                pays = pays[pays.counterparty_account == dest]
            link = emp_acc[(emp_acc.account_id == dest)] if dest else emp_acc.iloc[0:0]
            own_link = link[link.employee_id == c.employee_id]
            third_party = dest is not None and owner.get(dest) != c.customer_id
            no_ticket = pd.isna(c.request_ticket)
            if not (len(own_link) or (third_party and no_ticket) or (third_party and len(pays))):
                continue
            sev = "Critical" if len(own_link) else "High" if (third_party and len(pays)) else "Medium"
            rel = f" ({own_link.relation.iloc[0]} account of this employee)" if len(own_link) else \
                (f" (linked to employee {link.employee_id.iloc[0]})" if len(link) else "")
            out.append(dict(
                entity_type="Employee", entity_id=c.employee_id, severity=sev,
                reason=(f"Changed the standing transfer on {c.account_id} to send funds to {dest or 'a new account'}{rel}"
                        + (", owned by a different customer" if third_party else "")
                        + (", with no customer request on file" if no_ticket else "")
                        + (f"; {len(pays)} payment(s) totalling {money(pays.amount.sum())} followed within {days} days."
                           if len(pays) else ".")),
                evidence=ev("account_change_log", c.change_id) + ev("transactions", pays.txn_id),
                event_time=c.timestamp, amount=pays.amount.sum(), customer_id=c.customer_id, account_id=c.account_id))
        return out

    # ---------------------------------------------------------------- C1-05
    @rule("INT1-R05", "C1-05", "Contact details changed by staff without verification, then money moved",
          ("account_change_log", "transactions", "customers"))
    def contact_change(self, data, p, ctx):
        ch, tx, cust = data["account_change_log"], data["transactions"], data["customers"]
        hrs, min_out, rare = p.get("followup_hours", 72), p.get("min_outflow", 1000), p.get("rare_domain_share", 0.005)
        dom = cust.email.dropna().astype(str).str.split("@").str[-1].str.lower()
        share = dom.value_counts(normalize=True)
        first = device_first_seen(data)
        r = ch[ch.change_type.isin(["Email Change", "Phone Change"]) & ch.employee_id.notna()]
        r = r.assign(unverified=r.verification_passed.astype("boolean").eq(False).fillna(False).astype(bool))
        r = r[r.unverified | r.request_ticket.isna()]
        out = []
        for c in r.itertuples():
            w = tx[(tx.customer_id == c.customer_id) & (tx.direction == "Debit") & tx.txn_type.isin(OUTFLOW_TYPES)
                   & (tx.timestamp >= c.timestamp) & (tx.timestamp <= c.timestamp + pd.Timedelta(hours=hrs))
                   & (tx.amount >= min_out)]
            if len(w):
                f = first[first.customer_id == c.customer_id].set_index("device_id").first_seen
                new_dev = w.device_id.map(f) >= c.timestamp
                w = w[new_dev.fillna(False) | w.device_id.isna()]
            unverified = c.unverified
            if not (unverified or len(w)):
                continue
            d = str(c.new_value).split("@")[-1].lower() if c.change_type == "Email Change" else None
            rare_dom = d is not None and share.get(d, 0) < rare
            sev = "Critical" if unverified and len(w) else "High" if (unverified or len(w)) else "Medium"
            out.append(dict(
                entity_type="Employee", entity_id=c.employee_id, severity=sev,
                reason=(f"{c.change_type} on {c.customer_id} made by staff via {c.channel}"
                        + (" although the caller failed identity verification" if unverified else "")
                        + (" with no customer request ticket" if pd.isna(c.request_ticket) else "")
                        + (f"; new e-mail domain '{d}' is rare at this bank" if rare_dom else "")
                        + (f"; {len(w)} outflow(s) totalling {money(w.amount.sum())} from a new device within {hrs}h."
                           if len(w) else ".")),
                evidence=ev("account_change_log", c.change_id) + ev("transactions", w.txn_id),
                event_time=c.timestamp, amount=w.amount.sum(), customer_id=c.customer_id, account_id=c.account_id))
        return out

    # ---------------------------------------------------------------- C1-06
    @rule("INT1-R06", "C1-06", "Teller posts less cash than the customer handed over", ("teller_cash_log",))
    def teller_skimming(self, data, p, ctx):
        t = data["teller_cash_log"]
        balanced = t.drawer_balanced_eod.astype("boolean").fillna(False).astype(bool)
        short = t[((t.slip_amount - t.posted_amount) > 0) & balanced
                  & (t.txn_type.fillna("Cash Deposit") == "Cash Deposit")]
        out = []
        for emp, g in short.groupby("teller_id"):
            n = len(g)
            if n < p.get("min_events", 2):
                continue
            gap = (g.slip_amount - g.posted_amount).sum()
            out.append(dict(
                entity_type="Employee", entity_id=emp, severity="Critical" if n >= p.get("critical_events", 5) else "High",
                reason=(f"{n} cash deposit(s) where the customer's slip exceeded the amount posted (total shortfall "
                        f"{money(gap)}), yet the teller's drawer balanced each day. Honest keying errors leave the "
                        f"drawer over, so the difference was likely pocketed."),
                evidence=ev("teller_cash_log", g.cash_log_id), event_time=g.timestamp.min(), amount=gap,
                customer_id=None, account_id=None))
        return out

    # ---------------------------------------------------------------- C1-07
    @rule("INT1-R07", "C1-07", "Unapproved or late reversals of customer transactions", ("transactions",))
    def reversal_fraud(self, data, p, ctx):
        tx = data["transactions"]
        rev = tx[(tx.txn_type == "Reversal") & tx.processed_by.notna()]
        if rev.empty:
            return []
        orig = tx.set_index("txn_id").timestamp
        rev = rev.assign(delay_h=(rev.timestamp - rev.reversed_txn_id.map(orig)).dt.total_seconds() / 3600)
        bad = rev[rev.approved_by.isna() | (rev.delay_h > p.get("max_delay_hours", 24))]
        processed = tx[tx.processed_by.notna()].groupby("processed_by").size()
        all_rev = rev.groupby("processed_by").size()
        peer_rate = (all_rev / processed).dropna().median() if len(all_rev) else 0
        out = []
        for emp, g in bad.groupby("processed_by"):
            n = len(g)
            if n < p.get("min_events", 2):
                continue
            rate = all_rev.get(emp, 0) / max(processed.get(emp, 1), 1)
            out.append(dict(
                entity_type="Employee", entity_id=emp,
                severity="Critical" if n >= p.get("critical_events", 8) else "High",
                reason=(f"{n} reversal(s) totalling {money(g.amount.sum())} with no supervisor approval and/or made "
                        f"more than {p.get('max_delay_hours', 24)}h after the original (median delay "
                        f"{g.delay_h.median():.0f}h). Reversal rate {rate:.1%} vs peer median {peer_rate:.1%}."),
                evidence=ev("transactions", g.txn_id), event_time=g.timestamp.min(), amount=g.amount.sum(),
                customer_id=_join(g.customer_id), account_id=_join(g.account_id)))
        return out

    # ---------------------------------------------------------------- C1-08
    @rule("INT1-R08", "C1-08", "Fee refunds to own or household accounts, or with no complaint ticket",
          ("transactions", "customers", "employees", "accounts"))
    def refund_manipulation(self, data, p, ctx):
        tx = data["transactions"]
        fr = tx[(tx.txn_type == "Fee Reversal") & tx.processed_by.notna()]
        ea = links.employee_accounts(data)
        fr = fr.merge(ea[["account_id", "employee_id", "relation"]], how="left",
                      left_on=["account_id", "processed_by"], right_on=["account_id", "employee_id"])
        bad = fr[fr.relation.notna() | fr.reference_ticket.isna()]
        out = []
        for emp, g in bad.groupby("processed_by"):
            n, linked = len(g), int(g.relation.notna().sum())
            sev = ("Critical" if linked and n >= p.get("critical_events", 8) else
                   "High" if (linked or n >= p.get("min_events", 2)) else "Medium")
            out.append(dict(
                entity_type="Employee", entity_id=emp, severity=sev,
                reason=(f"Processed {n} fee refund(s) totalling {money(g.amount.sum())}"
                        + (f"; {linked} were credited to the employee's own or same-household account(s)" if linked else "")
                        + (f"; {int(g.reference_ticket.isna().sum())} had no complaint/CRM ticket" if g.reference_ticket.isna().any() else "")
                        + "."),
                evidence=ev("transactions", g.txn_id), event_time=g.timestamp.min(), amount=g.amount.sum(),
                customer_id=_join(g.customer_id), account_id=_join(g.account_id)))
        return out

    # ---------------------------------------------------------------- C1-09
    @rule("INT1-R09", "C1-09", "Payee added by staff and paid quickly, or reused across customers",
          ("account_change_log", "transactions"))
    def beneficiary_change(self, data, p, ctx):
        ch, tx = data["account_change_log"], data["transactions"]
        hrs = p.get("payment_hours", 48)
        r = ch[(ch.change_type == "Payee Added") & ch.employee_id.notna()].copy()
        r["payee_acct"] = r.new_value.astype(str).str.split("|").str[-1].str.strip()
        reuse = r.groupby(["employee_id", "payee_acct"]).customer_id.nunique()
        debits = tx[(tx.direction == "Debit") & tx.counterparty_account.notna()]
        m = r.merge(debits[["txn_id", "account_id", "counterparty_account", "timestamp", "amount"]],
                    left_on=["account_id", "payee_acct"], right_on=["account_id", "counterparty_account"],
                    suffixes=("", "_tx"))
        m = m[(m.timestamp_tx >= m.timestamp) & (m.timestamp_tx <= m.timestamp + pd.Timedelta(hours=hrs))]
        paid = m.groupby("change_id")
        out = []
        for c in r.itertuples():
            n_cust = reuse.get((c.employee_id, c.payee_acct), 1)
            pays = paid.get_group(c.change_id) if c.change_id in paid.groups else m.iloc[0:0]
            if not (len(pays) or n_cust >= 2):
                continue
            sev = "Critical" if len(pays) and n_cust >= 2 else "High" if len(pays) else "Medium"
            out.append(dict(
                entity_type="Employee", entity_id=c.employee_id, severity=sev,
                reason=(f"Added payee '{c.new_value}' to {c.customer_id}"
                        + (f"; paid {money(pays.amount.sum())} within {hrs}h" if len(pays) else "")
                        + (f"; the same payee was added by this employee to {n_cust} unrelated customers" if n_cust >= 2 else "")
                        + (", no customer request on file" if pd.isna(c.request_ticket) else "") + "."),
                evidence=ev("account_change_log", c.change_id) + ev("transactions", pays.txn_id),
                event_time=c.timestamp, amount=pays.amount.sum(), customer_id=c.customer_id, account_id=c.account_id))
        return out
