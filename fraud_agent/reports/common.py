"""Shared inputs and styling for every Phase 5 deliverable.

Reports read only the agent's own outputs (outputs/*.csv, run_summary.json) and,
when present and current, the evaluation outputs. They never read raw data or
the ground-truth folder, and they never show names (IDs + role only).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

PROJECT = "Fraud Detection Agent"
BANK = "Aurora Maple Bank (fictional)"
CREDIT = "Portfolio project by Sharmila Adhya"
NOTICE = "Synthetic data, fictional bank. A flag is a lead for human review, not proof of fraud."
FOOTER = f"{PROJECT} | {CREDIT} | Synthetic data, fictional bank"

# Reference data-viz palette (validated). Tiers use the reserved status colours, always with a text label.
TIER_ORDER = ["Critical", "High", "Medium", "Low"]
TIER_COLOR = {"Critical": "#dc3c3d", "High": "#f18a59", "Medium": "#fbb315", "Low": "#9c9c9c"}
TIER_TEXT = {"Critical": "#ffffff", "High": "#0b0b0b", "Medium": "#0b0b0b", "Low": "#0b0b0b"}
SERIES = {"Internal": "#257de0", "External": "#f47230"}          # categorical slots 1, 2
SERIES_DARK = {"Internal": "#338ced", "External": "#e76624"}
SEQ_BLUE = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
NAVY = "#1F3A5F"
SUB_AGENT = {"C1": "INT-1 Account & Transaction", "C2": "INT-2 Loan & Mortgage", "C5": "INT-5 Confidential Info & Insider",
             "E1": "EXT-1 Payments & Card", "E2": "EXT-2 AML", "E3": "EXT-3 Identity & Applications"}


@dataclass
class Inputs:
    out_dir: Path
    findings: pd.DataFrame
    register: pd.DataFrame
    review: pd.DataFrame
    employee_scores: pd.DataFrame
    summary: dict
    validation: dict | None = None          # {"summary":..., "by_scenario": df, "by_rule": df} when current
    validation_note: str = ""
    kpi: dict = field(default_factory=dict)
    memory: dict | None = None              # {"summary", "runs", "decisions", "feedback"} when case memory ran


def _read(p: Path) -> pd.DataFrame:
    return pd.read_csv(p) if p.exists() else pd.DataFrame()


def load_inputs(out_dir: str | Path) -> Inputs:
    out = Path(out_dir)
    if not (out / "findings.csv").exists():
        raise FileNotFoundError(f"No agent outputs in {out}. Run: python run.py")
    f = _read(out / "findings.csv")
    reg = _read(out / "risk_register.csv")
    names = ("name", "first_name", "last_name")
    f = f.drop(columns=[c for c in names if c in f])
    reg = reg.drop(columns=[c for c in names if c in reg])
    summary = json.loads((out / "run_summary.json").read_text())
    inp = Inputs(out, f, reg, _read(out / "employees_to_review.csv"), _read(out / "employee_scores.csv"), summary)
    ev = out / "evaluation_summary.json"
    if ev.exists():
        es = json.loads(ev.read_text())
        if es.get("findings_run_at") == summary.get("run_at"):
            inp.validation = dict(summary=es, by_scenario=_read(out / "evaluation_by_scenario.csv"),
                                  by_rule=_read(out / "evaluation_by_rule.csv"))
        else:
            inp.validation_note = "Validation results are from an earlier run and were not used. Run the evaluation step again."
    else:
        inp.validation_note = "Validation not run yet (python -m fraud_agent.evaluation.evaluate)."
    if "memory" in summary:
        inp.memory = dict(summary=summary["memory"], runs=_read(out / "memory_runs.csv"),
                          decisions=_read(out / "memory_decisions_log.csv"), feedback=_read(out / "memory_rule_feedback.csv"))
    inp.kpi = kpis(inp)
    return inp


def held_back(reg: pd.DataFrame) -> pd.Series:
    """True for entities case memory holds back (cleared by a reviewer, no new evidence)."""
    if "held_back" not in reg:
        return pd.Series(False, index=reg.index)
    return reg.held_back.astype(str).str.lower().eq("true")


MONEY_TABLES = ("transactions", "loans", "teller_cash_log", "employee_trades")


def counted_once(f: pd.DataFrame) -> pd.Series:
    """True for findings whose amount is added to the indicative total.

    Several rules can flag the same transaction or loan (e.g. falsified income and no credit pull on one
    loan). Taking findings largest-first, a finding is counted only if none of its money records
    (transactions, loans, cash logs, trades) were already counted, so no record is added twice."""
    keep = pd.Series(False, index=f.index)
    amt = pd.to_numeric(f.get("amount"), errors="coerce") if len(f) else pd.Series(dtype=float)
    seen: set[str] = set()
    for i in amt[amt.gt(0)].sort_values(ascending=False).index:
        toks = {t for t in str(f.at[i, "evidence"] or "").split("; ") if t.split(":")[0] in MONEY_TABLES}
        if not toks:
            toks = {f"finding:{f.at[i, 'finding_id']}"}
        if toks & seen:
            continue
        seen |= toks
        keep[i] = True
    return keep


def exposure(f: pd.DataFrame) -> float:
    if not len(f):
        return 0.0
    return float(pd.to_numeric(f.amount, errors="coerce")[counted_once(f)].sum())


def kpis(inp: Inputs) -> dict:
    reg, f = inp.register, inp.findings
    emp = reg[reg.entity_type == "Employee"]
    cus = reg[reg.entity_type == "Customer"]
    tier = lambda d, t: int((d.tier == t).sum())  # noqa: E731
    return dict(
        period=_period(f), findings=len(f), rules_fired=int(f.rule_id.nunique()) if len(f) else 0,
        scenarios=int(f.scenario_id.nunique()) if len(f) else 0,
        employees_flagged=len(emp), employees_to_review=len(inp.review),
        employees_critical=tier(emp, "Critical"), employees_high=tier(emp, "High"), employees_medium=tier(emp, "Medium"),
        customers_flagged=len(cus), customers_critical=tier(cus, "Critical"),
        exposure_internal=exposure(f[f.category.isin(["Internal", "Linker"])]),
        exposure_external=exposure(f[f.category == "External"]),
        staff=inp.summary.get("rows", {}).get("employees"), customers=inp.summary.get("rows", {}).get("customers"),
        transactions=inp.summary.get("rows", {}).get("transactions"), run_at=_fmt_time(inp.summary.get("run_at")),
        dataset=inp.summary.get("dataset"))


def _fmt_time(s) -> str | None:
    try:
        return f"{pd.Timestamp(s):%Y-%m-%d %H:%M}" if s else s
    except (ValueError, TypeError):
        return s


def _period(f: pd.DataFrame) -> str:
    t = pd.to_datetime(f.event_time, errors="coerce").dropna() if len(f) else pd.Series(dtype="datetime64[ns]")
    return f"{t.min():%d %b %Y} to {t.max():%d %b %Y}" if len(t) else "n/a"


def money(x) -> str:
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "n/a"
    if pd.isna(x):
        return "n/a"
    return f"${x / 1e6:,.2f}M" if abs(x) >= 1e6 else f"${x:,.0f}"


def scenario_family(sid: str) -> str:
    return SUB_AGENT.get(str(sid)[:2], "Collusion linker")
