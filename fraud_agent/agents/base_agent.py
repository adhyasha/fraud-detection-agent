"""Common interface for every sub-agent.

A sub-agent is a set of rules. Each rule is a method decorated with @rule that
returns a list of findings (dicts). The base class fills in the agent and rule
metadata, skips rules whose tables are missing, and isolates failures, so one
broken rule never stops the run.

    agent = AccountTransactionAgent(thresholds)
    findings = agent.run(data)          # -> DataFrame with FINDING_COLUMNS

Each finding row has: the entity (employee or customer), rule_id, scenario_id,
a plain-English reason, severity, and the evidence record ids ("table:id").
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Callable

import pandas as pd

from ..core.catalog import scenario_name

log = logging.getLogger(__name__)

SEVERITIES = ["Low", "Medium", "High", "Critical"]
FINDING_COLUMNS = ["finding_id", "agent_id", "agent_name", "category", "entity_type", "entity_id", "rule_id",
                   "rule_name", "scenario_id", "scenario_name", "severity", "reason", "evidence", "evidence_count",
                   "event_time", "amount", "customer_id", "account_id", "thresholds_used"]


@dataclass(frozen=True)
class RuleSpec:
    rule_id: str
    scenario_id: str
    name: str
    tables: tuple[str, ...]
    method: str


def rule(rule_id: str, scenario_id: str, name: str, tables: tuple[str, ...]) -> Callable:
    def deco(fn):
        fn._rule_spec = RuleSpec(rule_id, scenario_id, name, tuple(tables), fn.__name__)
        return fn
    return deco


def ev(table: str, ids) -> list[str]:
    """Evidence references: ev('transactions', ['T1', 'T2']) -> ['transactions:T1', 'transactions:T2']."""
    if isinstance(ids, str):
        ids = [ids]
    return [f"{table}:{i}" for i in ids if pd.notna(i)]


def money(x) -> str:
    return f"${x:,.0f}" if pd.notna(x) else "n/a"


class BaseAgent:
    agent_id: str = ""
    name: str = ""
    category: str = "Internal"       # Internal | External | Linker
    config_key: str = ""             # section of thresholds.yaml

    def __init__(self, thresholds: dict | None = None):
        thresholds = thresholds or {}
        self.general = thresholds.get("general", {})
        self.section = thresholds.get(self.config_key or self.agent_id, {}) or {}
        self.errors: list[str] = []
        self.skipped: list[str] = []

    # ------------------------------------------------------------ discovery
    @classmethod
    def rules(cls) -> list[RuleSpec]:
        specs = []
        for attr in dir(cls):
            spec = getattr(getattr(cls, attr), "_rule_spec", None)
            if spec:
                specs.append(spec)
        return sorted(specs, key=lambda s: s.rule_id)

    def params(self, scenario_id: str) -> dict:
        return dict(self.section.get(scenario_id) or {})

    # ------------------------------------------------------------ running
    def run(self, data: dict[str, pd.DataFrame], context: dict | None = None) -> pd.DataFrame:
        frames = [self.run_rule(s.rule_id, data, context) for s in self.rules()]
        frames = [f for f in frames if len(f)]
        return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=FINDING_COLUMNS)

    def run_rule(self, rule_id: str, data: dict[str, pd.DataFrame], context: dict | None = None) -> pd.DataFrame:
        spec = next(s for s in self.rules() if s.rule_id == rule_id)
        missing = [t for t in spec.tables if t not in data]
        if missing:
            msg = f"{spec.rule_id} skipped: table(s) not supplied: {', '.join(missing)}"
            self.skipped.append(msg)
            log.warning("%s %s", self.agent_id, msg)
            return pd.DataFrame(columns=FINDING_COLUMNS)
        p = self.params(spec.scenario_id)
        try:
            rows = getattr(self, spec.method)(data, p, context or {}) or []
        except Exception as exc:  # one broken rule must not stop the run
            msg = f"{spec.rule_id} failed: {type(exc).__name__}: {exc}"
            self.errors.append(msg)
            log.exception("%s %s", self.agent_id, msg)
            return pd.DataFrame(columns=FINDING_COLUMNS)
        return self._frame(spec, rows, p)

    def _frame(self, spec: RuleSpec, rows: list[dict], p: dict) -> pd.DataFrame:
        if not rows:
            return pd.DataFrame(columns=FINDING_COLUMNS)
        df = pd.DataFrame(rows)
        for c in FINDING_COLUMNS:
            if c not in df:
                df[c] = None
        bad = ~df.severity.isin(SEVERITIES)
        if bad.any():
            raise ValueError(f"{spec.rule_id}: invalid severity {df.severity[bad].unique()}")
        df["evidence"] = df.evidence.map(lambda e: "; ".join(dict.fromkeys(e)) if isinstance(e, list) else (e or ""))
        df["evidence_count"] = df.evidence.map(lambda e: len(e.split("; ")) if e else 0)
        df["agent_id"], df["agent_name"], df["category"] = self.agent_id, self.name, self.category
        df["rule_id"], df["rule_name"], df["scenario_id"] = spec.rule_id, spec.name, spec.scenario_id
        df["scenario_name"] = scenario_name(spec.scenario_id)
        df["thresholds_used"] = json.dumps(p, sort_keys=True, default=str)
        return df[FINDING_COLUMNS]
