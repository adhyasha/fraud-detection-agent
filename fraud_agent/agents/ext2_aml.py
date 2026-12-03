"""EXT-2 AML sub-agent (money laundering typologies; FINTRAC / PCMLTFA context).

A finding here is a lead for the AML team to assess for a Suspicious
Transaction Report. It is not itself an STR decision.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .base_agent import BaseAgent, ev, money, rule

OUT = ["Wire Out", "e-Transfer Out", "Internal Transfer", "Cash Withdrawal"]


def _windows(t: np.ndarray, days: float, k: int) -> list[int]:
    """Indexes of sorted times that sit in any window of `days` holding at least k events."""
    j = np.searchsorted(t, t + np.timedelta64(int(days * 86400), "s"), side="right")
    return sorted({i for s in np.flatnonzero(j - np.arange(len(t)) >= k) for i in range(s, j[s])})


class AMLAgent(BaseAgent):
    agent_id = "EXT-2"
    name = "AML"
    category = "External"

    # ---------------------------------------------------------------- E2-01
    @rule("EXT2-R01", "E2-01", "Structuring: repeated cash deposits just under $10,000", ("transactions",))
    def structuring(self, data, p, ctx):
        tx = data["transactions"]
        lo, hi = p.get("band_low", 9000), p.get("band_high", 9999.99)
        k, days = p.get("min_deposits", 3), p.get("window_days", 21)
        d = tx[(tx.txn_type == "Cash Deposit") & tx.amount.between(lo, hi)].sort_values("timestamp")
        out = []
        for acct, g in d.groupby("account_id"):
            if len(g) < k:
                continue
            idx = _windows(g.timestamp.to_numpy(), days, k)
            if not idx:
                continue
            s = g.iloc[idx]
            nb = s.branch_id.nunique()
            out.append(dict(
                entity_type="Customer", entity_id=s.customer_id.iloc[0],
                severity="Critical" if nb >= 2 or len(s) >= 5 else "High",
                reason=(f"{len(s)} cash deposits of {money(s.amount.min())}-{money(s.amount.max())} (total "
                        f"{money(s.amount.sum())}) within {days} days, each just under the $10,000 Large Cash "
                        f"Transaction Report threshold" + (f", spread across {nb} branches" if nb >= 2 else "") + "."),
                evidence=ev("transactions", s.txn_id), event_time=s.timestamp.min(), amount=s.amount.sum(),
                customer_id=s.customer_id.iloc[0], account_id=acct))
        return out

    # ---------------------------------------------------------------- E2-02
    @rule("EXT2-R02", "E2-02", "Funnel account: many unrelated inbound transfers, then quick pay-out", ("transactions",))
    def funnel(self, data, p, ctx):
        tx = data["transactions"]
        days, k, senders = p.get("window_days", 8), p.get("min_inbound", 10), p.get("min_senders", 8)
        share, out_days = p.get("outflow_share", 0.5), p.get("outflow_days", 10)
        inn = tx[tx.txn_type == "e-Transfer In"].sort_values("timestamp")
        cand = inn.groupby("account_id").size()
        out = []
        for acct in cand[cand >= k].index:
            g = inn[inn.account_id == acct]
            idx = _windows(g.timestamp.to_numpy(), days, k)
            if not idx:
                continue
            s = g.iloc[idx]
            if s.counterparty_account.nunique() < senders:
                continue
            t0, total = s.timestamp.min(), s.amount.sum()
            o = tx[(tx.account_id == acct) & tx.txn_type.isin(OUT) & (tx.direction == "Debit")
                   & (tx.timestamp >= t0) & (tx.timestamp <= s.timestamp.max() + pd.Timedelta(days=out_days))]
            if o.amount.sum() < share * total:
                continue
            o = o[o.amount >= 0.1 * total] if (o.amount >= 0.1 * total).any() else o
            foreign = o.counterparty_country.dropna()
            foreign = foreign[foreign != "Canada"]
            out.append(dict(
                entity_type="Customer", entity_id=s.customer_id.iloc[0],
                severity="Critical" if len(foreign) else "High",
                reason=(f"{len(s)} inbound e-Transfers from {s.counterparty_account.nunique()} different senders "
                        f"({money(total)}) within {days} days, then {money(o.amount.sum())} sent out"
                        + (f" to {', '.join(foreign.unique())}" if len(foreign) else "")
                        + f" within {out_days} days. Pass-through (funnel/mule) pattern."),
                evidence=ev("transactions", list(s.txn_id) + list(o.txn_id)), event_time=t0, amount=total,
                customer_id=s.customer_id.iloc[0], account_id=acct))
        return out

    # ---------------------------------------------------------------- E2-03
    @rule("EXT2-R03", "E2-03", "Round-amount wires to high-risk jurisdictions", ("transactions",))
    def high_risk_wires(self, data, p, ctx):
        tx = data["transactions"]
        hr = set(p.get("high_risk_countries", []))
        rm, floor = p.get("round_multiple", 1000), p.get("min_amount", 10000)
        w = tx[(tx.txn_type == "Wire Out") & tx.counterparty_country.isin(hr)]
        w = w[(w.amount % rm == 0) | (w.amount >= floor)]
        out = []
        for cid, g in w.groupby("customer_id"):
            n_round = int((g.amount % rm == 0).sum())
            out.append(dict(
                entity_type="Customer", entity_id=cid,
                severity="Critical" if len(g) >= 3 or g.amount.sum() >= 50000 else "High",
                reason=(f"{len(g)} wire(s) totalling {money(g.amount.sum())} to higher-risk jurisdiction(s) "
                        f"{', '.join(sorted(g.counterparty_country.unique()))}; {n_round} in round amounts."),
                evidence=ev("transactions", g.txn_id), event_time=g.timestamp.min(), amount=g.amount.sum(),
                customer_id=cid, account_id="; ".join(g.account_id.unique())))
        return out
