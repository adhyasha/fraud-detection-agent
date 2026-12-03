"""Rule catalogue and scenario roll-ups shared by the workbook, report and dashboard."""
from __future__ import annotations

import json

import pandas as pd

from ..core.catalog import scenario_name
from .common import exposure, scenario_family


def rule_catalogue(thresholds: dict) -> pd.DataFrame:
    from ..orchestrator import load_class
    orch = thresholds.get("orchestrator", {})
    rows = []
    for path in orch.get("agents", []) + orch.get("linkers", []):
        cls = load_class(path)
        agent = cls(thresholds)
        for s in cls.rules():
            rows.append(dict(agent_id=cls.agent_id, sub_agent=cls.name, rule_id=s.rule_id, scenario_id=s.scenario_id,
                             scenario_name=scenario_name(s.scenario_id), rule=s.name, data_used=", ".join(s.tables),
                             thresholds=json.dumps(agent.params(s.scenario_id), sort_keys=True)))
    return pd.DataFrame(rows)


def scenario_summary(findings: pd.DataFrame, validation: dict | None = None) -> pd.DataFrame:
    if findings.empty:
        return pd.DataFrame()
    f = findings.assign(amount=pd.to_numeric(findings.amount, errors="coerce"))
    g = f.groupby(["scenario_id", "scenario_name", "category"]).agg(
        findings=("finding_id", "size"), entities=("entity_id", "nunique"),
        critical=("severity", lambda s: int((s == "Critical").sum()))).reset_index()
    amt = {k: exposure(d) for k, d in f.groupby("scenario_id")}  # each transaction/loan counted once
    g["amount"] = g.scenario_id.map(amt).fillna(0.0)
    g.insert(0, "sub_agent", g.scenario_id.map(scenario_family))
    g.loc[g.category == "Linker", "sub_agent"] = "Collusion linker"
    if validation is not None:
        v = validation["by_scenario"][["scenario_id", "record_recall", "entity_recall", "precision"]]
        g = g.merge(v, on="scenario_id", how="left")
    return g.sort_values(["category", "scenario_id"]).reset_index(drop=True)
