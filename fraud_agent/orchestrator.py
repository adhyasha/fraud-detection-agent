"""Orchestrator: load data -> run sub-agents -> run linkers -> score -> write outputs.

Sub-agents are listed in config/thresholds.yaml (orchestrator.agents) as
"module:Class", so Wave 2 agents plug in without changing this file.
"""
from __future__ import annotations

import importlib
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .agents.base_agent import FINDING_COLUMNS, BaseAgent
from .core import scoring
from .core.loader import ROOT, load_config, load_data

log = logging.getLogger(__name__)


def load_class(path: str) -> type[BaseAgent]:
    module, cls = path.split(":")
    return getattr(importlib.import_module(module), cls)


@dataclass
class RunResult:
    findings: pd.DataFrame
    register: pd.DataFrame
    employees_to_review: pd.DataFrame
    employee_scores: pd.DataFrame
    summary: dict = field(default_factory=dict)


class Orchestrator:
    def __init__(self, config_dir: str | Path | None = None, thresholds: dict | None = None, schema_map: dict | None = None):
        sm, th = load_config(config_dir)
        self.schema_map = schema_map or sm
        self.thresholds = thresholds or th
        orch = self.thresholds.get("orchestrator", {})
        self.agents = [load_class(p)(self.thresholds) for p in orch.get("agents", [])]
        self.linkers = [load_class(p)(self.thresholds) for p in orch.get("linkers", [])]

    def load(self, data_dir: str | Path | None = None):
        data, report = load_data(self.schema_map, data_dir)
        for w in report.warnings:
            log.info("schema: %s", w)
        return data, report

    def run(self, data: dict[str, pd.DataFrame]) -> RunResult:
        t0 = time.time()
        stats, frames = [], []
        for agent in [*self.agents, *self.linkers]:
            s = time.time()
            ctx = {"findings": pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=FINDING_COLUMNS)}
            f = agent.run(data, ctx)
            frames.append(f)
            stats.append(dict(agent_id=agent.agent_id, agent=agent.name, category=agent.category,
                              rules=len(agent.rules()), findings=len(f), seconds=round(time.time() - s, 1),
                              errors=agent.errors, skipped=agent.skipped))
            log.info("%s %s: %d findings in %.1fs", agent.agent_id, agent.name, len(f), time.time() - s)
        findings = pd.concat([f for f in frames if len(f)], ignore_index=True) if any(len(f) for f in frames) \
            else pd.DataFrame(columns=FINDING_COLUMNS)
        findings["finding_id"] = [f"F{i + 1:06d}" for i in range(len(findings))]

        cfg = self.thresholds.get("scoring", {})
        general = self.thresholds.get("general", {})
        iso = cfg.get("isolation_forest", {})
        ef = scoring.employee_features(data, general)
        emp_anom = scoring.anomaly_scores(ef, "role", iso)
        anomalies = {"Employee": emp_anom}
        if "transactions" in data:
            anomalies["Customer"] = scoring.anomaly_scores(scoring.customer_features(data), None, iso)
        register = scoring.build_register(findings, anomalies, data, cfg)

        review_tiers = cfg.get("review_tiers", ["Critical", "High"])
        etr = register[(register.entity_type == "Employee") & register.tier.isin(review_tiers)].copy()
        etr = etr.drop(columns=["entity_type", "perspective"]).rename(columns={"entity_id": "employee_id"})
        etr["rank"] = range(1, len(etr) + 1)

        emp = data["employees"].set_index("employee_id")
        es = ef.assign(anomaly_score=emp_anom).reset_index().rename(columns={"index": "employee_id"})
        es.insert(1, "branch_id", es.employee_id.map(emp.branch_id))
        reg_e = register[register.entity_type == "Employee"].set_index("entity_id")
        es["risk_score"] = es.employee_id.map(reg_e.risk_score).fillna((cfg.get("anomaly_weight", 0.3) * es.anomaly_score).round(1))
        es["tier"] = es.employee_id.map(reg_e.tier.astype(object)).astype(object).fillna("Low")
        es = es.sort_values("risk_score", ascending=False)

        summary = dict(
            dataset=self.schema_map.get("dataset_name"), run_at=pd.Timestamp.now().isoformat(timespec="seconds"),
            seconds=round(time.time() - t0, 1), rows={k: len(v) for k, v in data.items()},
            findings=len(findings), flagged_entities=len(register),
            tiers=register.groupby(["entity_type", "tier"]).size().unstack(fill_value=0).to_dict("index") if len(register) else {},
            employees_to_review=len(etr), agents=stats,
            scoring=dict(rule_weight=cfg.get("rule_weight"), anomaly_weight=cfg.get("anomaly_weight"), tiers=cfg.get("tiers")))
        return RunResult(findings, register, etr, es, summary)

    @staticmethod
    def write(result: RunResult, out_dir: str | Path | None = None) -> Path:
        out = Path(out_dir) if out_dir else ROOT / "outputs"
        out.mkdir(parents=True, exist_ok=True)
        result.findings.to_csv(out / "findings.csv", index=False)
        result.register.to_csv(out / "risk_register.csv", index=False)
        result.employees_to_review.to_csv(out / "employees_to_review.csv", index=False)
        result.employee_scores.to_csv(out / "employee_scores.csv", index=False)
        (out / "run_summary.json").write_text(json.dumps(result.summary, indent=2, default=str))
        return out
