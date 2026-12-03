"""EXT-1 Payments & Card sub-agent (external fraud against customers)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.derive import OUTFLOW_TYPES, device_first_seen
from .base_agent import BaseAgent, ev, money, rule

CARD = ["Credit Purchase", "Debit Purchase"]
FAST_OUT = ["e-Transfer Out", "Wire Out"]


class PaymentsCardAgent(BaseAgent):
    agent_id = "EXT-1"
    name = "Payments & Card"
    category = "External"

    # ---------------------------------------------------------------- E1-01
    @rule("EXT1-R01", "E1-01", "Account takeover: reset from a new device, then money out", ("account_change_log", "transactions"))
    def account_takeover(self, data, p, ctx):
        ch, tx = data["account_change_log"], data["transactions"]
        hrs, min_out = p.get("window_hours", 24), p.get("min_outflow", 1000)
        first = device_first_seen(data)
        rs = ch[(ch.change_type == "Password Reset") & ch.device_id.notna()]
        rs = rs.merge(first, on=["customer_id", "device_id"])
        rs = rs[rs.first_seen >= rs.timestamp]  # the reset is the device's first appearance
        out_tx = tx[tx.txn_type.isin(OUTFLOW_TYPES) & (tx.direction == "Debit") & tx.device_id.notna()]
        m = rs.merge(out_tx[["txn_id", "customer_id", "device_id", "timestamp", "amount", "account_id"]],
                     on=["customer_id", "device_id"], suffixes=("", "_tx"))
        m = m[(m.timestamp_tx >= m.timestamp) & (m.timestamp_tx <= m.timestamp + pd.Timedelta(hours=hrs))]
        out = []
        for cid_reset, g in m.groupby("change_id"):
            r = g.iloc[0]
            if g.amount.sum() < min_out:
                continue
            other = ch[(ch.customer_id == r.customer_id) & (ch.device_id == r.device_id) & (ch.change_id != cid_reset)
                       & (ch.timestamp >= r.timestamp) & (ch.timestamp <= r.timestamp + pd.Timedelta(hours=hrs))]
            foreign = pd.notna(r.ip_country) and r.ip_country != "CA"
            out.append(dict(
                entity_type="Customer", entity_id=r.customer_id, severity="Critical",
                reason=(f"Password reset from never-seen device {r.device_id}"
                        + (f" (IP country {r.ip_country})" if foreign else "")
                        + (f", then {', '.join(other.change_type.str.lower())}" if len(other) else "")
                        + f", then {len(g)} outflow(s) totalling {money(g.amount.sum())} within {hrs}h. Likely account takeover."),
                evidence=ev("account_change_log", [cid_reset, *other.change_id]) + ev("transactions", g.txn_id),
                event_time=r.timestamp, amount=g.amount.sum(), customer_id=r.customer_id, account_id=r.account_id_tx))
        return out

    # ---------------------------------------------------------------- E1-02
    @rule("EXT1-R02", "E1-02", "Card testing: burst of tiny charges, then large purchases", ("transactions",))
    def card_testing(self, data, p, ctx):
        tx = data["transactions"]
        small, k, mins = p.get("small_amount", 5.0), p.get("min_small", 5), p.get("burst_minutes", 60)
        card = tx[tx.txn_type.isin(CARD)]
        s = card[card.amount < small].sort_values("timestamp")
        cand = s.groupby("account_id").size()
        out = []
        for acct in cand[cand >= k].index:
            g = s[s.account_id == acct]
            t = g.timestamp.to_numpy()
            j = np.searchsorted(t, t + np.timedelta64(int(mins * 60), "s"), side="right")
            starts = np.flatnonzero(j - np.arange(len(t)) >= k)
            if not len(starts):
                continue
            idx = sorted({i for st in starts for i in range(st, j[st])})
            burst = g.iloc[idx]
            end = burst.timestamp.max()
            keys = set(burst.device_id.dropna()) | set()
            ips = set(burst.ip_country.dropna())
            follow = card[(card.account_id == acct) & (card.timestamp > end)
                          & (card.timestamp <= end + pd.Timedelta(hours=p.get("followup_hours", 6))) & (card.amount >= small)]
            follow = follow[follow.device_id.isin(keys) | follow.ip_country.isin(ips)]
            out.append(dict(
                entity_type="Customer", entity_id=burst.customer_id.iloc[0],
                severity="Critical" if len(follow) else "High",
                reason=(f"{len(burst)} card charges under {money(small)} within {mins} minutes"
                        + (f" from IP country {', '.join(sorted(ips))}" if ips else "")
                        + (f", followed by {len(follow)} purchase(s) totalling {money(follow.amount.sum())}" if len(follow) else "")
                        + ". Pattern of stolen-card testing."),
                evidence=ev("transactions", list(burst.txn_id) + list(follow.txn_id)), event_time=burst.timestamp.min(),
                amount=follow.amount.sum(), customer_id=burst.customer_id.iloc[0], account_id=acct))
        return out

    # ---------------------------------------------------------------- E1-03
    @rule("EXT1-R03", "E1-03", "New payee, then an unusually large transfer", ("account_change_log", "transactions", "customers"))
    def new_payee_large_transfer(self, data, p, ctx):
        ch, tx, cust = data["account_change_log"], data["transactions"], data["customers"]
        hrs, floor, mult = p.get("window_hours", 48), p.get("min_amount", 3000), p.get("typical_multiple", 3.0)
        age = cust.set_index("customer_id").age
        vul = self.general.get("vulnerable_age", 65)
        pa = ch[(ch.change_type == "Payee Added") & ch.employee_id.isna()]
        out_tx = tx[tx.txn_type.isin(FAST_OUT) & (tx.direction == "Debit") & (tx.amount >= floor)]
        m = pa.merge(out_tx[["txn_id", "account_id", "timestamp", "amount", "txn_type"]], on="account_id", suffixes=("", "_tx"))
        m = m[(m.timestamp_tx >= m.timestamp) & (m.timestamp_tx <= m.timestamp + pd.Timedelta(hours=hrs))]
        # typical payment = median of the customer's outflows BEFORE the payee was added (0 if no history)
        hist = tx[tx.txn_type.isin(OUTFLOW_TYPES) & (tx.direction == "Debit") & tx.customer_id.isin(m.customer_id)]
        hist = hist.groupby("customer_id")[["timestamp", "amount"]]
        typical = {}
        for chg, cid, t0 in m[["change_id", "customer_id", "timestamp"]].drop_duplicates("change_id").itertuples(index=False):
            h = hist.get_group(cid) if cid in hist.groups else None
            prior = h[h.timestamp < t0].amount if h is not None else pd.Series(dtype=float)
            typical[chg] = float(prior.median()) if len(prior) else 0.0
        m = m[m.amount >= mult * m.change_id.map(typical)]
        out = []
        for chg, g in m.groupby("change_id"):
            r = g.iloc[0]
            base = typical[chg]
            lim = ch[(ch.account_id == r.account_id) & (ch.change_type == "Online Limit Change")
                     & (ch.timestamp >= r.timestamp) & (ch.timestamp <= g.timestamp_tx.max())]
            a = age.get(r.customer_id)
            senior = pd.notna(a) and a >= vul
            out.append(dict(
                entity_type="Customer", entity_id=r.customer_id, severity="Critical" if senior or len(lim) else "High",
                reason=(f"New payee added, then {len(g)} {'/'.join(g.txn_type.unique())} totalling {money(g.amount.sum())} "
                        f"within {hrs}h, "
                        + (f"{g.amount.max() / base:.0f}x the customer's typical payment of {money(base)}" if base > 0
                           else "with no earlier outgoing payments on record")
                        + (" after a limit increase" if len(lim) else "")
                        + (f"; customer is {a:.0f} (scam-vulnerable age)" if senior else "") + "."),
                evidence=ev("account_change_log", [chg, *lim.change_id]) + ev("transactions", g.txn_id),
                event_time=r.timestamp, amount=g.amount.sum(), customer_id=r.customer_id, account_id=r.account_id))
        return out

    # ---------------------------------------------------------------- E1-04
    @rule("EXT1-R04", "E1-04", "Same card used in two countries too close in time", ("transactions",))
    def geo_impossibility(self, data, p, ctx):
        tx = data["transactions"]
        w = pd.Timedelta(minutes=p.get("window_minutes", 180))
        pos = tx[(tx.channel == "POS") & tx.country.notna()].sort_values(["account_id", "timestamp"])
        prev = pos.groupby("account_id")[["txn_id", "timestamp", "country", "city"]].shift()
        hit = pos[(prev.country.notna()) & (pos.country != prev.country) & ((pos.timestamp - prev.timestamp) <= w)]
        out = []
        for i, r in hit.iterrows():
            pr = prev.loc[i]
            gap = (r.timestamp - pr.timestamp).total_seconds() / 60
            fallback = "fallback" in str(r.auth_method).lower() or "magstripe" in str(r.auth_method).lower()
            out.append(dict(
                entity_type="Customer", entity_id=r.customer_id, severity="Critical" if fallback else "High",
                reason=(f"Card used in {pr.city}, {pr.country} and {r.city}, {r.country} {gap:.0f} minutes apart"
                        + (" (second swipe used magstripe fallback, typical of a cloned card)" if fallback else "") + "."),
                evidence=ev("transactions", [pr.txn_id, r.txn_id]), event_time=r.timestamp, amount=r.amount,
                customer_id=r.customer_id, account_id=r.account_id))
        return out
