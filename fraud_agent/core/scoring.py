"""Risk scoring: explainable rule hits + Isolation Forest anomaly score -> 0-100, tiered.

    rule_score    = 100 * (1 - prod(1 - points_i / 100)) over the distinct rules that
                    fired for the entity (points from severity: Low 25 ... Critical 100).
                    One Critical rule alone gives 100; independent rules reinforce each other.
    anomaly_score = percentile (0-100) of the entity's Isolation Forest outlier score
                    among its population. Employees are compared with peers in the same
                    role (robust z-scores) before the forest is fitted.
    risk_score    = rule_weight * rule_score + anomaly_weight * anomaly_score   (70 / 30)

With a 30% weight the anomaly score alone can reach at most 30 (Low), so a
human-readable rule is always behind any Medium-or-above entity.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from . import links

TIER_ACTION = {
    "Critical": "Escalate to Fraud Investigations within 24 hours; consider restricting access pending review.",
    "High": "Second-line (Compliance/Fraud) review within 5 business days.",
    "Medium": "Add to monitoring watchlist; reassess next cycle.",
    "Low": "No action; retain for trend analysis.",
}
EXTERNAL_ROLE = {"E1": "Likely victim (account compromised)", "E2": "Subject of AML review", "E3": "Suspected applicant fraud"}


# ------------------------------------------------------------------ features
def employee_features(data: dict[str, pd.DataFrame], general: dict) -> pd.DataFrame:
    emp = data["employees"].set_index("employee_id")
    f = pd.DataFrame(index=emp.index)
    bh = general.get("business_hours", [8, 18])
    if "access_log" in data:
        al = data["access_log"]
        look = al[al.event_type.isin(["Profile View", "Customer Search"])]
        cust_br = data["customers"].set_index("customer_id").home_branch_id if "customers" in data else pd.Series(dtype=object)
        out_br = look.customer_id.map(cust_br) != look.employee_id.map(emp.branch_id)
        g = look.assign(out=out_br, nor=look.business_reason.isna(), ah=links.after_hours(look.timestamp, bh)).groupby("employee_id")
        f["lookups"] = g.size()
        f["lookup_out_of_branch_share"] = g.out.mean()
        f["lookup_no_reason_share"] = g.nor.mean()
        f["lookup_after_hours"] = g.ah.sum()
        ex = al[al.event_type == "Report Export"].groupby("employee_id")
        f["export_records"] = ex.records_count.sum()
        f["export_events"] = ex.size()
        cb = al[(al.event_type == "Credit Bureau Pull")]
        f["credit_pulls_unlinked"] = cb[cb.linked_reference.isna()].groupby("employee_id").size()
        lg = al[al.event_type == "Login"]
        usual = lg.groupby("employee_id").device_id.agg(lambda s: s.mode().iloc[0])
        f["logins_odd_device"] = lg[lg.device_id != lg.employee_id.map(usual)].groupby("employee_id").size()
    if "transactions" in data:
        tx = data["transactions"]
        st = tx[tx.processed_by.notna()]
        g = st.groupby("processed_by")
        f["txns_processed"] = g.size()
        ok = general.get("accepted_branch_auth", ["ID Verified"])
        f["cashout_no_auth"] = st[(st.direction == "Debit") & ~st.auth_method.isin(ok + ["Supervisor Override"])].groupby("processed_by").size()
        rv = st[st.txn_type == "Reversal"]
        f["reversals_unapproved"] = rv[rv.approved_by.isna()].groupby("processed_by").size()
        fr = st[st.txn_type == "Fee Reversal"]
        f["fee_refunds"] = fr.groupby("processed_by").size()
        f["fee_refunds_no_ticket"] = fr[fr.reference_ticket.isna()].groupby("processed_by").size()
    if "account_change_log" in data:
        ch = data["account_change_log"]
        ec = ch[ch.employee_id.notna()]
        f["changes_made"] = ec.groupby("employee_id").size()
        weak = ec.request_ticket.isna() | ec.verification_passed.astype("boolean").eq(False).fillna(False).astype(bool)
        f["changes_unsupported"] = ec[weak].groupby("employee_id").size()
    if "loan_change_log" in data:
        lc = data["loan_change_log"]
        f["loan_changes_no_second"] = lc[lc.second_approver_id.isna()].groupby("employee_id").size()
    if "teller_cash_log" in data:
        t = data["teller_cash_log"]
        bal = t.drawer_balanced_eod.astype("boolean").fillna(False).astype(bool)
        f["cash_short_balanced"] = t[(t.slip_amount > t.posted_amount) & bal].groupby("teller_id").size()
    if "loans" in data:
        ln = data["loans"][data["loans"].decision == "Approved"]
        g = ln.groupby("officer_id")
        f["loans_originated"] = g.size()
        f["loan_default_rate"] = g.status.apply(lambda s: (s == "Default").mean())
    if "employee_trades" in data:
        tr = data["employee_trades"]
        f["trades_no_preclearance"] = tr[tr.preclearance_id.isna()].groupby("employee_id").size()
    f = f.fillna(0.0)
    f.insert(0, "role", emp.role)
    return f


def customer_features(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    tx = data["transactions"]
    g = tx.groupby("customer_id")
    f = pd.DataFrame({"txn_count": g.size()})
    deb = tx[tx.direction == "Debit"].groupby("customer_id").amount
    f["debit_total"], f["debit_max"] = deb.sum(), deb.max()
    f["devices"] = tx.groupby("customer_id").device_id.nunique()
    foreign = (tx.country.notna() & (tx.country != "Canada")) | (tx.ip_country.notna() & (tx.ip_country != "CA"))
    f["foreign_share"] = foreign.groupby(tx.customer_id).mean()
    f["cash_near_10k"] = tx[(tx.txn_type == "Cash Deposit") & tx.amount.between(8000, 9999.99)].groupby("customer_id").size()
    ein = tx[tx.txn_type == "e-Transfer In"].groupby("customer_id")
    f["etransfer_in"], f["distinct_senders"] = ein.size(), ein.counterparty_account.nunique()
    f["wire_out_total"] = tx[tx.txn_type == "Wire Out"].groupby("customer_id").amount.sum()
    f["tiny_card_charges"] = tx[tx.txn_type.isin(["Credit Purchase", "Debit Purchase"]) & (tx.amount < 5)].groupby("customer_id").size()
    if "account_change_log" in data:
        ch = data["account_change_log"]
        f["profile_changes"] = ch.groupby("customer_id").size()
        f["password_resets"] = ch[ch.change_type == "Password Reset"].groupby("customer_id").size()
    return f.fillna(0.0)


def _robust_z(f: pd.DataFrame, group: pd.Series | None) -> pd.DataFrame:
    num = f.select_dtypes("number")
    def z(x: pd.Series) -> pd.Series:
        iqr = x.quantile(0.75) - x.quantile(0.25)
        scale = iqr if iqr > 0 else x.std(ddof=0)
        scale = scale if pd.notna(scale) and scale > 0 else 1.0
        return (x - x.median()) / scale
    out = num.groupby(group).transform(z) if group is not None else num.apply(z)
    return out.fillna(0).clip(-20, 20)


def anomaly_scores(features: pd.DataFrame, group_col: str | None = None, iso: dict | None = None) -> pd.Series:
    """Percentile (0-100) of Isolation Forest outlierness; 100 = most unusual."""
    if features.empty:
        return pd.Series(dtype=float)
    iso = iso or {}
    group = features[group_col] if group_col else None
    X = _robust_z(features, group)
    model = IsolationForest(n_estimators=iso.get("n_estimators", 300), random_state=iso.get("random_state", 42),
                            contamination=iso.get("contamination", "auto"))
    model.fit(X)
    raw = -model.score_samples(X)
    return pd.Series(raw, index=features.index).rank(pct=True).mul(100).round(1)


# ------------------------------------------------------------------ scoring
def tier_of(score: float, tiers: dict) -> str:
    for name, lo in sorted(tiers.items(), key=lambda kv: -kv[1]):
        if score >= lo:
            return name
    return "Low"


def rule_scores(findings: pd.DataFrame, points: dict) -> pd.DataFrame:
    if findings.empty:
        return pd.DataFrame(columns=["entity_type", "entity_id", "rule_score"])
    f = findings.assign(pts=findings.severity.map(points).fillna(0) / 100)
    per_rule = f.groupby(["entity_type", "entity_id", "rule_id"]).pts.max().reset_index()
    rs = per_rule.groupby(["entity_type", "entity_id"]).pts.apply(lambda s: 100 * (1 - np.prod(1 - s.to_numpy())))
    return rs.rename("rule_score").reset_index()


def build_register(findings: pd.DataFrame, anomalies: dict[str, pd.Series], data: dict[str, pd.DataFrame],
                   cfg: dict) -> pd.DataFrame:
    """One row per flagged entity with score, tier, reasons and recommended action."""
    points = cfg.get("severity_points", {"Low": 25, "Medium": 50, "High": 80, "Critical": 100})
    rw, aw = cfg.get("rule_weight", 0.7), cfg.get("anomaly_weight", 0.3)
    tiers = cfg.get("tiers", {"Critical": 85, "High": 65, "Medium": 40, "Low": 0})
    reg = rule_scores(findings, points)
    if reg.empty:
        return pd.DataFrame(columns=REGISTER_COLUMNS)
    reg["anomaly_score"] = [anomalies.get(t, pd.Series(dtype=float)).get(e, 0.0) for t, e in zip(reg.entity_type, reg.entity_id)]
    reg["rule_score"] = reg.rule_score.round(1)
    reg["risk_score"] = (rw * reg.rule_score + aw * reg.anomaly_score).round(1)
    reg["tier"] = reg.risk_score.map(lambda s: tier_of(s, tiers))
    sev_rank = {s: i for i, s in enumerate(["Low", "Medium", "High", "Critical"])}
    f = findings.assign(sev_rank=findings.severity.map(sev_rank))
    agg = f.sort_values("sev_rank", ascending=False).groupby(["entity_type", "entity_id"]).agg(
        findings=("finding_id", "size"), rules=("rule_id", "nunique"),
        scenarios=("scenario_id", lambda s: ", ".join(sorted(set(s)))),
        scenario_names=("scenario_name", lambda s: "; ".join(dict.fromkeys(s))),
        agents=("agent_id", lambda s: ", ".join(sorted(set(s)))),
        max_severity=("severity", "first"),
        total_amount=("amount", lambda s: pd.to_numeric(s, errors="coerce").sum()),
        evidence_records=("evidence_count", "sum"),
        top_reasons=("reason", lambda s: " | ".join(list(dict.fromkeys(s))[:3])),
        first_seen=("event_time", "min"))
    reg = reg.merge(agg.reset_index(), on=["entity_type", "entity_id"])
    # who the entity is
    emp = data["employees"].set_index("employee_id")
    cust = data["customers"].set_index("customer_id") if "customers" in data else pd.DataFrame()
    is_emp = reg.entity_type == "Employee"  # names are deliberately not carried (IDs + role only, need-to-know)
    reg["role"] = np.where(is_emp, reg.entity_id.map(emp.role), "Customer")
    reg["branch_id"] = np.where(is_emp, reg.entity_id.map(emp.branch_id),
                                reg.entity_id.map(cust.home_branch_id) if len(cust) else None)
    reg["perspective"] = np.where(is_emp, "Internal (employee)",
                                  reg.scenarios.str[:2].map(EXTERNAL_ROLE).fillna("External"))
    reg["recommended_action"] = reg.tier.map(TIER_ACTION)
    reg = reg.sort_values(["risk_score", "rule_score"], ascending=False).reset_index(drop=True)
    reg.insert(0, "rank", range(1, len(reg) + 1))
    return reg[REGISTER_COLUMNS]


REGISTER_COLUMNS = ["rank", "entity_type", "entity_id", "role", "branch_id", "perspective", "risk_score", "tier",
                    "rule_score", "anomaly_score", "max_severity", "findings", "rules", "scenarios", "scenario_names",
                    "agents", "total_amount", "evidence_records", "first_seen", "top_reasons", "recommended_action"]
