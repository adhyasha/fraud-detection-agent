"""Plant Wave 1 fraud scenarios into the baseline bank and record the answer key.

Every planted row is written to `labels` (the ground truth). The detection agent
never reads the labels; they are used only to measure precision and recall.
Scenario IDs match docs/03_Fraud_Scenario_Catalogue.md.
"""
from __future__ import annotations

from collections import defaultdict
from types import SimpleNamespace

import numpy as np
import pandas as pd

from .baseline import END, START, Baseline, _B

SUB_AGENT = {"C1": "INT-1 Account & Transaction", "C2": "INT-2 Loan & Mortgage",
             "C5": "INT-5 Confidential Info & Insider", "E1": "EXT-1 Payments & Card",
             "E2": "EXT-2 AML", "E3": "EXT-3 Identity & Applications"}
SCENARIO_NAME = {
    "C1-01": "Unauthorized withdrawals", "C1-02": "Dormant account manipulation", "C1-03": "Unauthorized fund transfers (instruction change)",
    "C1-04": "Account takeover assistance", "C1-05": "Unauthorized account modification (email change)",
    "C1-06": "Cash transaction manipulation (teller skimming)", "C1-07": "Transaction reversal fraud",
    "C1-08": "Customer refund manipulation", "C1-09": "Unauthorized beneficiary changes",
    "C2-01": "Falsifying income", "C2-02": "Fictitious loan applications", "C2-03": "Bypassing credit checks",
    "C2-04": "Collusion with borrowers (kickbacks)", "C2-05": "Mortgage valuation manipulation",
    "C2-06": "Unauthorized loan modifications", "C2-07": "Loan disbursement fraud", "C2-09": "Credit limit manipulation",
    "C2-10": "Concealing loan defaults",
    "C5-02": "Customer data theft", "C5-03": "Unauthorized credit checks", "C5-04": "Trading on confidential information",
    "C5-05": "Credential sharing", "C5-06": "Confidential information disclosure", "C5-07": "Insider collusion",
    "C5-08": "Unauthorized customer profiling", "C5-10": "Customer information extraction",
    "E1-01": "Account takeover", "E1-02": "Card testing / velocity", "E1-03": "New payee + immediate large transfer",
    "E1-04": "Geographic impossibility", "E2-01": "Structuring under $10,000", "E2-02": "Rapid movement of funds (funnel)",
    "E2-03": "Round amounts to high-risk jurisdictions", "E3-01": "Synthetic identity ring", "E3-02": "Thin file, large loan",
    "E3-03": "Income inconsistent with deposits",
}
CREDIT = {"e-Transfer In", "Cash Deposit", "Cheque Deposit", "Wire In", "Payroll Deposit", "Fee Reversal", "Interest",
          "Card Payment", "LOC Payment", "Loan Disbursement", "Internal Transfer In"}
AUTH = {"Branch": "ID Verified", "ATM": "Chip & PIN", "POS": "Chip/Tap", "Online": "Password + MFA",
        "Mobile": "Password + MFA", "Call Centre": "Voice Verification"}
ID_FMT = {"transactions": ("txn_id", "T", 8), "access_log": ("event_id", "AL", 8),
          "account_change_log": ("change_id", "CH", 7), "loans": ("loan_id", "L", 6),
          "loan_change_log": ("loan_change_id", "LC", 6), "teller_cash_log": ("cash_log_id", "TC", 7),
          "customers": ("customer_id", "C", 6), "accounts": ("account_id", "A", 7),
          "employee_trades": ("trade_id", "TR", 6)}
HIGH_RISK = ["Myanmar", "Haiti", "South Sudan", "Yemen", "Syria", "Venezuela", "Nigeria"]
FUNNEL_DEST = ["Hong Kong", "United Arab Emirates", "Cyprus", "Panama"]
SUSPICIOUS_DOMAINS = ["quickmail.xyz", "securebox.top", "temp-inbox.net"]


class Injector:
    def __init__(self, base: Baseline, seed: int = 7):
        self.b = base
        self.t = base.t
        self.r = np.random.default_rng(seed)
        self.extra = defaultdict(list)
        self.labels: list[dict] = []
        self.counter = {k: len(self.t[k]) for k in ID_FMT}
        self.counter["customers"] = int(self.t["customers"].customer_id.str[1:].astype(int).max())
        self.counter["accounts"] = int(self.t["accounts"].account_id.str[1:].astype(int).max())
        self.used: set[str] = set()
        self.cust = self.t["customers"].set_index("customer_id")
        self.acc = {a.account_id: a for a in self.t["accounts"].itertuples()}
        self.by_cust = defaultdict(list)
        for a in self.acc.values():
            self.by_cust[a.customer_id].append(a.account_id)
        self.emp = self.t["employees"].set_index("employee_id")
        self.staff_cust = self.t["customers"].dropna(subset=["employee_id"]).set_index("employee_id").customer_id
        self.ring = 0
        self.mules: list[str] = []

    # ------------------------------------------------------------ primitives
    def add(self, table, row):
        col, pref, w = ID_FMT[table]
        self.counter[table] += 1
        rid = f"{pref}{self.counter[table]:0{w}d}"
        self.extra[table].append({col: rid, **row})
        return rid

    def label(self, sid, table, rid, employee=None, customer=None, account=None, ts=None, amount=None, ring=None, note=""):
        self.labels.append(dict(scenario_id=sid, scenario_name=SCENARIO_NAME[sid], sub_agent=SUB_AGENT[sid[:2]],
                                ring_id=ring, employee_id=employee, customer_id=customer, account_id=account,
                                record_table=table, record_id=rid, event_time=ts, amount=amount, note=note))

    def at(self, day, h0=9.5, h1=16.5, weekday=True):
        day = pd.Timestamp(day).normalize()
        if weekday:
            while day.weekday() >= 5:
                day += pd.Timedelta(days=1)
        return (day + pd.Timedelta(seconds=int(self.r.uniform(h0, h1) * 3600))).floor("s")

    def rand_day(self, lo=0, hi=355):
        return START + pd.Timedelta(days=int(self.r.integers(lo, hi)))

    def after(self, ts, m0, m1):
        return (ts + pd.Timedelta(minutes=float(self.r.uniform(m0, m1)))).floor("s")

    def tx(self, account_id, txn_type, amount, ts, channel, **kw):
        a = self.acc[account_id]
        row = dict(account_id=account_id, customer_id=a.customer_id, branch_id=a.branch_id, txn_type=txn_type,
                   channel=channel, timestamp=min(ts, END), amount=round(float(amount), 2),
                   direction="Credit" if txn_type in CREDIT else "Debit", auth_method=AUTH.get(channel, "System"),
                   country="Canada" if channel in ("POS", "ATM", "Branch", "Online", "Mobile") else None,
                   city=self.cust.loc[a.customer_id].city if channel in ("POS", "ATM", "Branch") else None,
                   ip_country="CA" if channel in ("Online", "Mobile") else None)
        row.update(kw)
        if txn_type == "Internal Transfer In":
            row["txn_type"] = "Internal Transfer"
            row["direction"] = "Credit"
        return self.add("transactions", row)

    def access(self, emp, event, ts, customer=None, reason=None, records=1, location=None, device=None, ref=None, ip="CA"):
        return self.add("access_log", dict(timestamp=ts, employee_id=emp, event_type=event, customer_id=customer,
                                           account_id=None, records_count=records,
                                           location=location or self.emp.loc[emp].branch_id, ip_country=ip,
                                           device_id=device or f"WS-{emp}", business_reason=reason, linked_reference=ref))

    def change(self, account_id, ctype, ts, old=None, new=None, emp=None, channel="Online", device=None, ticket=None,
               verified=True, ip="CA"):
        a = self.acc[account_id]
        return self.add("account_change_log", dict(timestamp=ts, customer_id=a.customer_id, account_id=account_id,
                                                   change_type=ctype, old_value=old, new_value=new,
                                                   initiated_by="Employee" if emp else "Customer", employee_id=emp,
                                                   channel=channel, device_id=device, ip_country=ip if device else None,
                                                   request_ticket=ticket, verification_passed=verified))

    def new_customer(self, branch_id, since, **over):
        br = self.t["branches"].set_index("branch_id")
        self.counter["customers"] += 1
        cid = f"C{self.counter['customers']:06d}"
        row = self.b._customer_row(cid, _B(branch_id, br.loc[branch_id]), since=since, **{k: v for k, v in over.items()
                                    if k in ("first", "last", "address", "postal", "age", "phone")})
        for k in ("sin_token", "credit_history_months", "credit_score", "annual_income", "email", "city", "postal_code"):
            if k in over:
                row[k] = over[k]
        self.extra["customers"].append(row)
        self.cust.loc[cid] = pd.Series(row)
        return cid

    def new_account(self, cid, atype, opened, status="Active", balance=500.0):
        c = self.cust.loc[cid]
        self.counter["accounts"] += 1
        aid = f"A{self.counter['accounts']:07d}"
        pbs = self.t["employees"]
        adv = pbs[(pbs.role == "Personal Banker") & (pbs.branch_id == c.home_branch_id)].employee_id
        row = dict(account_id=aid, customer_id=cid, account_type=atype, branch_id=c.home_branch_id,
                   open_date=pd.Timestamp(opened).normalize(), status=status, last_customer_activity=pd.NaT,
                   balance=balance, credit_limit=np.nan, etransfer_daily_limit=3000.0,
                   assigned_advisor_id=adv.iloc[0] if len(adv) else None)
        self.extra["accounts"].append(row)
        self.acc[aid] = SimpleNamespace(**row)
        self.by_cust[cid].append(aid)
        return aid

    def chequing(self, cid):
        for aid in self.by_cust.get(cid, []):
            a = self.acc[aid]
            if a.account_type in ("Chequing", "Business Chequing") and a.status == "Active":
                return aid
        return None

    def pick(self, role, branch=None, n=1, need_branch=False):
        e = self.t["employees"]
        m = (e.role == role) & (e.status == "Active") & e.leave_start.isna() & ~e.employee_id.isin(self.used)
        if branch is not None:
            m &= e.branch_id == branch
        ids = list(self.r.choice(e[m].employee_id.to_numpy(), n, replace=False))
        self.used.update(ids)
        return ids if n > 1 else ids[0]

    def relative(self, emp_id):
        """Customer who shares surname and home address with the employee (create one if needed)."""
        e = self.emp.loc[emp_id]
        c = self.t["customers"]
        m = (~c.is_employee) & (c.last_name == e.last_name) & (c.address == e.home_address)
        if m.any():
            cid = c[m].customer_id.iloc[0]
        else:
            hb = e.branch_id if e.branch_id != "HQ" else "B01"
            cid = self.new_customer(hb, START - pd.Timedelta(days=900), last=e.last_name, address=e.home_address,
                                    postal=e.home_postal)
            self.new_account(cid, "Chequing", START - pd.Timedelta(days=880))
        acct = self.chequing(cid) or self.new_account(cid, "Chequing", START - pd.Timedelta(days=880))
        return cid, acct

    def staff_account(self, emp_id):
        return self.chequing(self.staff_cust[emp_id])

    def customers_where(self, mask, n, exclude=()):
        c = self.t["customers"]
        pool = c[mask & ~c.customer_id.isin(exclude) & ~c.is_employee].customer_id.to_numpy()
        return list(self.r.choice(pool, min(n, len(pool)), replace=False))

    def make_mules(self, n=14):
        for _ in range(n):
            b = f"B{self.r.integers(1, 23):02d}"
            since = self.rand_day(0, 200)
            cid = self.new_customer(b, since, age=int(self.r.integers(19, 26)))
            self.mules.append(self.new_account(cid, "Chequing", since + pd.Timedelta(days=1), balance=50.0))

    def mule(self):
        return self.mules[self.r.integers(len(self.mules))]

    # ------------------------------------------------------------ scenarios: INT-1
    def run(self):
        self.make_mules()
        self.c1_teller(); self.c1_dormant_and_profiling(); self.c1_instruction_change(); self.c1_beneficiary()
        self.c1_email_change(); self.c1_reversals(); self.c1_refunds()
        self.collusion_rings(); self.e1_ato(35)
        self.c2_loan_officer_1(); self.c2_loan_officer_2(); self.c2_valuation(); self.c2_back_office()
        self.c5_data(); self.c5_trading(); self.c5_credentials()
        self.e1_card_testing(); self.e1_app_scam(); self.e1_geo(); self.e2_structuring(); self.e2_funnel(); self.e2_high_risk()
        self.e3_synthetic(); self.e3_thin(); self.e3_income()
        return self.merge()

    def c1_teller(self):
        log = self.t["teller_cash_log"]
        tx = self.t["transactions"]
        t1, t2 = self.pick("Teller", n=2)
        for k, teller in enumerate((t1, t2)):
            rows = log[(log.teller_id == teller) & (log.txn_type == "Cash Deposit") & (log.posted_amount > 700)]
            take = rows.sample(min(len(rows), int(self.r.integers(14, 22))), random_state=int(self.r.integers(1e9)))
            for j, (i, row) in enumerate(take.iterrows()):
                if k == 0 and j == 0:  # Sharmila's example: $2,000 received, $1,500 recorded
                    slip, posted = 2000.0, 1500.0
                    tx.loc[tx.txn_id == row.txn_id, "amount"] = posted
                else:
                    posted = row.posted_amount
                    slip = posted + float(self.r.choice([100, 150, 200, 250, 300, 400, 500]))
                log.loc[i, ["slip_amount", "posted_amount", "variance", "drawer_balanced_eod"]] = [slip, posted, round(slip - posted, 2), True]
                cust = tx.loc[tx.txn_id == row.txn_id, "customer_id"].iat[0]
                self.label("C1-06", "teller_cash_log", row.cash_log_id, employee=teller, customer=cust,
                           ts=row.timestamp, amount=slip - posted, note=f"Customer handed ${slip:,.0f}; teller posted ${posted:,.0f}")
        # C1-01: T1 withdraws cash from elderly customers' accounts without ID
        branch = self.emp.loc[t1].branch_id
        c = self.t["customers"]
        victims = self.customers_where((c.home_branch_id == branch) & (c.age >= 72), 6)
        for cid in victims:
            acct = self.chequing(cid)
            if not acct:
                continue
            for _ in range(int(self.r.integers(1, 3))):
                ts = self.at(self.rand_day())
                amt = float(self.r.choice([300, 400, 500, 600, 800, 1000, 1200]))
                rid = self.tx(acct, "Cash Withdrawal", amt, ts, "Branch", processed_by=t1, auth_method="None (ID not scanned)")
                self.add("teller_cash_log", dict(txn_id=rid, timestamp=ts, teller_id=t1, branch_id=branch, txn_type="Cash Withdrawal",
                                                 slip_amount=amt, posted_amount=amt, variance=0.0, drawer_balanced_eod=True))
                self.label("C1-01", "transactions", rid, employee=t1, customer=cid, account=acct, ts=ts, amount=amt,
                           note="Branch withdrawal with no ID verification or supervisor override")

    def c1_dormant_and_profiling(self):
        pb1 = self.pick("Personal Banker")
        acc = self.t["accounts"]
        cust = self.t["customers"].set_index("customer_id")
        dormant = acc[(acc.status == "Dormant") & (acc.assigned_advisor_id != pb1)].copy()
        dormant["age"] = cust.age.reindex(dormant.customer_id).to_numpy()
        targets = dormant.sort_values("age", ascending=False).head(40).sample(6, random_state=int(self.r.integers(1e9)))
        rel_c, rel_a = self.relative(pb1)
        for a in targets.itertuples():
            t0 = self.at(self.rand_day(30, 340))
            v = self.access(pb1, "Profile View", t0, customer=a.customer_id)
            ch = self.change(a.account_id, "Account Reactivation", self.after(t0, 20, 150), old="Dormant", new="Active",
                             emp=pb1, channel="Branch")
            self.label("C1-02", "access_log", v, employee=pb1, customer=a.customer_id, account=a.account_id, ts=t0,
                       note="Viewed dormant account outside own book, no business reason")
            self.label("C1-02", "account_change_log", ch, employee=pb1, customer=a.customer_id, account=a.account_id, ts=t0,
                       note="Reactivated dormant account with no customer request")
            budget = a.balance * self.r.uniform(.4, .8)
            for _ in range(int(self.r.integers(2, 4))):
                ts = self.at(t0 + pd.Timedelta(days=int(self.r.integers(1, 6))))
                amt = round(budget / 3, -1)
                if self.r.random() < .5:
                    rid = self.tx(a.account_id, "Cash Withdrawal", amt, ts, "Branch", processed_by=pb1,
                                  auth_method="None (ID not scanned)")
                else:
                    dest = rel_a if self.r.random() < .5 else self.mule()
                    rid = self.tx(a.account_id, "Internal Transfer", amt, ts, "Branch", processed_by=pb1,
                                  counterparty_account=dest, counterparty_name=self.cust.loc[self.acc[dest].customer_id].last_name,
                                  counterparty_country="Canada")
                    self.tx(dest, "Internal Transfer In", amt, ts, "Branch", processed_by=pb1, counterparty_account=a.account_id)
                self.label("C1-02", "transactions", rid, employee=pb1, customer=a.customer_id, account=a.account_id,
                           ts=ts, amount=amt, note="Funds removed from reactivated dormant account")
        # C5-08: PB1 profiles elderly / dormant / wealthy customers outside the branch
        c = self.t["customers"]
        rich = acc[(acc.balance > 40_000) | (acc.status == "Dormant")].customer_id
        pool = self.customers_where((c.age >= 68) & c.customer_id.isin(rich) & (c.home_branch_id != self.emp.loc[pb1].branch_id), 120)
        for burst in np.array_split(pool, 4):
            day = self.rand_day(20, 340)
            for cid in burst:
                ts = self.at(day, 17.2, 19.5)
                ev = self.access(pb1, "Customer Search", ts, customer=cid)
                self.label("C5-08", "access_log", ev, employee=pb1, customer=cid, ts=ts,
                           note="After-hours search of elderly/high-balance customers outside own branch")

    def c1_instruction_change(self):
        ops1 = self.pick("Operations Specialist")
        rel_c, rel_a = self.relative(ops1)
        acc = self.t["accounts"]
        cands = acc[(acc.account_type == "Chequing") & (acc.status == "Active") & (acc.balance > 8_000)]
        for a in cands.sample(5, random_state=int(self.r.integers(1e9))).itertuples():
            t0 = self.at(self.rand_day(15, 340), 9, 17)
            ch = self.change(a.account_id, "Transfer Instruction Change", t0, old=f"Monthly transfer -> own savings",
                             new=f"Monthly transfer -> {rel_a}", emp=ops1, channel="Back Office")
            self.label("C1-03", "account_change_log", ch, employee=ops1, customer=a.customer_id, account=a.account_id, ts=t0,
                       note="Standing transfer redirected to employee's relative; no customer request")
            for k in range(int(self.r.integers(1, 3))):
                ts = (t0 + pd.Timedelta(days=int(2 + 30 * k), hours=-t0.hour + 3)).floor("s")
                amt = round(float(self.r.uniform(1_500, 6_000)), -1)
                rid = self.tx(a.account_id, "Internal Transfer", amt, ts, "System", counterparty_account=rel_a,
                              counterparty_name=self.cust.loc[rel_c].first_name + " " + self.cust.loc[rel_c].last_name,
                              counterparty_country="Canada", reason_code="Scheduled transfer")
                self.tx(rel_a, "Internal Transfer In", amt, ts, "System", counterparty_account=a.account_id)
                self.label("C1-03", "transactions", rid, employee=ops1, customer=a.customer_id, account=a.account_id,
                           ts=ts, amount=amt, note="Diverted scheduled transfer")

    def c1_beneficiary(self):
        ops2 = self.pick("Operations Specialist")
        payee = "Mercer Consulting Group | EXT-55501234"
        acc = self.t["accounts"]
        cands = acc[(acc.account_type == "Chequing") & (acc.status == "Active") & (acc.balance > 5_000)]
        for a in cands.sample(4, random_state=int(self.r.integers(1e9))).itertuples():
            t0 = self.at(self.rand_day(15, 340), 9, 17)
            ch = self.change(a.account_id, "Payee Added", t0, new=payee, emp=ops2, channel="Back Office")
            ts = self.after(t0, 120, 2400)
            amt = round(float(self.r.uniform(1_500, 6_000)), 2)
            rid = self.tx(a.account_id, "Bill Payment", amt, ts, "Online", counterparty_name="Mercer Consulting Group",
                          counterparty_account="EXT-55501234", counterparty_country="Canada", device_id="D-UNKNOWN-77")
            for tb, r_ in (("account_change_log", ch), ("transactions", rid)):
                self.label("C1-09", tb, r_, employee=ops2, customer=a.customer_id, account=a.account_id, ts=t0, amount=amt,
                           note="Same payee added by one employee to unrelated customers, paid within 48h")

    def c1_email_change(self):
        cc1 = self.pick("Call Centre Agent")
        acc = self.t["accounts"]
        cands = acc[(acc.account_type == "Chequing") & (acc.status == "Active") & (acc.balance > 6_000)]
        for a in cands.sample(6, random_state=int(self.r.integers(1e9))).itertuples():
            c = self.cust.loc[a.customer_id]
            t0 = self.at(self.rand_day(15, 340), 9, 21, weekday=False)
            new = f"{c.first_name.lower()}.{c.last_name.lower()}{self.r.integers(10, 99)}@{self.r.choice(SUSPICIOUS_DOMAINS)}"
            ch = self.change(a.account_id, "Email Change", t0, old=c.email, new=new, emp=cc1, channel="Call Centre", verified=False)
            self.label("C1-05", "account_change_log", ch, employee=cc1, customer=a.customer_id, account=a.account_id, ts=t0,
                       note="Email changed by agent without verification or ticket; notifications intercepted")
            dev = f"D-NEW-{self.r.integers(1000, 9999)}"
            for k in range(int(self.r.integers(2, 4))):
                ts = self.after(t0 + pd.Timedelta(days=k), 60, 600)
                amt = round(float(self.r.uniform(2_000, 2_990)), 2)
                m = self.mule()
                rid = self.tx(a.account_id, "e-Transfer Out", amt, ts, "Online", device_id=dev, counterparty_account=m,
                              counterparty_name=self.cust.loc[self.acc[m].customer_id].first_name + " (mule)", counterparty_country="Canada")
                self.label("C1-05", "transactions", rid, employee=cc1, customer=a.customer_id, account=a.account_id, ts=ts,
                           amount=amt, note="e-Transfer from new device after email change")

    def c1_reversals(self):
        t3 = self.pick("Teller")
        tx = self.t["transactions"]
        deps = tx[(tx.processed_by == t3) & (tx.txn_type == "Cash Deposit") & (tx.amount > 300)]
        for o in deps.sample(min(14, len(deps)), random_state=int(self.r.integers(1e9))).itertuples():
            d = o.timestamp + pd.Timedelta(days=int(self.r.integers(1, 4)))
            ts = self.at(d, 15.5, 16.9)
            rid = self.tx(o.account_id, "Reversal", o.amount, ts, "Branch", processed_by=t3, reversed_txn_id=o.txn_id,
                          reason_code="Keying error", direction="Debit")
            self.label("C1-07", "transactions", rid, employee=t3, customer=o.customer_id, account=o.account_id, ts=ts,
                       amount=o.amount, note="Customer cash deposit reversed days later without supervisor approval")

    def c1_refunds(self):
        pb2 = self.pick("Personal Banker")
        own = self.staff_account(pb2)
        rel_c, rel_a = self.relative(pb2)
        for _ in range(20):
            acct = own if self.r.random() < .4 else rel_a
            ts = self.at(self.rand_day())
            amt = round(float(self.r.uniform(35, 240)), 2)
            rid = self.tx(acct, "Fee Reversal", amt, ts, "Branch", processed_by=pb2, reason_code="Customer goodwill")
            self.label("C1-08", "transactions", rid, employee=pb2, customer=self.acc[acct].customer_id, account=acct, ts=ts,
                       amount=amt, note="Refund credited to employee's own or relative's account, no ticket")

    # ------------------------------------------------------------ external account takeover (+ insider rings)
    def ato(self, cid, t0, ring=None, employee=None):
        acct = self.chequing(cid)
        if not acct:
            return
        dev = f"D-NEW-{self.r.integers(10000, 99999)}"
        ip = "CA" if self.r.random() < .7 else str(self.r.choice(["US", "NL", "RO"]))
        recs = [("account_change_log", self.change(acct, "Password Reset", t0, new="reset", device=dev, ip=ip))]
        t1 = self.after(t0, 5, 90)
        m = self.mule()
        recs.append(("account_change_log", self.change(acct, "Payee Added", t1, new=f"{self.cust.loc[self.acc[m].customer_id].first_name} | {m}", device=dev, ip=ip)))
        t2 = self.after(t1, 2, 30)
        recs.append(("account_change_log", self.change(acct, "Online Limit Change", t2, old="3000", new="10000", device=dev, ip=ip)))
        amts = []
        for _ in range(int(self.r.integers(1, 3))):
            t2 = self.after(t2, 3, 60)
            amt = round(float(self.r.uniform(3_500, 9_500)), 2)
            amts.append(amt)
            recs.append(("transactions", self.tx(acct, "e-Transfer Out", amt, t2, "Online", device_id=dev, ip_country=ip,
                                                 counterparty_account=m, counterparty_name="(new payee)", counterparty_country="Canada")))
            self.tx(m, "e-Transfer In", amt, t2, "Online", counterparty_account=acct)
        for tb, rid in recs:
            self.label("E1-01", tb, rid, customer=cid, account=acct, ts=t0, amount=sum(amts), ring=ring,
                       employee=employee, note="New device: password reset, new payee, limit raise, drain" +
                                                (f" (victim profiled by insider {employee})" if employee else ""))

    def e1_ato(self, n):
        c = self.t["customers"]
        for cid in self.customers_where(c.customer_since < START, n):
            self.ato(cid, self.at(self.rand_day(10, 350), 0, 24, weekday=False))

    def collusion_rings(self):
        c = self.t["customers"]
        for sid, role in (("C5-06", "Call Centre Agent"), ("C5-07", "Personal Banker")):
            emp = self.pick(role)
            self.ring += 1
            ring = f"R{self.ring}"
            excl = c[c.home_branch_id == self.emp.loc[emp].branch_id].customer_id
            for cid in self.customers_where(c.customer_since < START, 10, exclude=excl):
                t0 = self.at(self.rand_day(10, 330), 10, 17)
                ev = self.access(emp, "Profile View", t0, customer=cid,
                                 reason=None if self.r.random() < .7 else "Inbound Call")
                self.label(sid, "access_log", ev, employee=emp, customer=cid, ts=t0, ring=ring,
                           note="Profile viewed by insider shortly before account takeover")
                self.ato(cid, self.after(t0 + pd.Timedelta(days=int(self.r.integers(3, 15))), 0, 600), ring=ring, employee=emp)
            self.label("C1-04", "employees", emp, employee=emp, ring=ring,
                       note=f"Insider assisting external fraud ring {ring}")

    # ------------------------------------------------------------ INT-2 loans
    def _loan(self, cid, officer, product, amount, income_initial, app_date, **kw):
        c = self.cust.loc[cid]
        dec = app_date + pd.Timedelta(days=int(self.r.integers(1, 4)))
        funded = dec + pd.Timedelta(days=int(self.r.integers(1, 10)))
        row = dict(customer_id=cid, product=product, branch_id=c.home_branch_id, application_date=app_date.normalize(),
                   officer_id=officer, approver_id=officer, broker_id=np.nan, appraiser_id=np.nan,
                   requested_amount=amount, approved_amount=amount, stated_income_initial=income_initial,
                   stated_income_final=income_initial, credit_score=c.credit_score, credit_bureau_pulled=True,
                   property_value=np.nan, property_postal_fsa=np.nan, ltv=np.nan,
                   interest_rate=round(float(self.r.uniform(6.5, 9.5)), 2), term_months=60, decision="Approved",
                   decision_date=dec.normalize(), funded_date=funded.normalize(), disbursement_account_id=self.chequing(cid),
                   disbursement_account_owner=cid, status="Current", days_past_due=0)
        row.update(kw)
        lid = self.add("loans", row)
        if row["credit_bureau_pulled"]:
            self.access(officer, "Credit Bureau Pull", self.at(app_date), customer=cid, reason="Loan Application", ref=lid)
        if product != "Mortgage" and row["disbursement_account_id"] and str(row["disbursement_account_id"]).startswith("A"):
            self.tx(row["disbursement_account_id"], "Loan Disbursement", amount, self.at(funded, 10, 15), "Branch",
                    processed_by=officer, reason_code=lid)
        return lid, row

    def _payroll_customers(self, branch=None):
        tx = self.t["transactions"]
        pc = set(tx[tx.txn_type == "Payroll Deposit"].customer_id)
        c = self.t["customers"]
        m = c.customer_id.isin(pc) & ~c.customer_id.isin(self.t["loans"].customer_id) & c.age.between(25, 60)
        if branch:
            m &= c.home_branch_id == branch
        return m

    def c2_loan_officer_1(self):
        lo1 = self.pick("Loan Officer")
        br = self.emp.loc[lo1].branch_id
        region = self.t["branches"].set_index("branch_id").loc[br].region
        rel_c, rel_a = self.relative(lo1)
        fraud_loans = []
        for cid in self.customers_where(self._payroll_customers(br), 6):  # C2-01 income inflation
            c = self.cust.loc[cid]
            inc = round(c.annual_income, -2)
            value = round({"Toronto": 1.1e6, "GTA": 9.5e5, "Ottawa": 6.5e5}.get(region, 6e5) * self.r.uniform(.9, 1.1), -3)
            amount = round(min(value * .8, inc * 9.5), -3)
            app = self.rand_day(10, 300)
            new_inc = round(inc * self.r.uniform(1.7, 2.2), -2)
            lid, row = self._loan(cid, lo1, "Mortgage", amount, inc, app, stated_income_final=new_inc,
                                  property_value=value, property_postal_fsa=c.postal_code[:3], ltv=round(amount / value, 3),
                                  appraiser_id=f"AP-{self.r.integers(1, 26):02d}", interest_rate=round(float(self.r.uniform(4.5, 5.8)), 2),
                                  term_months=300, disbursement_account_id=f"EXT-LT-{self.r.integers(1000, 9999)}",
                                  disbursement_account_owner="Lawyer Trust Account")
            ch = self.add("loan_change_log", dict(timestamp=self.at(app + pd.Timedelta(days=1)), loan_id=lid, employee_id=lo1,
                                                  field="stated_income", old_value=inc, new_value=new_inc, second_approver_id=None,
                                                  document_ref=None, reason="Corrected income"))
            for tb, rid in (("loans", lid), ("loan_change_log", ch)):
                self.label("C2-01", tb, rid, employee=lo1, customer=cid, ts=app, amount=amount,
                           note=f"Income raised from ${inc:,.0f} to ${new_inc:,.0f} without documents; payroll deposits support only the original")
            fraud_loans.append((lid, cid, row))
        for cid in self.customers_where(self._payroll_customers(br), 4):  # C2-03 no credit check
            app = self.rand_day(10, 320)
            c = self.cust.loc[cid]
            lid, row = self._loan(cid, lo1, "Personal Loan", round(float(self.r.uniform(25_000, 45_000)), -2),
                                  round(c.annual_income, -2), app, credit_bureau_pulled=False)
            self.label("C2-03", "loans", lid, employee=lo1, customer=cid, ts=app, amount=row["approved_amount"],
                       note="Approved with no credit bureau pull on record")
            fraud_loans.append((lid, cid, row))
        loans_df_extra = {r_["loan_id"]: r_ for r_ in self.extra["loans"]}
        for lid, cid, row in fraud_loans[:6]:  # C2-04 kickbacks
            acct = self.chequing(cid)
            ts = self.at(row["funded_date"] + pd.Timedelta(days=int(self.r.integers(3, 15))), 18, 22, weekday=False)
            amt = round(float(self.r.uniform(1_000, 3_000)), -1)
            rid = self.tx(acct, "e-Transfer Out", amt, ts, "Mobile", device_id=f"D-{cid[1:]}-1", counterparty_account=rel_a,
                          counterparty_name=f"{self.cust.loc[rel_c].first_name} {self.cust.loc[rel_c].last_name}", counterparty_country="Canada")
            self.tx(rel_a, "e-Transfer In", amt, ts, "Mobile", counterparty_account=acct)
            self.label("C2-04", "transactions", rid, employee=lo1, customer=cid, account=acct, ts=ts, amount=amt,
                       note="Borrower paid employee's relative shortly after loan funding")
        for lid, cid, row in fraud_loans[:3]:
            loans_df_extra[lid]["status"] = "Default"
            loans_df_extra[lid]["days_past_due"] = int(self.r.integers(95, 200))

    def c2_loan_officer_2(self):
        lo2 = self.pick("Loan Officer")
        e = self.emp.loc[lo2]
        br = e.branch_id
        rel_c, rel_a = self.relative(lo2)
        rel = self.cust.loc[rel_c]
        for k in range(4):  # C2-02 fictitious borrowers tied to the officer
            app = self.rand_day(30, 320)
            over = dict(address=e.home_address, postal=e.home_postal) if k < 2 else dict(phone=rel.phone)
            cid = self.new_customer(br, app - pd.Timedelta(days=int(self.r.integers(3, 20))),
                                    credit_history_months=int(self.r.integers(14, 40)), credit_score=int(self.r.integers(660, 720)),
                                    annual_income=round(float(self.r.uniform(85_000, 120_000)), -2), **over)
            self.new_account(cid, "Chequing", app - pd.Timedelta(days=2))
            lid, row = self._loan(cid, lo2, "Personal Loan", round(float(self.r.uniform(30_000, 50_000)), -2),
                                  self.cust.loc[cid].annual_income, app, status="Default", days_past_due=int(self.r.integers(95, 200)))
            self.label("C2-02", "loans", lid, employee=lo2, customer=cid, ts=app, amount=row["approved_amount"],
                       note="New 'customer' shares the officer's home address/relative's phone; loan defaulted")
        for cid in self.customers_where(self._payroll_customers(br), 3):  # C2-07 disbursement to relative
            app = self.rand_day(20, 320)
            c = self.cust.loc[cid]
            amt = round(float(self.r.uniform(20_000, 35_000)), -2)
            lid, row = self._loan(cid, lo2, "Personal Loan", amt, round(c.annual_income, -2), app,
                                  disbursement_account_id=rel_a, disbursement_account_owner=rel_c)
            self.label("C2-07", "loans", lid, employee=lo2, customer=cid, ts=app, amount=amt,
                       note="Loan proceeds paid into an account owned by the officer's relative, not the borrower")

    def c2_valuation(self):
        lo3 = self.pick("Loan Officer")
        br = self.emp.loc[lo3].branch_id
        region = self.t["branches"].set_index("branch_id").loc[br].region
        median = {"Toronto": 1.1e6, "GTA": 9.5e5, "Ottawa": 6.5e5, "Southwestern Ontario": 6e5, "Northern Ontario": 3.5e5}[region]
        for cid in self.customers_where(self._payroll_customers(br), 8):
            c = self.cust.loc[cid]
            value = round(median * self.r.uniform(1.4, 1.65), -3)
            amount = round(value * .79, -3)
            app = self.rand_day(10, 320)
            inc = round(max(c.annual_income, amount * .065 / .42), -2)
            lid, row = self._loan(cid, lo3, "Mortgage", amount, inc, app, broker_id="BR-07", appraiser_id="AP-17",
                                  property_value=value, property_postal_fsa=c.postal_code[:3], ltv=round(amount / value, 3),
                                  interest_rate=round(float(self.r.uniform(4.5, 5.8)), 2), term_months=300,
                                  approver_id=lo3 if amount <= 500_000 else self.pick_adj(),
                                  disbursement_account_id=f"EXT-LT-{self.r.integers(1000, 9999)}",
                                  disbursement_account_owner="Lawyer Trust Account",
                                  status="Default" if self.r.random() < .35 else "Current")
            self.label("C2-05", "loans", lid, employee=lo3, customer=cid, ts=app, amount=amount,
                       note=f"Appraised at ${value:,.0f}, ~{value / median - 1:.0%} above area median; same broker BR-07 and appraiser AP-17")

    def pick_adj(self):
        e = self.t["employees"]
        return self.r.choice(e[e.role == "Credit Adjudicator"].employee_id.to_numpy())

    def c2_back_office(self):
        ops3 = self.pick("Operations Specialist")
        ca1 = self.pick("Credit Adjudicator")
        loans = self.t["loans"]
        appr = loans[(loans.decision == "Approved") & (loans.product != "Mortgage")]
        for l in appr.sample(5, random_state=int(self.r.integers(1e9))).itertuples():  # C2-06
            ts = self.at(max(l.funded_date, START) + pd.Timedelta(days=int(self.r.integers(20, 150))), 17, 19.5)
            if ts > END:
                ts = self.at(END - pd.Timedelta(days=10), 17, 19.5)
            field, old, new = ("interest_rate", l.interest_rate, round(l.interest_rate - float(self.r.uniform(2, 4)), 2)) if self.r.random() < .6 \
                else ("balance", l.approved_amount, round(l.approved_amount * float(self.r.uniform(.5, .75)), -2))
            ch = self.add("loan_change_log", dict(timestamp=ts, loan_id=l.loan_id, employee_id=ops3, field=field, old_value=old,
                                                  new_value=new, second_approver_id=None, document_ref=None, reason="Adjustment"))
            self.label("C2-06", "loan_change_log", ch, employee=ops3, customer=l.customer_id, ts=ts,
                       note=f"{field} changed by operations staff, no second approver or document")
        acc = self.t["accounts"]
        cards = acc[acc.account_type.isin(["Credit Card", "Line of Credit"])]
        for a in cards.sample(6, random_state=int(self.r.integers(1e9))).itertuples():  # C2-09
            ts = self.at(self.rand_day(), 17, 19.5)
            new = float(self.r.choice([25_000, 30_000, 40_000]))
            ch = self.change(a.account_id, "Credit Limit Change", ts, old=str(a.credit_limit), new=str(new), emp=ops3, channel="Back Office")
            self.label("C2-09", "account_change_log", ch, employee=ops3, customer=a.customer_id, account=a.account_id, ts=ts,
                       note="Limit raised by non-credit staff with no customer request or credit review")
        bad = loans[loans.status.isin(["Arrears", "Default"])]
        for l in bad.sample(min(4, len(bad)), random_state=int(self.r.integers(1e9))).itertuples():  # C2-10
            for k in range(3):
                ts = self.at(START + pd.Timedelta(days=int(60 + 90 * k + self.r.integers(0, 30))), 16, 18.5)
                ch = self.add("loan_change_log", dict(timestamp=ts, loan_id=l.loan_id, employee_id=ca1, field="due_date",
                                                      old_value="past due", new_value="+90 days", second_approver_id=None,
                                                      document_ref=None, reason="Payment arrangement"))
                self.label("C2-10", "loan_change_log", ch, employee=ca1, customer=l.customer_id, ts=ts,
                           note="Repeated due-date deferrals with no second approver; arrears hidden")
            loans.loc[loans.loan_id == l.loan_id, ["status", "days_past_due"]] = ["Current", 0]

    # ------------------------------------------------------------ INT-5 confidential information
    def c5_data(self):
        ops4 = self.pick("Operations Specialist")
        for _ in range(6):
            ts = self.at(self.rand_day(), 19, 23, weekday=False)
            ev = self.access(ops4, "Report Export", ts, records=int(self.r.integers(2_000, 8_000)), reason=None,
                             device="USB-EXT-01" if self.r.random() < .5 else f"WS-{ops4}")
            self.label("C5-02", "access_log", ev, employee=ops4, ts=ts, note="Bulk customer export far above role baseline, after hours")
        pb5 = self.pick("Personal Banker")
        for _ in range(4):
            ts = self.at(self.rand_day(), 12, 16)
            ev = self.access(pb5, "Report Export", ts, records=int(self.r.integers(500, 1_500)), reason="Customer List")
            self.label("C5-10", "access_log", ev, employee=pb5, ts=ts, note="Customer list download outside role entitlement")
        pb3 = self.pick("Personal Banker")
        c = self.t["customers"]
        for cid in self.customers_where(c.home_branch_id != self.emp.loc[pb3].branch_id, 15):
            ts = self.at(self.rand_day(), 9.5, 17)
            ev = self.access(pb3, "Credit Bureau Pull", ts, customer=cid, reason=None, ref=None)
            self.label("C5-03", "access_log", ev, employee=pb3, customer=cid, ts=ts, note="Credit pull with no application or request")

    def c5_trading(self):
        fin = self.pick("Finance & Accounting")
        rl = self.t["restricted_list"]
        for x in rl.itertuples():
            ts = self.at(x.announcement_date - pd.Timedelta(days=int(self.r.integers(4, 15))), 10, 15)
            rid = self.add("employee_trades", dict(timestamp=ts, employee_id=fin, ticker=x.ticker, side="Buy",
                                                   quantity=int(self.r.integers(800, 3000)), price=round(float(self.r.uniform(10, 40)), 2),
                                                   preclearance_id=None))
            self.label("C5-04", "employee_trades", rid, employee=fin, ts=ts,
                       note=f"Bought restricted stock {x.ticker} ({x.deal_codename}) before announcement, no pre-clearance")

    def c5_credentials(self):
        cc3 = self.pick("Call Centre Agent")
        e = self.t["employees"]
        ls, le = pd.Timestamp("2026-07-06"), pd.Timestamp("2026-08-14")
        e.loc[e.employee_id == cc3, ["leave_start", "leave_end"]] = [ls, le]
        al = self.t["access_log"]
        al.drop(al[(al.employee_id == cc3) & (al.timestamp >= ls) & (al.timestamp <= le + pd.Timedelta(days=1))].index, inplace=True)
        for d in pd.date_range(ls, le, freq="B")[::4]:
            ts = self.at(d, 7, 9)
            ev = self.access(cc3, "Login", ts, location="Remote", device=f"LAPTOP-{self.r.integers(100, 999)}")
            self.label("C5-05", "access_log", ev, employee=cc3, ts=ts, note="Login while employee on approved leave")
        for _ in range(6):
            d = self.rand_day(30, 180)
            ts = self.at(d, 10, 15)
            ev1 = self.access(cc3, "Login", ts, location="Remote", device="LAPTOP-UNREG", ip="CA")
            self.label("C5-05", "access_log", ev1, employee=cc3, ts=ts, note="Concurrent session from second location")

    # ------------------------------------------------------------ EXT
    def e1_card_testing(self):
        acc = self.t["accounts"]
        cards = acc[(acc.account_type == "Credit Card") & (acc.status == "Active")]
        for a in cards.sample(30, random_state=int(self.r.integers(1e9))).itertuples():
            t0 = self.at(self.rand_day(), 0, 24, weekday=False)
            ip = str(self.r.choice(["US", "BR", "VN", "RO", "NG"]))
            for _ in range(int(self.r.integers(8, 20))):
                t0 = self.after(t0, .3, 3)
                rid = self.tx(a.account_id, "Credit Purchase", float(self.r.uniform(.5, 4.99)), t0, "Online", ip_country=ip,
                              merchant_category="Digital Goods", device_id="D-BOT", country=None)
                self.label("E1-02", "transactions", rid, customer=a.customer_id, account=a.account_id, ts=t0,
                           note="Burst of tiny online charges (card testing)")
            for _ in range(int(self.r.integers(2, 4))):
                t0 = self.after(t0, 10, 90)
                amt = float(self.r.uniform(400, 2_500))
                rid = self.tx(a.account_id, "Credit Purchase", amt, t0, "Online", ip_country=ip, merchant_category="Electronics",
                              device_id="D-BOT", country=None)
                self.label("E1-02", "transactions", rid, customer=a.customer_id, account=a.account_id, ts=t0, amount=amt,
                           note="Large purchase after card-testing burst")

    def e1_app_scam(self):
        c = self.t["customers"]
        for cid in self.customers_where((c.age >= 65) & (c.customer_since < START), 35):
            acct = self.chequing(cid)
            if not acct:
                continue
            dev = f"D-{cid[1:]}-1"
            t0 = self.at(self.rand_day(), 9.5, 16)
            ch = self.change(acct, "Payee Added", t0, new=f"{self.b.fake.name()} | EXT-{self.r.integers(10**7, 10**8)}", device=dev)
            recs = [("account_change_log", ch)]
            if self.r.random() < .5:
                recs.append(("account_change_log", self.change(acct, "Online Limit Change", self.after(t0, 1, 10), old="3000",
                                                               new="10000", device=dev)))
                amt = round(float(self.r.uniform(4_000, 9_800)), 2)
                recs.append(("transactions", self.tx(acct, "e-Transfer Out", amt, self.after(t0, 10, 55), "Mobile", device_id=dev,
                                                     counterparty_name="(new payee)", counterparty_country="Canada")))
            else:
                amt = round(float(self.r.uniform(10_000, 40_000)), 2)
                br = self.cust.loc[cid].home_branch_id
                e = self.t["employees"]
                pb = self.r.choice(e[(e.role == "Personal Banker") & (e.branch_id == br)].employee_id.to_numpy())
                bm = e[(e.role == "Branch Manager") & (e.branch_id == br)].employee_id.iat[0]
                recs.append(("transactions", self.tx(acct, "Wire Out", amt, self.at(t0 + pd.Timedelta(days=1)), "Branch",
                                                     processed_by=pb, approved_by=bm, counterparty_name="(new payee)",
                                                     counterparty_account=f"SWIFT-{self.r.integers(10**9, 10**10)}",
                                                     counterparty_country=str(self.r.choice(["Canada", "United States", "Hong Kong"])))))
            for tb, rid in recs:
                self.label("E1-03", tb, rid, customer=cid, account=acct, ts=t0, amount=amt,
                           note="Senior adds new payee then sends unusually large payment (likely scam)")

    def e1_geo(self):
        acc = self.t["accounts"]
        cards = acc[(acc.account_type == "Credit Card") & (acc.status == "Active")]
        for a in cards.sample(35, random_state=int(self.r.integers(1e9))).itertuples():
            t0 = self.at(self.rand_day(), 10, 20, weekday=False)
            r1 = self.tx(a.account_id, "Credit Purchase", float(self.r.uniform(15, 120)), t0, "POS", merchant_category="Restaurants")
            ctry, city = [("United States", "Miami"), ("Mexico", "Mexico City"), ("Brazil", "Sao Paulo"), ("Romania", "Bucharest")][self.r.integers(4)]
            t1 = self.after(t0, 20, 90)
            amt = float(self.r.uniform(300, 1_500))
            r2 = self.tx(a.account_id, "Credit Purchase", amt, t1, "POS", merchant_category="Electronics", country=ctry, city=city,
                         auth_method="Magstripe Fallback")
            for rid in (r1, r2):
                self.label("E1-04", "transactions", rid, customer=a.customer_id, account=a.account_id, ts=t1, amount=amt,
                           note=f"Card used in home city and {city} within 90 minutes (cloned card)")

    def e2_structuring(self):
        c = self.t["customers"]
        br = self.t["branches"]
        e = self.t["employees"]
        for cid in self.customers_where(c.customer_since < START, 20):
            acct = self.chequing(cid)
            if not acct:
                continue
            region = br.set_index("branch_id").loc[self.cust.loc[cid].home_branch_id].region
            nearby = br[(br.region == region) & (br.branch_id != "HQ")].branch_id.tolist()
            d0 = self.rand_day(0, 330)
            for _ in range(int(self.r.integers(4, 9))):
                b = self.r.choice(nearby)
                ts = self.at(d0 + pd.Timedelta(days=int(self.r.integers(0, 18))))
                teller = self.r.choice(e[(e.role == "Teller") & (e.branch_id == b)].employee_id.to_numpy())
                amt = round(float(self.r.uniform(9_000, 9_950)), -1)
                rid = self.tx(acct, "Cash Deposit", amt, ts, "Branch", processed_by=teller, branch_id=b,
                              city=br.set_index("branch_id").loc[b].city)
                self.add("teller_cash_log", dict(txn_id=rid, timestamp=ts, teller_id=teller, branch_id=b, txn_type="Cash Deposit",
                                                 slip_amount=amt, posted_amount=amt, variance=0.0, drawer_balanced_eod=True))
                self.label("E2-01", "transactions", rid, customer=cid, account=acct, ts=ts, amount=amt,
                           note="Repeated cash deposits just below the $10,000 LCTR threshold across branches")

    def e2_funnel(self):
        accts = self.mules[:6]
        c = self.t["customers"]
        for cid in self.customers_where(c.customer_since > START, 9):
            a = self.chequing(cid)
            if a:
                accts.append(a)
        for a in accts:
            d0 = max(self.rand_day(30, 330), pd.Timestamp(self.acc[a].open_date) + pd.Timedelta(days=2))
            total = 0.0
            cid = self.acc[a].customer_id
            for _ in range(int(self.r.integers(15, 40))):
                ts = self.at(d0 + pd.Timedelta(days=int(self.r.integers(0, 7))), 7, 23, weekday=False)
                amt = round(float(self.r.uniform(400, 3_000)), 2)
                total += amt
                rid = self.tx(a, "e-Transfer In", amt, ts, "Mobile", counterparty_name=self.b.fake.name(),
                              counterparty_account=f"EXT-{self.r.integers(10**7, 10**8)}", counterparty_country="Canada")
                self.label("E2-02", "transactions", rid, customer=cid, account=a, ts=ts, amount=amt,
                           note="Many small inbound transfers from unrelated senders")
            ts = self.at(d0 + pd.Timedelta(days=8))
            out = round(total * float(self.r.uniform(.85, .95)), 2)
            rid = self.tx(a, "Wire Out", out, ts, "Online", counterparty_country=str(self.r.choice(FUNNEL_DEST)),
                          counterparty_name=self.b.fake.company(), counterparty_account=f"SWIFT-{self.r.integers(10**9, 10**10)}")
            self.label("E2-02", "transactions", rid, customer=cid, account=a, ts=ts, amount=out,
                       note="Funds wired abroad within 48h of collection (pass-through account)")

    def e2_high_risk(self):
        c = self.t["customers"]
        e = self.t["employees"]
        for cid in self.customers_where(c.customer_since < START, 15):
            acct = self.chequing(cid)
            if not acct:
                continue
            br = self.cust.loc[cid].home_branch_id
            pb = self.r.choice(e[(e.role == "Personal Banker") & (e.branch_id == br)].employee_id.to_numpy())
            for _ in range(int(self.r.integers(2, 6))):
                ts = self.at(self.rand_day())
                amt = float(self.r.choice([10_000, 15_000, 20_000, 25_000, 50_000]))
                rid = self.tx(acct, "Wire Out", amt, ts, "Branch", processed_by=pb, counterparty_country=str(self.r.choice(HIGH_RISK)),
                              counterparty_name=self.b.fake.company(), counterparty_account=f"SWIFT-{self.r.integers(10**9, 10**10)}")
                self.label("E2-03", "transactions", rid, customer=cid, account=acct, ts=ts, amount=amt,
                           note="Round-amount wire to a high-risk jurisdiction")

    def e3_synthetic(self):
        e = self.t["employees"]
        for _ in range(6):
            self.ring += 1
            ring = f"R{self.ring}"
            share_phone = f"416-555-{self.r.integers(0, 10000):04d}"
            share_addr = self.b.fake.street_address()
            share_sin = self.b.sin_token()
            for k in range(int(self.r.integers(3, 5))):
                b = f"B{self.r.integers(1, 41):02d}"
                app = self.rand_day(30, 330)
                over = {"phone": share_phone} if k % 2 == 0 else {"address": share_addr}
                if k == 2:
                    over["sin_token"] = share_sin
                cid = self.new_customer(b, app - pd.Timedelta(days=int(self.r.integers(5, 40))),
                                        credit_history_months=int(self.r.integers(6, 20)), credit_score=int(self.r.integers(680, 740)),
                                        annual_income=round(float(self.r.uniform(70_000, 95_000)), -2), **over)
                self.new_account(cid, "Chequing", app - pd.Timedelta(days=3))
                officer = self.r.choice(e[(e.role == "Loan Officer") & (e.branch_id == b)].employee_id.to_numpy())
                lid, row = self._loan(cid, officer, "Personal Loan", round(float(self.r.uniform(15_000, 40_000)), -2),
                                      self.cust.loc[cid].annual_income, app, status="Default", days_past_due=int(self.r.integers(90, 160)))
                self.label("E3-01", "loans", lid, customer=cid, ts=app, amount=row["approved_amount"], ring=ring,
                           note="Applicant shares phone/address/SIN token with other recent applicants")
                self.label("E3-01", "customers", cid, customer=cid, ring=ring, note="Synthetic identity")

    def e3_thin(self):
        e = self.t["employees"]
        for _ in range(20):
            b = f"B{self.r.integers(1, 41):02d}"
            app = self.rand_day(30, 330)
            cid = self.new_customer(b, app - pd.Timedelta(days=int(self.r.integers(5, 60))),
                                    credit_history_months=int(self.r.integers(0, 10)), credit_score=int(self.r.integers(600, 660)),
                                    annual_income=round(float(self.r.uniform(45_000, 70_000)), -2))
            self.new_account(cid, "Chequing", app - pd.Timedelta(days=4))
            officer = self.r.choice(e[(e.role == "Loan Officer") & (e.branch_id == b)].employee_id.to_numpy())
            approve = self.r.random() < .6
            amt = round(float(self.r.uniform(40_000, 150_000)), -2)
            lid, row = self._loan(cid, officer, str(self.r.choice(["Personal Loan", "Auto Loan"])), amt,
                                  self.cust.loc[cid].annual_income, app,
                                  **({} if approve else dict(decision="Declined", approved_amount=np.nan, approver_id=np.nan,
                                                             funded_date=pd.NaT, disbursement_account_id=np.nan,
                                                             disbursement_account_owner=np.nan, status="Declined", days_past_due=np.nan)))
            self.label("E3-02", "loans", lid, customer=cid, ts=app, amount=amt, note="Under 12 months of credit history, large loan request")

    def e3_income(self):
        c = self.t["customers"]
        e = self.t["employees"]
        for cid in self.customers_where(self._payroll_customers(), 20):
            cust = self.cust.loc[cid]
            app = self.rand_day(30, 330)
            officer = self.r.choice(e[(e.role == "Loan Officer") & (e.branch_id == cust.home_branch_id)].employee_id.to_numpy())
            stated = round(cust.annual_income * float(self.r.uniform(2.5, 4)), -2)
            amt = round(float(self.r.uniform(35_000, 60_000)), -2)
            lid, row = self._loan(cid, officer, "Personal Loan", amt, stated, app)
            self.label("E3-03", "loans", lid, customer=cid, ts=app, amount=amt,
                       note=f"Stated income ${stated:,.0f} vs ~${cust.annual_income:,.0f}/yr seen in payroll deposits")

    # ------------------------------------------------------------ merge + re-number
    def merge(self):
        t = self.t
        for k, rows in self.extra.items():
            if rows:
                t[k] = pd.concat([t[k], pd.DataFrame(rows)], ignore_index=True)
        labels = pd.DataFrame(self.labels)
        # renumber event tables in time order so planted rows are not identifiable by ID
        for table, sort_col in (("transactions", "timestamp"), ("access_log", "timestamp"), ("account_change_log", "timestamp"),
                                ("loan_change_log", "timestamp"), ("teller_cash_log", "timestamp"), ("employee_trades", "timestamp"),
                                ("loans", "application_date")):
            col, pref, w = ID_FMT[table]
            df = t[table].sort_values([sort_col, col], kind="stable").reset_index(drop=True)
            mapping = dict(zip(df[col], [f"{pref}{i + 1:0{w}d}" for i in range(len(df))]))
            df[col] = df[col].map(mapping)
            t[table] = df
            m = labels.record_table == table
            labels.loc[m, "record_id"] = labels.loc[m, "record_id"].map(mapping)
            if table == "transactions":
                t["teller_cash_log"]["txn_id"] = t["teller_cash_log"].txn_id.map(mapping)
                t["transactions"]["reversed_txn_id"] = df.reversed_txn_id.map(mapping)
            if table == "loans":
                for tb, c in (("loan_change_log", "loan_id"), ("access_log", "linked_reference")):
                    t[tb][c] = t[tb][c].map(lambda v: mapping.get(v, v))
                tx = t["transactions"]
                m2 = tx.reason_code.astype(str).str.startswith("L0")
                tx.loc[m2, "reason_code"] = "Loan " + tx.loc[m2, "reason_code"].map(mapping)
        labels.insert(0, "label_id", [f"GT{i + 1:05d}" for i in range(len(labels))])
        t["customers"] = t["customers"].sort_values("customer_id").reset_index(drop=True)
        t["accounts"] = t["accounts"].sort_values("account_id").reset_index(drop=True)
        return t, labels
