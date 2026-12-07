"""Phase 5 deliverables: built from agent outputs, names masked, stale validation ignored, amounts not double-counted."""
import json

import pandas as pd
import pytest
from openpyxl import load_workbook

from fraud_agent.orchestrator import Orchestrator
from fraud_agent.reports.build import build_all
from fraud_agent.reports.common import counted_once, exposure, load_inputs

from conftest import T0

H = lambda n: pd.Timedelta(hours=n)  # noqa: E731
D = lambda n: pd.Timedelta(days=n)  # noqa: E731


@pytest.fixture
def outputs(bank, thresholds, tmp_path):
    """Run the real orchestrator on a tiny bank with one insider pattern and one external victim."""
    for i in range(6):
        bank.tx("A1", "Cash Withdrawal", 800 + i, T0 + D(i), "Branch", processed_by="E1",
                auth_method="None (ID not scanned)")
    bank.customer("SEN", age=78)
    bank.account("ASEN", "SEN")
    for i in range(5):
        bank.tx("ASEN", "Bill Payment", 60, T0 - D(10 + i))
    bank.change("ASEN", "Payee Added", T0, new_value="Stranger | EXT-1", device_id="D-SEN-1")
    bank.tx("ASEN", "e-Transfer Out", 6000, T0 + H(1), device_id="D-SEN-1")
    orch = Orchestrator(thresholds=thresholds)
    res = orch.run(bank.data())
    out = orch.write(res, tmp_path / "outputs")
    return out


def test_build_all_writes_every_deliverable(outputs, thresholds):
    paths = build_all(outputs, thresholds)
    assert set(paths) >= {"xlsx", "md", "docx", "pdf", "html"}
    for p in paths.values():
        assert p.exists() and p.stat().st_size > 1000, p
    sheets = load_workbook(paths["xlsx"], read_only=True).sheetnames
    assert {"Summary", "Employees to Review", "Risk Register", "Findings", "Controls", "Rule Catalogue"} <= set(sheets)
    md = paths["md"].read_text(encoding="utf-8")
    assert "Synthetic" in md and "fictional" in md.lower()


def test_no_names_in_any_output(outputs, thresholds):
    paths = build_all(outputs, thresholds)
    names = ["StaffE1", "NameSEN", "NameC1"]          # last names set by the test bank builder
    text = paths["md"].read_text(encoding="utf-8") + paths["html"].read_text(encoding="utf-8")
    wb = load_workbook(paths["xlsx"], read_only=True)
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            text += " ".join(str(v) for v in row if v is not None)
    for n in names:
        assert n not in text
    assert "first_name" not in text and "last_name" not in text


def test_stale_validation_is_ignored(outputs):
    (outputs / "evaluation_summary.json").write_text(json.dumps({"findings_run_at": "1999-01-01T00:00:00"}))
    inp = load_inputs(outputs)
    assert inp.validation is None and "earlier run" in inp.validation_note


def test_current_validation_is_used(outputs):
    run_at = json.loads((outputs / "run_summary.json").read_text())["run_at"]
    (outputs / "evaluation_summary.json").write_text(json.dumps({"findings_run_at": run_at}))
    pd.DataFrame(columns=["sub_agent", "scenario_id", "record_recall", "entity_recall", "precision"]).to_csv(
        outputs / "evaluation_by_scenario.csv", index=False)
    pd.DataFrame(columns=["rule_id", "precision"]).to_csv(outputs / "evaluation_by_rule.csv", index=False)
    assert load_inputs(outputs).validation is not None


def test_portfolio_page_is_complete(outputs, thresholds, tmp_path):
    from fraud_agent.reports.portfolio import build_portfolio
    build_all(outputs, thresholds)
    page = build_portfolio(outputs, tmp_path / "site", repo_url="https://github.com/example/repo").read_text(encoding="utf-8")
    assert "__" not in page and "Synthetic data, fictional bank" in page and "github.com/example/repo" in page
    assert (tmp_path / "site" / "dashboard.html").exists()
    # every sub-agent card lists its rules and who it flagged (IDs only, never names)
    assert page.count('class="pop"') == 14 and "INT1-R01" in page and "E1" in page
    assert "StaffE1" not in page and "NameSEN" not in page
    # animated README images: valid SVG, a resting final value, and a reduced-motion fallback
    import xml.etree.ElementTree as ET
    for name in ("readme_stats.svg", "readme_chart.svg"):
        svg = (tmp_path / "site" / name).read_text(encoding="utf-8")
        ET.fromstring(svg)
        assert "prefers-reduced-motion" in svg and "<script" not in svg
    assert 'class="final"' in (tmp_path / "site" / "readme_stats.svg").read_text(encoding="utf-8")


def test_amounts_count_each_record_once():
    f = pd.DataFrame([
        dict(finding_id="F1", amount=1000, evidence="loans:L1; access_log:AL1"),            # income falsified
        dict(finding_id="F2", amount=1000, evidence="loans:L1; access_log:AL2"),            # same loan, no pull
        dict(finding_id="F3", amount=500, evidence="transactions:T1; account_change_log:CH1"),
        dict(finding_id="F4", amount=200, evidence="customers:C1"),                         # no money record
        dict(finding_id="F5", amount=None, evidence="transactions:T9"),
    ])
    assert counted_once(f).tolist() == [True, False, True, True, False]
    assert exposure(f) == 1700


def test_case_memory_reaches_every_report(bank, thresholds, tmp_path):
    """Two runs with memory, one reviewer decision: the held-back case leaves the review list in every output."""
    from fraud_agent.core.memory import apply_memory
    for i in range(6):
        bank.tx("A1", "Cash Withdrawal", 800 + i, T0 + D(i), "Branch", processed_by="E1",
                auth_method="None (ID not scanned)")
    orch, out = Orchestrator(thresholds=thresholds), tmp_path / "outputs"
    data = bank.data()
    res = orch.run(data)
    apply_memory(res, out, thresholds)
    orch.write(res, out)
    assert set(res.register.memory_status) == {"New"} and "E1" in set(res.employees_to_review.employee_id)
    pd.DataFrame([dict(entity_id="E1", decision="False positive", reason="approved payouts", reviewer="2L Fraud",
                       decided_on="2026-01-05", review_by="2099-01-01")]).to_csv(out / "memory" / "decisions.csv", index=False)
    res = orch.run(data)
    apply_memory(res, out, thresholds)
    orch.write(res, out)
    assert "E1" not in set(res.employees_to_review.employee_id)
    assert res.summary["memory"]["held_back"] == ["E1"]
    paths = build_all(out, thresholds)
    sheets = load_workbook(paths["xlsx"], read_only=True).sheetnames
    assert {"Case Memory", "Decisions Log", "Rule Feedback"} <= set(sheets)
    html = paths["html"].read_text(encoding="utf-8")
    assert "Case memory" in html and "approved payouts" in html
    assert "Held back after review" in paths["md"].read_text(encoding="utf-8")
