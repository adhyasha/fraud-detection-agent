"""Case memory: history labels, reviewer decisions, reopening on new evidence, audit trail."""
import pandas as pd
import pytest

from fraud_agent.core.memory import CaseMemory


def finding(entity, rule="INT1-R01", ev="transactions:T1", etype="Employee", sev="Critical"):
    return dict(entity_type=etype, entity_id=entity, rule_id=rule, evidence=ev, severity=sev)


def run(mem, findings, scores, when):
    f = pd.DataFrame(findings)
    reg = pd.DataFrame([dict(entity_type="Employee" if e.startswith("E") else "Customer", entity_id=e, risk_score=s,
                             tier="Critical" if s >= 85 else "High", scenarios="C1-01", findings=1) for e, s in scores.items()])
    review = reg[reg.entity_type == "Employee"].rename(columns={"entity_id": "employee_id"}).assign(rank=1)
    return mem.apply(f, reg, review, {"run_at": when, "dataset": "test"})


def decide(mem, *rows):
    pd.DataFrame(rows, columns=["entity_id", "decision", "reason", "reviewer", "decided_on", "review_by"]) \
        .to_csv(mem.decisions_path, index=False)


@pytest.fixture
def mem(tmp_path):
    return CaseMemory(tmp_path / "memory", {"rising_points": 10, "quiet_days": 180})


def test_first_run_is_new_then_repeat_and_rising(mem):
    reg, _, rep = run(mem, [finding("E1"), finding("E2")], {"E1": 90, "E2": 70}, "2026-01-01")
    assert set(reg.memory_status) == {"New"} and rep.previous_runs == 0
    reg, _, _ = run(mem, [finding("E1"), finding("E2")], {"E1": 91, "E2": 85}, "2026-02-01")
    s = reg.set_index("entity_id")
    assert s.memory_status["E1"] == "Repeat" and s.memory_status["E2"] == "Rising"
    assert s.score_change["E2"] == 15 and s.runs_flagged["E1"] == 2 and "Score up +15" in s.memory_note["E2"]


def test_returned_after_a_gap(mem):
    run(mem, [finding("E1")], {"E1": 90}, "2026-01-01")
    run(mem, [finding("E2")], {"E2": 90}, "2026-02-01")
    reg, _, _ = run(mem, [finding("E1")], {"E1": 90}, "2026-03-01")
    assert reg.memory_status.iloc[0] == "Returned"


def test_false_positive_is_held_back_until_new_evidence(mem):
    run(mem, [finding("E1"), finding("E2")], {"E1": 95, "E2": 95}, "2026-01-01")
    decide(mem, ["E1", "False positive", "approved estate payouts", "2L Fraud", "2026-01-05", "2099-01-01"])
    reg, review, rep = run(mem, [finding("E1"), finding("E2")], {"E1": 95, "E2": 95}, "2026-02-01")
    s = reg.set_index("entity_id")
    assert s.memory_status["E1"] == "Held back" and bool(s.held_back["E1"])
    assert "E1" not in set(review.employee_id) and "E2" in set(review.employee_id)   # review list excludes it
    assert "approved estate payouts" in s.memory_note["E1"] and rep.decisions_imported == 1
    # a new finding for E1 reopens it, with a plain-English note
    reg, review, rep = run(mem, [finding("E1"), finding("E1", "INT1-R02", "transactions:T9"), finding("E2")],
                           {"E1": 95, "E2": 95}, "2026-03-01")
    s = reg.set_index("entity_id")
    assert s.memory_status["E1"] == "Reopened" and "1 new finding" in s.memory_note["E1"]
    assert "E1" in set(review.employee_id) and rep.reopened == ["E1"]


def test_review_date_passed_lists_it_again(mem):
    run(mem, [finding("E1")], {"E1": 95}, "2026-01-01")
    decide(mem, ["E1", "Cleared", "", "2L Fraud", "2020-01-05", "2020-06-01"])
    reg, review, _ = run(mem, [finding("E1")], {"E1": 95}, "2026-02-01")
    assert reg.memory_status.iloc[0] == "Review due" and "E1" in set(review.employee_id)


def test_confirmed_stays_listed_bad_rows_rejected_and_log_is_append_only(mem):
    run(mem, [finding("E1"), finding("E2")], {"E1": 95, "E2": 95}, "2026-01-01")
    decide(mem, ["E1", "Confirmed fraud", "case 123", "2L Fraud", "2026-01-05", ""],
           ["E2", "Maybe", "", "", "", ""])
    reg, review, rep = run(mem, [finding("E1"), finding("E2")], {"E1": 95, "E2": 95}, "2026-02-01")
    assert "E1" in set(review.employee_id) and "Confirmed fraud" in reg.set_index("entity_id").memory_note["E1"]
    assert len(rep.decisions_rejected) == 1 and "Maybe" in rep.decisions_rejected[0]
    # the same file read again adds nothing; a changed decision is a new row, and the latest one applies
    run(mem, [finding("E1")], {"E1": 95}, "2026-03-01")
    assert len(mem.decision_log()) == 1
    decide(mem, ["E1", "Confirmed fraud", "case 123", "2L Fraud", "2026-01-05", ""],
           ["E1", "Under investigation", "reopened by 2L", "2L Fraud", "2026-03-02", ""])
    run(mem, [finding("E1")], {"E1": 95}, "2026-04-01")
    log = mem.decision_log()
    assert len(log) == 2 and mem.latest_decisions().decision.iloc[0] == "Under investigation"


def test_rule_feedback_flags_noisy_rules(tmp_path):
    mem = CaseMemory(tmp_path / "m", {"min_reviewed_for_tuning": 2, "false_positive_rate_flag": 0.5})
    ids = ["E1", "E2", "E3"]
    run(mem, [finding(e) for e in ids], {e: 95 for e in ids}, "2026-01-01")
    decide(mem, *[[e, "False positive", "", "2L", "2026-01-05", ""] for e in ids])
    run(mem, [finding(e) for e in ids], {e: 95 for e in ids}, "2026-02-01")
    fb = mem.rule_feedback().set_index("rule_id")
    assert fb.loc["INT1-R01", "false_positive_or_cleared"] == 3 and fb.loc["INT1-R01", "false_positive_rate"] == 1.0
    assert "review this rule" in fb.loc["INT1-R01", "suggestion"]

