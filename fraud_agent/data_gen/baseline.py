"""Baseline (normal) activity for the fictional Aurora Maple Bank.

Everything here is synthetic. Phone numbers use the fictional 555 exchange,
SINs are opaque tokens, and e-mail domains are invented.
Legitimate edge cases (overrides, reversals, large cash, travel) are included on
purpose so that detection rules have realistic false-positive pressure.
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np
import pandas as pd
from faker import Faker

BANK = "Aurora Maple Bank"
START = pd.Timestamp("2025-12-01")
END = pd.Timestamp("2026-11-30 23:59:59")
DAYS = 365
POSTAL_LETTERS = "ABCEGHJKLMNPRSTVWXYZ"
EMAIL_DOMAINS = ["maplemail.ca", "northpost.ca", "inboxly.com", "lakeshoremail.com", "trilliumnet.ca", "snowmail.ca"]

# (region, city, neighbourhood, postal letter, area code, size weight)
BRANCHES = [
    *[("Toronto", "Toronto", n, "M", ac, 1.6) for n, ac in [
        ("Financial District", "416"), ("Yorkville", "416"), ("Liberty Village", "647"), ("The Annex", "416"),
        ("Leslieville", "437"), ("North York Centre", "416"), ("Scarborough Town", "647"), ("Etobicoke", "416"),
        ("Danforth", "647"), ("Midtown", "416"), ("Queen West", "437"), ("Don Mills", "647")]],
    *[("GTA", c, "", "L", ac, 1.2) for c, ac in [
        ("Mississauga", "905"), ("Brampton", "905"), ("Markham", "289"), ("Vaughan", "905"), ("Oakville", "289"),
        ("Richmond Hill", "905"), ("Pickering", "365"), ("Oshawa", "905"), ("Burlington", "289"), ("Milton", "365")]],
    *[("Ottawa", c, n, "K", ac, 1.0) for c, n, ac in [
        ("Ottawa", "Centretown", "613"), ("Ottawa", "Glebe", "613"), ("Ottawa", "Westboro", "343"),
        ("Ottawa", "Orleans", "613"), ("Kanata", "", "613"), ("Nepean", "", "343")]],
    *[("Southwestern Ontario", c, n, l, ac, 0.9) for c, n, l, ac in [
        ("London", "Downtown", "N", "519"), ("London", "Masonville", "N", "226"), ("Windsor", "", "N", "519"),
        ("Kitchener", "", "N", "548"), ("Waterloo", "", "N", "519"), ("Guelph", "", "N", "226"),
        ("Hamilton", "Downtown", "L", "905"), ("Hamilton", "Mountain", "L", "289")]],
    *[("Northern Ontario", c, "", "P", ac, 0.6) for c, ac in [
        ("Sudbury", "705"), ("Thunder Bay", "807"), ("Sault Ste. Marie", "705"), ("North Bay", "705")]],
]

# role: (count, at_branch, approval_limit)
ROLES = {
    "Teller": (140, True, 5_000),
    "Personal Banker": (90, True, 25_000),
    "Loan Officer": (60, True, 500_000),
    "Branch Manager": (40, True, 1_000_000),
    "Regional Director": (5, False, 2_500_000),
    "Operations Specialist": (40, False, 50_000),
    "Call Centre Agent": (40, False, 2_500),
    "IT Administrator": (15, False, 0),
    "Fraud & Compliance Analyst": (15, False, 0),
    "HR & Payroll Specialist": (10, False, 0),
    "Finance & Accounting": (15, False, 0),
    "Credit Adjudicator": (10, False, 2_000_000),
    "Contractor (Outsourced)": (20, False, 0),
}

REGION_HOME_VALUE = {"Toronto": 1_100_000, "GTA": 950_000, "Ottawa": 650_000,
                     "Southwestern Ontario": 600_000, "Northern Ontario": 350_000}
FEES = [2.50, 4.95, 9.95, 16.95, 45.00]
US_CITIES = ["New York", "Buffalo", "Orlando", "Las Vegas", "Chicago", "Detroit"]
TRAVEL = [("United States", "US"), ("Mexico", "MX"), ("United Kingdom", "GB"), ("France", "FR"), ("Cuba", "CU")]
REMIT_COUNTRIES = ["United States", "United Kingdom", "India", "Philippines", "China", "Jamaica", "Italy", "Portugal"]
MERCHANT_CATS = ["Grocery", "Restaurants", "Gas", "Pharmacy", "Retail", "Online Retail", "Utilities", "Travel", "Entertainment"]


class Baseline:
    def __init__(self, seed: int = 42, scale: float = 1.0):
        self.rng = np.random.default_rng(seed)
        self.fake = Faker("en_CA")
        Faker.seed(seed)
        self.scale = scale
        self.t: dict[str, pd.DataFrame] = {}
        self._phones: set[str] = set()
        self._tokens: set[str] = set()

    # ------------------------------------------------------------ helpers
    def postal(self, letter: str) -> str:
        r, L = self.rng, POSTAL_LETTERS
        return f"{letter}{r.integers(1, 10)}{L[r.integers(len(L))]} {r.integers(0, 10)}{L[r.integers(len(L))]}{r.integers(0, 10)}"

    def phone(self, area: str) -> str:
        while True:
            p = f"{area}-555-{self.rng.integers(0, 10000):04d}"
            if p not in self._phones:
                self._phones.add(p)
                return p

    def sin_token(self) -> str:
        while True:
            t = "TKN-" + "".join(self.rng.choice(list("0123456789ABCDEF"), 10))
            if t not in self._tokens:
                self._tokens.add(t)
                return t

    def email(self, first: str, last: str, domain: str | None = None) -> str:
        domain = domain or EMAIL_DOMAINS[self.rng.integers(len(EMAIL_DOMAINS))]
        clean = lambda s: "".join(ch for ch in s.lower() if ch.isalpha())
        return f"{clean(first)}.{clean(last)}{self.rng.integers(1, 999)}@{domain}"

    def rand_days(self, n):
        return START + pd.to_timedelta(self.rng.integers(0, DAYS, n), unit="D")

    # ------------------------------------------------------------ build
    def build(self) -> dict[str, pd.DataFrame]:
        self.branches()
        self.employees()
        self.customers()
        self.accounts()
        self.loans()
        self.transactions()
        self.teller_cash_log()
        self.change_log()
        self.access_log()
        self.loan_change_log()
        self.trades()
        return self.t

    def branches(self):
        rows = [dict(branch_id=f"B{i + 1:02d}", branch_name=f"{c}{' - ' + n if n else ''}", city=c, region=r,
                     postal_letter=l, area_code=ac, size_weight=w) for i, (r, c, n, l, ac, w) in enumerate(BRANCHES)]
        rows.append(dict(branch_id="HQ", branch_name="Head Office - Toronto", city="Toronto", region="Toronto",
                         postal_letter="M", area_code="416", size_weight=0))
        self.t["branches"] = pd.DataFrame(rows)

    def employees(self):
        br = self.t["branches"]
        br_ids = br.branch_id[br.branch_id != "HQ"].tolist()
        w = br.size_weight[br.branch_id != "HQ"].to_numpy()
        w = w / w.sum()
        rows, eid = [], 0
        for role, (count, at_branch, limit) in ROLES.items():
            count = max(1, round(count * self.scale)) if role != "Branch Manager" else len(br_ids)
            if at_branch:
                base = {"Teller": 2, "Personal Banker": 2, "Loan Officer": 1, "Branch Manager": 1}[role]
                assign = [b for b in br_ids for _ in range(base)]
                assign += list(self.rng.choice(br_ids, max(0, count - len(assign)), p=w))
            else:
                assign = ["HQ"] * count
            for b in assign:
                eid += 1
                first, last = self.fake.first_name(), self.fake.last_name()
                brow = br.set_index("branch_id").loc[b]
                hire = pd.Timestamp("2004-01-01") + pd.Timedelta(days=int(self.rng.integers(0, 7900)))
                rows.append(dict(
                    employee_id=f"E{eid:04d}", first_name=first, last_name=last, role=role, branch_id=b,
                    department="Retail Branch Network" if at_branch else role.split(" ")[0],
                    hire_date=hire.normalize(), status="Active", termination_date=pd.NaT,
                    leave_start=pd.NaT, leave_end=pd.NaT, approval_limit=limit,
                    user_id=f"{first[0].lower()}{''.join(ch for ch in last.lower() if ch.isalpha())}{eid}",
                    work_email=f"{first.lower()}.{last.lower()}@auroramaplebank.example".replace(" ", ""),
                    phone=self.phone(brow.area_code), home_address=self.fake.street_address(),
                    home_city=brow.city, home_postal=self.postal(brow.postal_letter),
                    is_contractor=role.startswith("Contractor"), manager_id=None))
        emp = pd.DataFrame(rows)
        # managers
        bm = emp[emp.role == "Branch Manager"].set_index("branch_id").employee_id
        rd = emp[emp.role == "Regional Director"].employee_id.tolist()
        for i, r in emp.iterrows():
            if r.role == "Branch Manager":
                emp.loc[i, "manager_id"] = rd[i % len(rd)]
            elif r.branch_id != "HQ":
                emp.loc[i, "manager_id"] = bm[r.branch_id]
            elif r.role != "Regional Director":
                lead = emp[emp.role == r.role].employee_id.iloc[0]
                emp.loc[i, "manager_id"] = lead if lead != r.employee_id else rd[0]
        # terminations and leaves (normal HR churn)
        n = len(emp)
        term = self.rng.choice(n, int(n * 0.04), replace=False)
        emp.loc[term, "status"] = "Terminated"
        emp.loc[term, "termination_date"] = self.rand_days(len(term)).normalize()
        rest = np.setdiff1d(np.arange(n), term)
        leave = self.rng.choice(rest, int(n * 0.03), replace=False)
        ls = self.rand_days(len(leave)).normalize()
        emp.loc[leave, "leave_start"] = ls
        emp.loc[leave, "leave_end"] = ls + pd.to_timedelta(self.rng.integers(14, 60, len(leave)), unit="D")
        self.t["employees"] = emp

    def _customer_row(self, cid, branch, first=None, last=None, address=None, postal=None, age=None,
                      since=None, segment="Retail", phone=None):
        r = self.rng
        age = age if age is not None else int(r.choice([r.integers(18, 35), r.integers(35, 50), r.integers(50, 65),
                                                         r.integers(65, 80), r.integers(80, 95)],
                                                        p=[.26, .28, .27, .14, .05]))
        first = first or self.fake.first_name()
        last = last or self.fake.last_name()
        since = since if since is not None else START - pd.Timedelta(days=int(r.integers(30, 365 * min(age - 17, 35) + 31)))
        income = float(np.round(r.lognormal(11.05, 0.5), -2)) if age < 67 else float(np.round(r.lognormal(10.5, 0.4), -2))
        hist = int(max(0, (age - 18) * 12 * r.uniform(0.4, 1.0)))
        return dict(customer_id=cid, first_name=first, last_name=last,
                    date_of_birth=(START - pd.Timedelta(days=int(age * 365.25 + r.integers(0, 365)))).normalize(),
                    age=age, segment=segment, address=address or self.fake.street_address(), city=branch.city,
                    province="ON", postal_code=postal or self.postal(branch.postal_letter),
                    phone=phone or self.phone(branch.area_code), email=self.email(first, last),
                    sin_token=self.sin_token(), home_branch_id=branch.branch_id,
                    customer_since=since.normalize(), annual_income=income,
                    credit_score=int(np.clip(r.normal(712, 62), 350, 900)) if hist > 6 else int(r.integers(560, 680)),
                    credit_history_months=hist,
                    risk_rating=r.choice(["Low", "Medium", "High"], p=[.86, .12, .02]),
                    is_employee=False, employee_id=None, employer=self.fake.company())

    def customers(self):
        br = self.t["branches"].set_index("branch_id")
        emp = self.t["employees"]
        rows, cid = [], 0
        # staff banking: every employee is also a customer
        for _, e in emp.iterrows():
            cid += 1
            hb = e.branch_id if e.branch_id != "HQ" else "B01"
            b = _B(hb, br.loc[hb])
            row = self._customer_row(f"C{cid:06d}", b, e.first_name, e.last_name, e.home_address, e.home_postal,
                                     age=int(self.rng.integers(22, 64)), phone=e.phone)
            row.update(is_employee=True, employee_id=e.employee_id, employer=BANK, city=e.home_city,
                       home_branch_id=e.branch_id if e.branch_id != "HQ" else "B01")
            rows.append(row)
        # relatives living with ~90 employees (same surname + address)
        rel_emp = emp.sample(90, random_state=int(self.rng.integers(1e9)))
        for _, e in rel_emp.iterrows():
            for _ in range(int(self.rng.integers(1, 3))):
                cid += 1
                hb = e.branch_id if e.branch_id != "HQ" else "B01"
                row = self._customer_row(f"C{cid:06d}", _B(hb, br.loc[hb]), last=e.last_name, address=e.home_address, postal=e.home_postal)
                row["city"] = e.home_city
                rows.append(row)
        # general public
        bw = br[br.size_weight > 0]
        p = (bw.size_weight / bw.size_weight.sum()).to_numpy()
        n_target = int(10_000 * self.scale)
        homes = self.rng.choice(bw.index, n_target - cid, p=p)
        new_since = START + pd.to_timedelta(self.rng.integers(0, 300, len(homes)), unit="D")
        for i, h in enumerate(homes):
            cid += 1
            seg = "Small Business" if self.rng.random() < 0.10 else "Retail"
            since = new_since[i] if self.rng.random() < 0.06 else None
            rows.append(self._customer_row(f"C{cid:06d}", _B(h, br.loc[h]), since=since, segment=seg))
        cust = pd.DataFrame(rows)
        cust.loc[cust.customer_since > START, "credit_history_months"] = cust.credit_history_months.clip(upper=36)
        self.t["customers"] = cust

    def accounts(self):
        cust, emp = self.t["customers"], self.t["employees"]
        pbs = emp[emp.role == "Personal Banker"].groupby("branch_id").employee_id.apply(list).to_dict()
        r, rows, aid = self.rng, [], 0
        for c in cust.itertuples():
            products = ["Business Chequing"] if c.segment == "Small Business" else []
            products.append("Chequing")
            if r.random() < .55: products.append("Savings")
            if r.random() < .50: products.append("Credit Card")
            if r.random() < .08: products.append("Line of Credit")
            for p in products:
                aid += 1
                opened = c.customer_since + pd.Timedelta(days=int(r.integers(0, 120)))
                opened = min(opened, END - pd.Timedelta(days=5))
                status, last_act = "Active", pd.NaT
                if not c.is_employee and opened < START - pd.Timedelta(days=400):
                    pr = {"Savings": .09, "Chequing": .02}.get(p, 0) * (2.2 if c.age >= 70 else 1)
                    if r.random() < pr:
                        status = "Dormant"
                        last_act = START - pd.Timedelta(days=int(r.integers(380, 1800)))
                bal = {"Chequing": r.lognormal(8, 1.2), "Savings": r.lognormal(9.3, 1.3),
                       "Business Chequing": r.lognormal(10, 1.1)}.get(p, 0.0)
                if status == "Dormant":
                    bal = r.lognormal(10, 0.9)
                limit = {"Credit Card": float(r.choice([2000, 5000, 7500, 10000, 15000])),
                         "Line of Credit": float(r.choice([10000, 25000, 50000]))}.get(p, np.nan)
                rows.append(dict(account_id=f"A{aid:07d}", customer_id=c.customer_id, account_type=p,
                                 branch_id=c.home_branch_id, open_date=opened.normalize(), status=status,
                                 last_customer_activity=last_act, balance=round(float(bal), 2),
                                 credit_limit=limit,
                                 etransfer_daily_limit=3000.0 if p in ("Chequing", "Business Chequing") else np.nan,
                                 assigned_advisor_id=r.choice(pbs[c.home_branch_id])))
        self.t["accounts"] = pd.DataFrame(rows)

    def loans(self):
        cust, emp, br = self.t["customers"], self.t["employees"], self.t["branches"].set_index("branch_id")
        acc = self.t["accounts"]
        cheq = acc[acc.account_type == "Chequing"].drop_duplicates("customer_id").set_index("customer_id").account_id
        los = emp[emp.role == "Loan Officer"].groupby("branch_id").employee_id.apply(list).to_dict()
        adj = emp[emp.role == "Credit Adjudicator"].employee_id.tolist()
        r = self.rng
        pool = cust[(~cust.is_employee) & cust.age.between(21, 70) & (cust.customer_since < START)]
        n = int(1800 * self.scale)
        apps = pool.sample(n, random_state=int(r.integers(1e9)))
        rows = []
        for i, c in enumerate(apps.itertuples()):
            product = r.choice(["Mortgage", "Personal Loan", "HELOC", "Auto Loan"], p=[.45, .30, .10, .15])
            region = br.loc[c.home_branch_id].region
            value = appraiser = broker = np.nan
            if product in ("Mortgage", "HELOC"):
                value = round(REGION_HOME_VALUE[region] * r.lognormal(0, .22), -3)
                appraiser = f"AP-{r.integers(1, 26):02d}"
            if product == "Mortgage":
                amount = round(value * r.uniform(.5, .8), -3)
                broker = f"BR-{r.integers(1, 41):02d}" if r.random() < .3 else np.nan
            elif product == "HELOC":
                amount = round(value * r.uniform(.1, .3), -3)
            elif product == "Personal Loan":
                amount = round(r.uniform(5_000, 40_000), -2)
            else:
                amount = round(r.uniform(15_000, 60_000), -2)
            income = round(c.annual_income * r.uniform(.97, 1.03), -2)
            pay_factor = {"Mortgage": .065, "HELOC": .08, "Personal Loan": .25, "Auto Loan": .22}[product]
            dti = amount * pay_factor / income
            approve = (c.credit_score >= 600 and dti <= .44) or r.random() < .03
            officer = r.choice(los[c.home_branch_id])
            app_date = (START + pd.Timedelta(days=int(r.integers(0, 330)))).normalize()
            dec = app_date + pd.Timedelta(days=int(r.integers(1, 10)))
            approver = officer if amount <= 500_000 else r.choice(adj)
            funded = dec + pd.Timedelta(days=int(r.integers(7, 45) if product == "Mortgage" else r.integers(1, 5)))
            if approve:
                p_def = .015 if c.credit_score > 680 else .05
                status = r.choice(["Current", "Arrears", "Default"], p=[1 - p_def - .03, .03, p_def])
            else:
                status = "Declined"
            dpd = {"Current": 0, "Arrears": int(r.integers(30, 89)), "Default": int(r.integers(90, 240))}.get(status, np.nan)
            ext = product == "Mortgage"
            rows.append(dict(
                loan_id=f"L{i + 1:06d}", customer_id=c.customer_id, product=product, branch_id=c.home_branch_id,
                application_date=app_date, officer_id=officer, approver_id=approver if approve else np.nan,
                broker_id=broker, appraiser_id=appraiser, requested_amount=amount,
                approved_amount=amount if approve else np.nan, stated_income_initial=income, stated_income_final=income,
                credit_score=c.credit_score, credit_bureau_pulled=True, property_value=value,
                property_postal_fsa=c.postal_code[:3] if not np.isnan(value) else np.nan,
                ltv=round(amount / value, 3) if not np.isnan(value) else np.nan,
                interest_rate=round(float(r.uniform(4.3, 6.2) if product in ("Mortgage", "HELOC") else r.uniform(6.5, 11)), 2),
                term_months=int(r.choice([60, 300]) if product == "Mortgage" else r.choice([36, 48, 60])),
                decision="Approved" if approve else "Declined", decision_date=dec,
                funded_date=funded if approve else pd.NaT,
                disbursement_account_id=(f"EXT-LT-{r.integers(1000, 9999)}" if ext else cheq.get(c.customer_id)) if approve else np.nan,
                disbursement_account_owner=("Lawyer Trust Account" if ext else c.customer_id) if approve else np.nan,
                status=status, days_past_due=dpd))
        self.t["loans"] = pd.DataFrame(rows)

    # ------------------------------------------------------------ transactions
    def transactions(self):
        r = self.rng
        acc, cust, emp = self.t["accounts"], self.t["customers"].set_index("customer_id"), self.t["employees"]
        active = acc[acc.status == "Active"].copy()
        active["w"] = r.lognormal(0, .8, len(active))
        tellers = emp[emp.role == "Teller"].groupby("branch_id").employee_id.apply(list).to_dict()
        pbs = emp[emp.role == "Personal Banker"].groupby("branch_id").employee_id.apply(list).to_dict()
        bms = emp[emp.role == "Branch Manager"].set_index("branch_id").employee_id.to_dict()
        ccs = emp[emp.role == "Call Centre Agent"].employee_id.to_numpy()

        mix = {
            "Chequing": [("Debit Purchase", "POS", .33), ("e-Transfer Out", "Mobile", .06), ("e-Transfer Out", "Online", .04),
                         ("e-Transfer In", "Mobile", .08), ("Bill Payment", "Online", .12), ("Cash Withdrawal", "ATM", .07),
                         ("Cash Withdrawal", "Branch", .02), ("Cash Deposit", "Branch", .035), ("Cash Deposit", "ATM", .02),
                         ("Internal Transfer", "Online", .07), ("Cheque Deposit", "Mobile", .03), ("Wire Out", "Branch", .004),
                         ("Wire In", "Wire", .004), ("Service Fee", "System", .04), ("Fee Reversal", "Branch", .003),
                         ("Bill Payment", "Call Centre", .005)],
            "Business Chequing": [("Debit Purchase", "POS", .25), ("e-Transfer In", "Online", .15), ("e-Transfer Out", "Online", .10),
                                  ("Cash Deposit", "Branch", .10), ("Bill Payment", "Online", .15), ("Wire Out", "Branch", .02),
                                  ("Wire In", "Wire", .03), ("Cheque Deposit", "Mobile", .10), ("Service Fee", "System", .05),
                                  ("Internal Transfer", "Online", .05)],
            "Savings": [("Internal Transfer", "Online", .7), ("Interest", "System", .25), ("Cash Deposit", "Branch", .05)],
            "Credit Card": [("Credit Purchase", "POS", .62), ("Credit Purchase", "Online", .28), ("Card Payment", "Online", .08),
                            ("Service Fee", "System", .02)],
            "Line of Credit": [("LOC Advance", "Online", .6), ("LOC Payment", "Online", .4)],
        }
        share = {"Chequing": .66, "Business Chequing": .05, "Savings": .04, "Credit Card": .23, "Line of Credit": .02}
        n_total = int(150_000 * self.scale)
        frames = []
        for atype, items in mix.items():
            sub = active[active.account_type == atype]
            n = int(n_total * share[atype])
            idx = r.choice(len(sub), n, p=(sub.w / sub.w.sum()).to_numpy())
            probs = np.array([x[2] for x in items]); probs /= probs.sum()
            k = r.choice(len(items), n, p=probs)
            f = pd.DataFrame({"account_id": sub.account_id.to_numpy()[idx], "customer_id": sub.customer_id.to_numpy()[idx],
                              "branch_id": sub.branch_id.to_numpy()[idx],
                              "txn_type": [items[j][0] for j in k], "channel": [items[j][1] for j in k],
                              "open_date": sub.open_date.to_numpy()[idx]})
            frames.append(f)
        tx = pd.concat(frames, ignore_index=True)
        tx = pd.concat([tx, self._payroll(active)], ignore_index=True)
        n = len(tx)

        # timestamps by channel
        day = r.integers(0, DAYS, n)
        hour = r.uniform(7, 23, n)
        is_branch = tx.channel.isin(["Branch"]).to_numpy()
        hour[is_branch] = r.uniform(9.5, 16.5, is_branch.sum())
        hour[tx.channel.eq("Call Centre").to_numpy()] = r.uniform(8, 21, tx.channel.eq("Call Centre").sum())
        sysm = tx.channel.isin(["System", "Direct Deposit", "Wire"]).to_numpy()
        hour[sysm] = r.uniform(1, 6, sysm.sum())
        ts = START + pd.to_timedelta(day, unit="D") + pd.to_timedelta(hour * 3600, unit="s")
        pre = tx.ts_fixed.notna().to_numpy() if "ts_fixed" in tx else np.zeros(n, bool)
        ts = pd.Series(ts)
        if pre.any():
            ts[pre] = pd.to_datetime(tx.ts_fixed[pre]).to_numpy()
        # branch transactions on weekdays only
        wk = ts.dt.weekday.to_numpy()
        shift = np.where(is_branch & (wk >= 5), 7 - wk, 0)
        ts = ts + pd.to_timedelta(shift, unit="D")
        ts = ts.where(ts >= pd.Series(tx.open_date).to_numpy(), pd.Series(tx.open_date).to_numpy() + pd.Timedelta(hours=12))
        tx["timestamp"] = ts.dt.floor("s").clip(upper=END)

        # amounts
        t = tx.txn_type.to_numpy()
        amt = np.empty(n)
        def ln(mask, mu, s): amt[mask] = r.lognormal(mu, s, mask.sum())
        ln(t == "Debit Purchase", 3.5, .9); ln(t == "Credit Purchase", 3.8, 1.0)
        ln(np.isin(t, ["e-Transfer Out", "e-Transfer In"]), 5.0, .9); ln(t == "Bill Payment", 4.8, .7)
        ln(t == "Internal Transfer", 5.5, .9); ln(t == "Cheque Deposit", 6.0, 1.0)
        ln(np.isin(t, ["Wire Out", "Wire In"]), 8.3, .9); ln(np.isin(t, ["Card Payment", "LOC Payment", "LOC Advance"]), 6.0, .8)
        ln(t == "Cash Deposit", 6.2, 1.0); ln((t == "Cash Withdrawal"), 5.9, .8)
        atm_w = (t == "Cash Withdrawal") & (tx.channel.to_numpy() == "ATM")
        amt[atm_w] = r.choice([20, 40, 60, 80, 100, 200, 300, 500], atm_w.sum())
        amt[t == "Service Fee"] = r.choice(FEES, (t == "Service Fee").sum(), p=[.3, .35, .2, .1, .05])
        amt[t == "Fee Reversal"] = r.choice(FEES, (t == "Fee Reversal").sum())
        amt[t == "Interest"] = r.uniform(.5, 60, (t == "Interest").sum())
        biz = tx.account_id.isin(acc[acc.account_type == "Business Chequing"].account_id).to_numpy() & (t != "Service Fee") & (t != "Fee Reversal")
        amt[biz] *= 3
        pay = t == "Payroll Deposit"
        amt[pay] = tx.payroll_amount.to_numpy()[pay]
        amt = np.minimum(amt, np.where(np.isin(t, ["Cash Deposit"]), 9_400 + r.uniform(0, 4_000, n), 250_000))
        tx["amount"] = np.round(amt, 2)

        credit_types = {"e-Transfer In", "Cash Deposit", "Cheque Deposit", "Wire In", "Payroll Deposit",
                        "Fee Reversal", "Interest", "Card Payment", "LOC Payment"}
        tx["direction"] = np.where(np.isin(t, list(credit_types)), "Credit", "Debit")

        # people, devices and places
        proc = np.full(n, None, dtype=object)
        appr = np.full(n, None, dtype=object)
        ticket = np.full(n, None, dtype=object)
        for i in np.flatnonzero(is_branch):
            b = tx.branch_id.iat[i]
            if t[i] in ("Wire Out", "Fee Reversal"):
                proc[i] = r.choice(pbs[b])
            else:
                proc[i] = r.choice(tellers[b])
            if t[i] == "Fee Reversal":
                ticket[i] = f"CRM-{r.integers(100000, 999999)}"
            if t[i] == "Wire Out" and amt[i] > 10_000:
                appr[i] = bms[b]
        cc = tx.channel.eq("Call Centre").to_numpy()
        proc[cc] = r.choice(ccs, cc.sum())
        tx["processed_by"] = proc
        tx["approved_by"] = appr
        tx["reference_ticket"] = ticket
        ch = tx.channel.to_numpy()
        tx["auth_method"] = np.select(
            [ch == "Branch", ch == "ATM", ch == "POS", np.isin(ch, ["Online", "Mobile"]), ch == "Call Centre"],
            ["ID Verified", "Chip & PIN", "Chip/Tap", "Password + MFA", "Voice Verification"], "System")
        digital = np.isin(ch, ["Online", "Mobile"])
        dev_no = r.integers(1, 3, n)
        tx["device_id"] = np.where(digital, "D-" + tx.customer_id.str[1:] + "-" + dev_no.astype(str), None)
        city = cust.city.reindex(tx.customer_id).to_numpy().astype(object)
        country = np.full(n, "Canada", dtype=object)
        card = np.isin(ch, ["POS"])
        other_on = card & (r.random(n) < .05)
        city[other_on] = r.choice(["Toronto", "Ottawa", "Mississauga", "Hamilton", "London", "Niagara Falls", "Barrie"], other_on.sum())
        tx["city"] = np.where(np.isin(ch, ["POS", "ATM", "Branch"]), city, None)
        tx["country"] = np.where(np.isin(ch, ["POS", "ATM", "Branch", "Online", "Mobile"]), country, None)
        tx["ip_country"] = np.where(digital, "CA", None)
        tx["merchant_category"] = np.where(np.isin(t, ["Debit Purchase", "Credit Purchase"]),
                                           r.choice(MERCHANT_CATS, n), None)
        # counterparties
        cp_name = np.full(n, None, dtype=object); cp_acct = np.full(n, None, dtype=object); cp_ctry = np.full(n, None, dtype=object)
        et = np.isin(t, ["e-Transfer Out", "e-Transfer In"])
        cp_name[et] = [self.fake.name() for _ in range(et.sum())]
        cp_acct[et] = ["EXT-" + str(x) for x in r.integers(10**7, 10**8, et.sum())]
        cp_ctry[et] = "Canada"
        wi = np.isin(t, ["Wire Out", "Wire In"])
        cp_name[wi] = [self.fake.company() for _ in range(wi.sum())]
        cp_acct[wi] = ["SWIFT-" + str(x) for x in r.integers(10**9, 10**10, wi.sum())]
        cp_ctry[wi] = r.choice(REMIT_COUNTRIES + ["Canada"] * 4, wi.sum())
        bp = t == "Bill Payment"
        cp_name[bp] = r.choice(["Toronto Hydro (sim)", "City Water (sim)", "Ontario Gas Co (sim)", "Telecom Co (sim)",
                                "Insurance Co (sim)", "Property Tax (sim)", "Credit Card - Other Bank (sim)"], bp.sum())
        cp_name[pay] = tx.payroll_employer.to_numpy()[pay]
        tx["counterparty_name"], tx["counterparty_account"], tx["counterparty_country"] = cp_name, cp_acct, cp_ctry
        tx["reversed_txn_id"] = None
        tx["reason_code"] = np.where(t == "Fee Reversal", "Customer goodwill", None)

        # travellers: foreign POS clustered inside a trip window
        cc_acc = active[active.account_type == "Credit Card"]
        travellers = cc_acc.sample(frac=.04, random_state=int(r.integers(1e9))).account_id
        for a in travellers:
            rows = tx.index[(tx.account_id == a) & (tx.channel == "POS")]
            if len(rows) < 3:
                continue
            ctry, _ = TRAVEL[r.integers(len(TRAVEL))]
            trip0 = tx.loc[rows[0], "timestamp"].normalize()
            pick = rows[: int(r.integers(2, min(6, len(rows)) + 1))]
            tx.loc[pick, "timestamp"] = [trip0 + pd.Timedelta(days=int(d), hours=float(h)) for d, h in
                                         zip(r.integers(0, 8, len(pick)), r.uniform(9, 22, len(pick)))]
            tx.loc[pick, "country"] = ctry
            tx.loc[pick, "city"] = r.choice(US_CITIES) if ctry == "United States" else ctry + " (city)"
        tx = tx.drop(columns=[c for c in ["open_date", "payroll_amount", "payroll_employer", "ts_fixed"] if c in tx])
        tx = tx.sort_values("timestamp").reset_index(drop=True)
        tx.insert(0, "txn_id", [f"T{i + 1:08d}" for i in range(len(tx))])

        # legitimate reversals (supervisor approved, same day)
        br_tx = tx[(tx.channel == "Branch") & tx.txn_type.isin(["Cash Deposit", "Cash Withdrawal"])]
        rev = br_tx.sample(int(len(br_tx) * .006), random_state=int(r.integers(1e9)))
        rrows = []
        for o in rev.itertuples():
            rrows.append(dict(account_id=o.account_id, customer_id=o.customer_id, branch_id=o.branch_id,
                              txn_type="Reversal", channel="Branch", timestamp=o.timestamp + pd.Timedelta(minutes=int(r.integers(2, 90))),
                              amount=o.amount, direction="Debit" if o.direction == "Credit" else "Credit",
                              processed_by=o.processed_by, approved_by=bms[o.branch_id], auth_method="ID Verified",
                              city=o.city, country="Canada", reversed_txn_id=o.txn_id, reason_code="Keying error"))
        rdf = pd.DataFrame(rrows)
        rdf.insert(0, "txn_id", [f"T{len(tx) + i + 1:08d}" for i in range(len(rdf))])
        # legitimate supervisor overrides on branch withdrawals (customer known, ID not scanned)
        ov = tx.index[(tx.channel == "Branch") & (tx.txn_type == "Cash Withdrawal")]
        ov = r.choice(ov, max(1, int(len(ov) * .004)), replace=False)
        tx.loc[ov, "auth_method"] = "Supervisor Override"
        tx.loc[ov, "approved_by"] = tx.loc[ov, "branch_id"].map(bms)
        self.t["transactions"] = pd.concat([tx, rdf], ignore_index=True)

    def _payroll(self, active):
        """Monthly payroll deposits for loan applicants, staff and ~30% of other customers."""
        r = self.rng
        cust = self.t["customers"]
        cheq = active[active.account_type == "Chequing"].drop_duplicates("customer_id")
        loan_c = set(self.t["loans"].customer_id)
        keep = cheq[cheq.customer_id.isin(loan_c) | cheq.customer_id.isin(cust[cust.is_employee].customer_id)
                    | (r.random(len(cheq)) < .12)]
        c = cust.set_index("customer_id").loc[keep.customer_id]
        working = c.age < 67
        keep, c = keep[working.to_numpy()], c[working]
        rows = []
        for a, cid, b, inc, emp, opened in zip(keep.account_id, keep.customer_id, keep.branch_id, c.annual_income,
                                               c.employer, keep.open_date):
            net = inc * .72 / 12
            for m in range(12):
                d = (START + pd.DateOffset(months=m)).replace(day=int(r.choice([15, 25, 28])))
                if d < opened:
                    continue
                rows.append(dict(account_id=a, customer_id=cid, branch_id=b, txn_type="Payroll Deposit",
                                 channel="Direct Deposit", open_date=opened, ts_fixed=d + pd.Timedelta(hours=3),
                                 payroll_amount=round(net * r.uniform(.97, 1.03), 2), payroll_employer=emp))
        return pd.DataFrame(rows)

    def teller_cash_log(self):
        r = self.rng
        tx = self.t["transactions"]
        cash = tx[(tx.channel == "Branch") & tx.txn_type.isin(["Cash Deposit", "Cash Withdrawal"])]
        log = pd.DataFrame({"txn_id": cash.txn_id, "timestamp": cash.timestamp, "teller_id": cash.processed_by,
                            "branch_id": cash.branch_id, "txn_type": cash.txn_type,
                            "slip_amount": cash.amount, "posted_amount": cash.amount}).reset_index(drop=True)
        err = r.random(len(log)) < .004
        log.loc[err, "slip_amount"] = log.loc[err, "posted_amount"] + r.choice([-20, -10, -5, 5, 10, 20], err.sum())
        log["variance"] = (log.slip_amount - log.posted_amount).round(2)
        log["drawer_balanced_eod"] = ~err  # honest errors show up as drawer over/short
        log.insert(0, "cash_log_id", [f"TC{i + 1:07d}" for i in range(len(log))])
        self.t["teller_cash_log"] = log

    def change_log(self):
        r = self.rng
        acc, cust, emp = self.t["accounts"], self.t["customers"], self.t["employees"]
        act = acc[acc.status == "Active"]
        ccs = emp[emp.role == "Call Centre Agent"].employee_id.to_numpy()
        pbs = emp[emp.role == "Personal Banker"].groupby("branch_id").employee_id.apply(list).to_dict()
        n = int(9_000 * self.scale)
        types = ["Email Change", "Phone Change", "Address Change", "Payee Added", "Online Limit Change", "Password Reset"]
        k = r.choice(len(types), n, p=[.16, .10, .08, .38, .06, .22])
        a = act.sample(n, replace=True, random_state=int(r.integers(1e9)))
        ts = START + pd.to_timedelta(r.integers(0, DAYS, n), unit="D") + pd.to_timedelta(r.uniform(7, 23, n) * 3600, unit="s")
        emp_init = r.random(n) < .18
        rows = []
        cmap = cust.set_index("customer_id")
        for i in range(n):
            ctype, cid, b = types[k[i]], a.customer_id.iat[i], a.branch_id.iat[i]
            c = cmap.loc[cid]
            e_id = chan = tick = dev = None
            verified = True
            if emp_init[i] and ctype != "Password Reset":
                if r.random() < .5:
                    e_id, chan = r.choice(ccs), "Call Centre"
                else:
                    e_id, chan = r.choice(pbs[b]), "Branch"
                tick = f"CRM-{r.integers(100000, 999999)}" if r.random() > .02 else None  # 2% sloppy but legit
            else:
                chan = r.choice(["Mobile", "Online"])
                dev = f"D-{cid[1:]}-{r.integers(1, 3)}"
            old, new = {
                "Email Change": (c.email, self.email(c.first_name, c.last_name)),
                "Phone Change": (c.phone, f"{c.phone[:3]}-555-{r.integers(0, 10000):04d}"),
                "Address Change": (c.address, self.fake.street_address()),
                "Payee Added": (None, f"{self.fake.name()} | EXT-{r.integers(10**7, 10**8)}"),
                "Online Limit Change": ("3000", str(r.choice([5000, 10000]))),
                "Password Reset": (None, "reset"),
            }[ctype]
            rows.append(dict(timestamp=ts[i].floor("s"), customer_id=cid, account_id=a.account_id.iat[i], change_type=ctype,
                             old_value=old, new_value=new, initiated_by="Employee" if e_id else "Customer",
                             employee_id=e_id, channel=chan, device_id=dev, ip_country="CA" if dev else None,
                             request_ticket=tick, verification_passed=verified))
        df = pd.DataFrame(rows).sort_values("timestamp").reset_index(drop=True)
        df.insert(0, "change_id", [f"CH{i + 1:07d}" for i in range(len(df))])
        self.t["account_change_log"] = df

    def access_log(self):
        r = self.rng
        emp, cust = self.t["employees"], self.t["customers"]
        days = pd.date_range(START, END.normalize(), freq="D")
        workdays = days[days.weekday < 5]
        rows = []
        # one login per working day (respecting termination and leave)
        for e in emp.itertuples():
            ok = np.ones(len(workdays), bool)
            if pd.notna(e.termination_date):
                ok &= workdays < e.termination_date
            if pd.notna(e.leave_start):
                ok &= ~((workdays >= e.leave_start) & (workdays <= e.leave_end))
            ok &= r.random(len(workdays)) > .06  # vacation / sick days
            d = workdays[ok]
            h0 = 6.5 if e.role == "Call Centre Agent" else 7.8
            tms = d + pd.to_timedelta(r.uniform(h0, h0 + 2.5, len(d)) * 3600, unit="s")
            loc = e.branch_id
            for tm in tms:
                rows.append((tm.floor("s"), e.employee_id, "Login", None, None, None, loc, "CA", f"WS-{e.employee_id}", None, None))
        # customer profile views
        roles_w = {"Teller": 1.0, "Personal Banker": 2.2, "Loan Officer": 1.6, "Branch Manager": .8,
                   "Call Centre Agent": 3.0, "Operations Specialist": 1.5, "Fraud & Compliance Analyst": 1.5,
                   "Credit Adjudicator": 1.2}
        viewers = emp[emp.role.isin(roles_w)]
        w = viewers.role.map(roles_w).to_numpy(); w = w / w.sum()
        n = int(110_000 * self.scale)
        vi = r.choice(len(viewers), n, p=w)
        by_branch = cust.groupby("home_branch_id").customer_id.apply(np.array).to_dict()
        all_c = cust.customer_id.to_numpy()
        reasons = ["Customer Request", "Transaction Servicing", "Account Review", "Loan Application", "Inbound Call",
                   "Alert Investigation"]
        vday = r.choice(workdays, n)
        for j in range(n):
            e = viewers.iloc[vi[j]]
            if e.branch_id != "HQ" and r.random() < .92:
                c = r.choice(by_branch[e.branch_id])
            else:
                c = r.choice(all_c)
            tm = pd.Timestamp(vday[j]) + pd.Timedelta(hours=float(r.uniform(9, 17 if e.role != "Call Centre Agent" else 21)))
            reason = r.choice(reasons) if r.random() > .03 else None
            ev = "Customer Search" if r.random() < .15 else "Profile View"
            rows.append((tm.floor("s"), e.employee_id, ev, c, None, 1, e.branch_id, "CA", f"WS-{e.employee_id}", reason, None))
        # credit bureau pulls tied to loans, plus card applications
        for l in self.t["loans"].itertuples():
            tm = l.application_date + pd.Timedelta(hours=float(r.uniform(9.5, 16.5)))
            rows.append((tm.floor("s"), l.officer_id, "Credit Bureau Pull", l.customer_id, None, 1, l.branch_id, "CA",
                         f"WS-{l.officer_id}", "Loan Application", l.loan_id))
        pbs = emp[emp.role == "Personal Banker"]
        for _ in range(int(900 * self.scale)):
            e = pbs.iloc[r.integers(len(pbs))]
            c = r.choice(by_branch[e.branch_id])
            tm = pd.Timestamp(r.choice(workdays)) + pd.Timedelta(hours=float(r.uniform(9.5, 16.5)))
            rows.append((tm.floor("s"), e.employee_id, "Credit Bureau Pull", c, None, 1, e.branch_id, "CA",
                         f"WS-{e.employee_id}", "Card Application", f"CARDAPP-{r.integers(10**5, 10**6)}"))
        # report exports by back-office roles
        exp_roles = {"Operations Specialist": (10, 400), "Fraud & Compliance Analyst": (50, 1500), "Finance & Accounting": (10, 300)}
        for role, (lo, hi) in exp_roles.items():
            es = emp[emp.role == role]
            for _ in range(int(700 * self.scale)):
                e = es.iloc[r.integers(len(es))]
                tm = pd.Timestamp(r.choice(workdays)) + pd.Timedelta(hours=float(r.uniform(8.5, 18)))
                rows.append((tm.floor("s"), e.employee_id, "Report Export", None, None, int(r.integers(lo, hi)), "HQ",
                             "CA", f"WS-{e.employee_id}", "Scheduled Reporting", None))
        df = pd.DataFrame(rows, columns=["timestamp", "employee_id", "event_type", "customer_id", "account_id",
                                         "records_count", "location", "ip_country", "device_id", "business_reason",
                                         "linked_reference"])
        df = df.sort_values("timestamp").reset_index(drop=True)
        df.insert(0, "event_id", [f"AL{i + 1:08d}" for i in range(len(df))])
        self.t["access_log"] = df

    def loan_change_log(self):
        r = self.rng
        loans, emp = self.t["loans"], self.t["employees"]
        adj = emp[emp.role == "Credit Adjudicator"].employee_id.to_numpy()
        bms = emp[emp.role == "Branch Manager"].set_index("branch_id").employee_id.to_dict()
        appr = loans[loans.decision == "Approved"]
        rows = []
        # legit small income corrections before decision, with documents
        for l in loans.sample(int(len(loans) * .03), random_state=int(r.integers(1e9))).itertuples():
            new = round(l.stated_income_initial * r.uniform(.92, 1.08), -2)
            rows.append(dict(timestamp=l.application_date + pd.Timedelta(hours=float(r.uniform(10, 16))), loan_id=l.loan_id,
                             employee_id=l.officer_id, field="stated_income", old_value=l.stated_income_initial,
                             new_value=new, second_approver_id=None, document_ref=f"DOC-{r.integers(10**5, 10**6)}",
                             reason="Updated pay stub"))
            loans.loc[loans.loan_id == l.loan_id, "stated_income_final"] = new
        for l in appr.sample(int(len(appr) * .12), random_state=int(r.integers(1e9))).itertuples():
            kind = r.choice(["interest_rate", "due_date", "credit_limit"], p=[.5, .3, .2])
            tm = max(l.funded_date, START) + pd.Timedelta(days=int(r.integers(10, 200)), hours=float(r.uniform(9, 16)))
            if tm > END:
                continue
            old, new = {"interest_rate": (l.interest_rate, round(l.interest_rate + r.choice([-.25, .25, .5]), 2)),
                        "due_date": ("current", "+30 days deferral"),
                        "credit_limit": (l.approved_amount, round(l.approved_amount * 1.1, -2))}[kind]
            rows.append(dict(timestamp=tm.floor("s"), loan_id=l.loan_id, employee_id=l.officer_id, field=kind,
                             old_value=old, new_value=new,
                             second_approver_id=r.choice(adj) if kind != "due_date" else bms[l.branch_id],
                             document_ref=f"DOC-{r.integers(10**5, 10**6)}",
                             reason={"interest_rate": "Rate renewal", "due_date": "Hardship deferral",
                                     "credit_limit": "Customer request"}[kind]))
        df = pd.DataFrame(rows).sort_values("timestamp").reset_index(drop=True)
        df.insert(0, "loan_change_id", [f"LC{i + 1:06d}" for i in range(len(df))])
        self.t["loan_change_log"] = df

    def trades(self):
        r = self.rng
        emp = self.t["employees"]
        tickers = ["NPE", "GLW", "BRX", "TML", "QRN", "VAL", "HDX", "SPK", "LMN", "CRV", "OTA", "ZEN", "MPL", "FRX",
                   "KLD", "WVE", "AUR", "BCN", "DLT", "STM"]
        names = {t: f"{t} Holdings (fictional)" for t in tickers}
        restricted = pd.DataFrame([
            dict(ticker="TML", company=names["TML"], added_date=pd.Timestamp("2026-02-02"), announcement_date=pd.Timestamp("2026-03-16"), removed_date=pd.Timestamp("2026-03-20"), deal_codename="Project Birch"),
            dict(ticker="QRN", company=names["QRN"], added_date=pd.Timestamp("2026-05-04"), announcement_date=pd.Timestamp("2026-06-22"), removed_date=pd.Timestamp("2026-06-26"), deal_codename="Project Heron"),
            dict(ticker="HDX", company=names["HDX"], added_date=pd.Timestamp("2026-08-10"), announcement_date=pd.Timestamp("2026-09-14"), removed_date=pd.Timestamp("2026-09-18"), deal_codename="Project Cedar"),
        ])
        traders = emp[emp.role.isin(["Finance & Accounting", "IT Administrator", "Operations Specialist", "Branch Manager",
                                     "Regional Director", "Credit Adjudicator"])].sample(frac=.6, random_state=int(r.integers(1e9)))
        rows = []
        for _ in range(int(1500 * self.scale)):
            e = traders.employee_id.iat[r.integers(len(traders))]
            tk = r.choice(tickers)
            tm = START + pd.Timedelta(days=int(r.integers(0, DAYS)), hours=float(r.uniform(9.5, 16)))
            rl = restricted[restricted.ticker == tk]
            if len(rl) and rl.added_date.iat[0] <= tm <= rl.removed_date.iat[0]:
                continue  # compliant staff do not trade restricted names
            rows.append(dict(timestamp=tm.floor("s"), employee_id=e, ticker=tk, side=r.choice(["Buy", "Sell"]),
                             quantity=int(r.integers(10, 500)), price=round(float(r.uniform(8, 120)), 2),
                             preclearance_id=f"PC-{r.integers(10**4, 10**5)}" if r.random() < .7 else None))
        df = pd.DataFrame(rows).sort_values("timestamp").reset_index(drop=True)
        df.insert(0, "trade_id", [f"TR{i + 1:06d}" for i in range(len(df))])
        self.t["employee_trades"] = df
        self.t["restricted_list"] = restricted


def _B(bid, row):
    """Branch row with its id attached (Series from .loc drops the index name)."""
    row = row.copy()
    row["branch_id"] = bid
    return row
