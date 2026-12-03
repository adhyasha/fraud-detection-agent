"""One test per internal rule (INT-1, INT-2, INT-5). Each plants a minimal case and,
where useful, a look-alike legitimate case that must NOT fire."""
import pandas as pd

from conftest import T0, fired
from fraud_agent.agents.int1_account import AccountTransactionAgent
from fraud_agent.agents.int2_loan import LoanMortgageAgent
from fraud_agent.agents.int5_insider import InsiderAgent

H = lambda h: pd.Timedelta(hours=h)  # noqa: E731
D = lambda d: pd.Timedelta(days=d)  # noqa: E731


def run(cls, rule_id, bank, thresholds, ctx=None):
    agent = cls(thresholds)
    out = agent.run_rule(rule_id, bank.data(), ctx)
    assert not agent.errors, agent.errors
    assert out.reason.str.len().gt(20).all() and out.evidence.str.len().gt(0).all()
    return out


# ----------------------------------------------------------------------------- INT-1
def test_INT1_R01_no_auth_withdrawal(bank, thresholds):
    bank.tx("A1", "Cash Withdrawal", 800, T0, "Branch", processed_by="E1", auth_method="None (ID not scanned)")
    bank.tx("A2", "Cash Withdrawal", 800, T0, "Branch", processed_by="E8")  # ID verified: legitimate
    bank.tx("A2", "Cash Withdrawal", 900, T0, "Branch", processed_by="E8", auth_method="Supervisor Override", approved_by="E2")
    out = run(AccountTransactionAgent, "INT1-R01", bank, thresholds)
    assert set(out.entity_id) == {"E1"}


def test_INT1_R02_dormant_reactivation(bank, thresholds):
    bank.access("E2", "Profile View", T0 - H(2), customer_id="C3", business_reason=None)
    bank.change("ADORM", "Account Reactivation", T0, employee_id="E2", old_value="Dormant", new_value="Active")
    bank.tx("ADORM", "Cash Withdrawal", 5000, T0 + D(2), "Branch", processed_by="E2")
    out = run(AccountTransactionAgent, "INT1-R02", bank, thresholds)
    assert fired(out, "E2").severity.iloc[0] == "Critical"


def test_INT1_R03_instruction_redirect(bank, thresholds):
    bank.change("A1", "Transfer Instruction Change", T0, employee_id="E4", new_value="Monthly transfer -> AREL4")
    bank.tx("A1", "Internal Transfer", 3000, T0 + D(2), "System", counterparty_account="AREL4")
    out = run(AccountTransactionAgent, "INT1-R03", bank, thresholds)
    assert fired(out, "E4").severity.iloc[0] == "Critical"


def test_INT1_R05_contact_change_then_outflow(bank, thresholds):
    bank.tx("A1", "e-Transfer Out", 50, T0 - D(30), device_id="D-C1-1")
    bank.change("A1", "Email Change", T0, employee_id="E5", channel="Call Centre", verification_passed=False,
                new_value="c1@quickmail.xyz")
    bank.tx("A1", "e-Transfer Out", 2500, T0 + H(10), device_id="D-NEW-1")
    bank.change("A2", "Email Change", T0, employee_id="E5", request_ticket="CRM-1")  # verified + ticket: fine
    out = run(AccountTransactionAgent, "INT1-R05", bank, thresholds)
    assert set(out.entity_id) == {"E5"} and out.severity.iloc[0] == "Critical"


def test_INT1_R06_teller_skimming(bank, thresholds):
    for i in range(2):
        bank.add("teller_cash_log", cash_log_id=f"TC{i}", timestamp=T0 + D(i), teller_id="E1", txn_type="Cash Deposit",
                 slip_amount=2000, posted_amount=1500, drawer_balanced_eod=True)
    for i in range(2):  # honest error: drawer did not balance
        bank.add("teller_cash_log", cash_log_id=f"TX{i}", timestamp=T0 + D(i), teller_id="E8", txn_type="Cash Deposit",
                 slip_amount=510, posted_amount=500, drawer_balanced_eod=False)
    out = run(AccountTransactionAgent, "INT1-R06", bank, thresholds)
    assert set(out.entity_id) == {"E1"}


def test_INT1_R07_late_unapproved_reversals(bank, thresholds):
    for i in range(2):
        dep = bank.tx("A1", "Cash Deposit", 700, T0 + D(i), "Branch", processed_by="E1")
        bank.tx("A1", "Reversal", 700, T0 + D(i + 2), "Branch", processed_by="E1", reversed_txn_id=dep["txn_id"])
    dep = bank.tx("A2", "Cash Deposit", 300, T0, "Branch", processed_by="E8")
    bank.tx("A2", "Reversal", 300, T0 + H(1), "Branch", processed_by="E8", reversed_txn_id=dep["txn_id"], approved_by="E2")
    out = run(AccountTransactionAgent, "INT1-R07", bank, thresholds)
    assert set(out.entity_id) == {"E1"}


def test_INT1_R08_refunds_to_own_account(bank, thresholds):
    for i in range(2):
        bank.tx("AE2", "Fee Reversal", 95, T0 + D(i), "Branch", processed_by="E2")
    bank.tx("A1", "Fee Reversal", 9.95, T0, "Branch", processed_by="E8", reference_ticket="CRM-9")
    out = run(AccountTransactionAgent, "INT1-R08", bank, thresholds)
    assert set(out.entity_id) == {"E2"}


def test_INT1_R09_payee_added_and_paid(bank, thresholds):
    bank.change("A1", "Payee Added", T0, employee_id="E4", new_value="Mercer | EXT-555")
    bank.tx("A1", "Bill Payment", 4000, T0 + H(5), counterparty_account="EXT-555")
    bank.change("A2", "Payee Added", T0, employee_id="E5", new_value="Hydro | EXT-777", request_ticket="CRM-2")
    out = run(AccountTransactionAgent, "INT1-R09", bank, thresholds)
    assert set(out.entity_id) == {"E4"}


# ----------------------------------------------------------------------------- INT-2
def test_INT2_R01_income_inflated(bank, thresholds):
    for m in range(3):
        bank.tx("A1", "Payroll Deposit", 3600, T0 - D(30 * m), "Direct Deposit")
    ln = bank.loan("C1", requested_amount=600_000, approved_amount=600_000, product="Mortgage")
    bank.add("loan_change_log", loan_change_id="LC1", timestamp=T0 + D(1), loan_id=ln["loan_id"], employee_id="E3",
             field="stated_income", old_value="60000", new_value="120000")
    out = run(LoanMortgageAgent, "INT2-R01", bank, thresholds)
    assert fired(out, "E3").severity.iloc[0] == "Critical"


def test_INT2_R02_fictitious_borrower_at_officer_address(bank, thresholds):
    bank.customer("CX", address="3 Staff Street", customer_since=T0 - D(10))
    bank.loan("CX", status="Default")
    bank.loan("REL3")  # genuine household member: not 'fictitious'
    out = run(LoanMortgageAgent, "INT2-R02", bank, thresholds)
    assert len(out) == 1 and out.entity_id.iloc[0] == "E3" and out.customer_id.iloc[0] == "CX"


def test_INT2_R03_no_credit_pull(bank, thresholds):
    bank.loan("C1", credit_bureau_pulled=False)
    bank.loan("C2")
    out = run(LoanMortgageAgent, "INT2-R03", bank, thresholds)
    assert len(out) == 1 and out.customer_id.iloc[0] == "C1"


def test_INT2_R03B_above_authority(bank, thresholds):
    bank.loan("C1", requested_amount=900_000, approved_amount=900_000)
    bank.loan("C2", approver_id="E6", requested_amount=900_000, approved_amount=900_000)
    out = run(LoanMortgageAgent, "INT2-R03B", bank, thresholds)
    assert set(out.entity_id) == {"E3"}


def test_INT2_R04_kickback(bank, thresholds):
    bank.loan("C1")
    bank.tx("A1", "e-Transfer Out", 2000, T0 + D(10), counterparty_account="AREL3")
    out = run(LoanMortgageAgent, "INT2-R04", bank, thresholds)
    assert fired(out, "E3").severity.iloc[0] == "Critical"


def test_INT2_R04B_default_concentration(bank, thresholds):
    for _ in range(3):
        bank.loan("C1", status="Default")
    for _ in range(40):
        bank.loan("C2", officer_id="E6")
    out = run(LoanMortgageAgent, "INT2-R04B", bank, thresholds)
    assert set(out.entity_id) == {"E3"}


def test_INT2_R05_inflated_appraisals(bank, thresholds):
    for i in range(10):
        bank.loan("C2", officer_id="E6", product="Mortgage", property_value=1_000_000 + i * 10_000, appraiser_id=f"AP-{i}")
    for _ in range(3):
        bank.loan("C1", product="Mortgage", property_value=1_600_000, appraiser_id="AP-17", broker_id="BR-07")
    out = run(LoanMortgageAgent, "INT2-R05", bank, thresholds)
    assert set(out.entity_id) == {"E3"}


def test_INT2_R06_rate_change_without_second_approver(bank, thresholds):
    ln = bank.loan("C1")
    bank.add("loan_change_log", loan_change_id="LC1", timestamp=T0 + D(30), loan_id=ln["loan_id"], employee_id="E4",
             field="interest_rate", old_value="8.5", new_value="5.0")
    bank.add("loan_change_log", loan_change_id="LC2", timestamp=T0 + D(30), loan_id=ln["loan_id"], employee_id="E3",
             field="interest_rate", old_value="8.5", new_value="8.75", second_approver_id="E6", document_ref="DOC-1")
    out = run(LoanMortgageAgent, "INT2-R06", bank, thresholds)
    assert set(out.entity_id) == {"E4"} and out.severity.iloc[0] == "Critical"


def test_INT2_R07_disbursed_to_officer_household(bank, thresholds):
    bank.loan("C1", disbursement_account_id="AREL3", disbursement_account_owner="REL3")
    bank.loan("C2", product="Mortgage", disbursement_account_owner="Lawyer Trust Account")
    out = run(LoanMortgageAgent, "INT2-R07", bank, thresholds)
    assert len(out) == 1 and out.severity.iloc[0] == "Critical"


def test_INT2_R09_credit_limit_raised_by_ops(bank, thresholds):
    bank.change("ACARD", "Credit Limit Change", T0, employee_id="E4", old_value="5000", new_value="30000")
    bank.change("ACARD", "Credit Limit Change", T0, employee_id="E6", old_value="5000", new_value="7500", request_ticket="CRM-3")
    out = run(LoanMortgageAgent, "INT2-R09", bank, thresholds)
    assert set(out.entity_id) == {"E4"}


def test_INT2_R10_repeated_deferrals(bank, thresholds):
    ln = bank.loan("C1", status="Current")
    for i in range(2):
        bank.add("loan_change_log", loan_change_id=f"LC{i}", timestamp=T0 + D(60 * (i + 1)), loan_id=ln["loan_id"],
                 employee_id="E6", field="due_date", old_value="past due", new_value="+90 days")
    out = run(LoanMortgageAgent, "INT2-R10", bank, thresholds)
    assert fired(out, "E6").severity.iloc[0] == "Critical"


# ----------------------------------------------------------------------------- INT-5
def test_INT5_R02_bulk_export(bank, thresholds):
    for i in range(25):
        bank.access("E9", "Report Export", T0 + D(i), records_count=100 + i, location="HQ")
    bank.access("E4", "Report Export", T0 + H(11), records_count=5000, location="HQ", device_id="USB-EXT-01",
                business_reason=None)
    out = run(InsiderAgent, "INT5-R02", bank, thresholds)
    assert set(out.entity_id) == {"E4"}


def test_INT5_R03_unlinked_credit_pull(bank, thresholds):
    bank.access("E8", "Credit Bureau Pull", T0, customer_id="C1", business_reason=None)
    bank.loan("C2")  # pull linked to an application: fine
    out = run(InsiderAgent, "INT5-R03", bank, thresholds)
    assert set(out.entity_id) == {"E8"}


def test_INT5_R04_restricted_trade(bank, thresholds):
    bank.add("restricted_list", ticker="TML", added_date=pd.Timestamp("2026-02-01"),
             announcement_date=pd.Timestamp("2026-03-16"), removed_date=pd.Timestamp("2026-03-20"))
    bank.add("employee_trades", trade_id="TR1", timestamp=T0, employee_id="E7", ticker="TML", side="Buy", quantity=1000, price=20)
    bank.add("employee_trades", trade_id="TR2", timestamp=T0, employee_id="E6", ticker="ABC", side="Buy", quantity=10, price=20)
    out = run(InsiderAgent, "INT5-R04", bank, thresholds)
    assert set(out.entity_id) == {"E7"} and out.severity.iloc[0] == "Critical"


def test_INT5_R05_login_while_on_leave(bank, thresholds):
    emp = next(e for e in bank.rows["employees"] if e["employee_id"] == "E5")
    emp.update(leave_start=pd.Timestamp("2026-03-09"), leave_end=pd.Timestamp("2026-03-31"))
    for i in range(5):
        bank.access("E5", "Login", T0 + D(i) - H(2), location="HQ")
        bank.access("E6", "Login", T0 + D(i) - H(2), location="HQ")
    bank.access("E5", "Login", T0 + D(10), location="Remote", device_id="LAPTOP-123")
    out = run(InsiderAgent, "INT5-R05", bank, thresholds)
    assert set(out.entity_id) == {"E5"}


def test_INT5_R08_profiling_vulnerable_customers(bank, thresholds):
    for i in range(8):
        bank.customer(f"OLD{i}", age=82, home_branch_id="B02")
        bank.access("E2", "Customer Search", T0 + H(8) + pd.Timedelta(minutes=5 * i), customer_id=f"OLD{i}",
                    business_reason=None)
    out = run(InsiderAgent, "INT5-R08", bank, thresholds)
    assert set(out.entity_id) == {"E2"}


def test_INT5_R10_export_outside_entitlement(bank, thresholds):
    bank.access("E2", "Report Export", T0, records_count=900, business_reason="Customer List")
    bank.access("E9", "Report Export", T0, records_count=100, location="HQ")
    out = run(InsiderAgent, "INT5-R10", bank, thresholds)
    assert set(out.entity_id) == {"E2"}
