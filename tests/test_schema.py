"""Schema validation, loader safety and wiring checks."""
from pathlib import Path

import pandas as pd
import pytest

from fraud_agent.agents.base_agent import FINDING_COLUMNS
from fraud_agent.core.loader import load_config, load_data
from fraud_agent.core.schema import TABLES, SchemaError, coerce_table, validate
from fraud_agent.orchestrator import Orchestrator, load_class

ROOT = Path(__file__).resolve().parents[1]


def test_missing_required_column_raises():
    df = pd.DataFrame({"txn_id": ["T1"], "account_id": ["A1"]})
    with pytest.raises(SchemaError, match="required column"):
        coerce_table("transactions", df)


def test_types_are_coerced_and_optional_columns_added():
    df = pd.DataFrame({"cash_log_id": ["C1"], "timestamp": ["2026-01-05 10:00"], "teller_id": ["E1"],
                       "slip_amount": ["2000"], "posted_amount": [1500], "drawer_balanced_eod": ["True"]})
    out = coerce_table("teller_cash_log", df)
    assert pd.api.types.is_datetime64_any_dtype(out.timestamp)
    assert out.slip_amount.iloc[0] == 2000
    assert bool(out.drawer_balanced_eod.iloc[0]) is True
    assert "branch_id" in out.columns  # optional column created empty


def test_blank_required_id_raises():
    df = pd.DataFrame({"branch_id": ["B1", None]})
    with pytest.raises(SchemaError):
        coerce_table("branches", df)


def test_duplicate_primary_key_raises():
    with pytest.raises(SchemaError, match="duplicate"):
        coerce_table("branches", pd.DataFrame({"branch_id": ["B1", "B1"]}))


def test_missing_table_is_a_warning_not_an_error(bank):
    data = bank.data()
    data.pop("employee_trades")
    _, report = validate(data)
    assert report.ok and any("employee_trades" in w for w in report.warnings)


def test_schema_map_covers_every_standard_table():
    sm, _ = load_config()
    assert set(sm["tables"]) == set(TABLES)
    for t, spec in sm["tables"].items():
        required = {c.rstrip("*") for c in TABLES[t] if c.endswith("*")}
        assert required <= set(spec["columns"]), f"{t} map misses required columns"


def test_loader_refuses_ground_truth():
    sm, _ = load_config()
    with pytest.raises(PermissionError):
        load_data(sm, ROOT / "data" / "ground_truth")


def test_detection_code_never_mentions_ground_truth_folder():
    for p in (ROOT / "fraud_agent").rglob("*.py"):
        if "evaluation" in p.parts or "data_gen" in p.parts or p.name == "loader.py":
            continue
        assert "ground_truth" not in p.read_text(encoding="utf-8"), p


def test_configured_agents_load_and_have_rules(thresholds):
    orch = thresholds["orchestrator"]
    for path in orch["agents"] + orch["linkers"]:
        assert load_class(path).rules(), path


def test_value_maps_translate_source_codes(tmp_path):
    (tmp_path / "branches.csv").write_text("id,region\nX1,North\n")
    sm = {"tables": {"branches": {"file": "branches.csv", "columns": {"branch_id": "id", "region": "region"}}},
          "value_maps": {"branches": {"region": {"North": "Northern Ontario"}}}}
    data, _ = load_data(sm, tmp_path)
    assert data["branches"].region.iloc[0] == "Northern Ontario"


def test_orchestrator_runs_on_partial_data_without_errors(bank, thresholds):
    data = bank.data()
    for t in ("loans", "loan_change_log", "employee_trades", "restricted_list"):
        data.pop(t)
    orch = Orchestrator(thresholds=thresholds)
    res = orch.run(data)
    assert list(res.findings.columns) == FINDING_COLUMNS
    assert not any(s["errors"] for s in res.summary["agents"])
    assert any(s["skipped"] for s in res.summary["agents"])  # loan rules skipped, not crashed
