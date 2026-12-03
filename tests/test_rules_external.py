"""One test per external rule (EXT-1, EXT-2, EXT-3), the collusion linker and scoring."""
import pandas as pd

from conftest import T0
from fraud_agent.agents.base_agent import BaseAgent
from fraud_agent.agents.collusion import CollusionLinker
from fraud_agent.agents.ext1_payments import PaymentsCardAgent
from fraud_agent.agents.ext2_aml import AMLAgent
from fraud_agent.agents.ext3_identity import IdentityAgent
from fraud_agent.core import scoring
from fraud_agent.orchestrator import load_class

H = lambda h: pd.Timedelta(hours=h)  # noqa: E731
D = lambda d: pd.Timedelta(days=d)  # noqa: E731
M = lambda m: pd.Timedelta(minutes=m)  # noqa: E731


def run(cls, rule_id, bank, thresholds, ctx=None):
    agent = cls(thresholds)
    out = agent.run_rule(rule_id, bank.data(), ctx)
    assert not agent.errors, agent.errors
    assert out.reason.str.len().gt(20).all() and out.evidence.str.len().gt(0).all()
    return out


# ----------------------------------------------------------------------------- EXT-1
def test_EXT1_R01_account_takeover(bank, thresholds):
    bank.tx("A2", "e-Transfer Out", 40, T0 - D(20), device_id="D-OLD")
    bank.change("A2", "Password Reset", T0, device_id="D-NEW", ip_country="RO")
    bank.change("A2", "Payee Added", T0 + M(20), device_id="D-NEW", new_value="Mule | A9")
    bank.tx("A2", "e-Transfer Out", 5000, T0 + H(1), device_id="D-NEW")
    bank.change("A1", "Password Reset", T0, device_id="D-C1")  # known device, no drain
    bank.tx("A1", "e-Transfer Out", 30, T0 - D(5), device_id="D-C1")
    out = run(PaymentsCardAgent, "EXT1-R01", bank, thresholds)
    assert set(out.entity_id) == {"C2"} and out.evidence.iloc[0].count("account_change_log") == 2


def test_EXT1_R02_card_testing(bank, thresholds):
    for i in range(6):
        bank.tx("ACARD", "Credit Purchase", 1.5, T0 + M(3 * i), device_id="D-BOT", ip_country="US")
    bank.tx("ACARD", "Credit Purchase", 900, T0 + M(60), device_id="D-BOT", ip_country="US")
    bank.tx("A1", "Debit Purchase", 3.0, T0, "POS")
    out = run(PaymentsCardAgent, "EXT1-R02", bank, thresholds)
    assert set(out.entity_id) == {"C4"} and out.severity.iloc[0] == "Critical"


def test_EXT1_R03_new_payee_large_transfer(bank, thresholds):
    bank.customer("SEN", age=78)
    bank.account("ASEN", "SEN")
    for i in range(5):
        bank.tx("ASEN", "Bill Payment", 60, T0 - D(10 + i))
    bank.change("ASEN", "Payee Added", T0, new_value="Stranger | EXT-1", device_id="D-SEN-1")
    bank.tx("ASEN", "e-Transfer Out", 6000, T0 + H(1), device_id="D-SEN-1")
    out = run(PaymentsCardAgent, "EXT1-R03", bank, thresholds)
    assert set(out.entity_id) == {"SEN"} and out.severity.iloc[0] == "Critical"


def test_EXT1_R04_geographic_impossibility(bank, thresholds):
    bank.tx("ACARD", "Credit Purchase", 40, T0, "POS", city="Toronto", country="Canada")
    bank.tx("ACARD", "Credit Purchase", 800, T0 + M(60), "POS", city="Miami", country="United States",
            auth_method="Magstripe Fallback")
    out = run(PaymentsCardAgent, "EXT1-R04", bank, thresholds)
    assert len(out) == 1 and out.severity.iloc[0] == "Critical"


# ----------------------------------------------------------------------------- EXT-2
def test_EXT2_R01_structuring(bank, thresholds):
    for i, br in enumerate(["B01", "B02", "B01"]):
        bank.tx("A1", "Cash Deposit", 9500, T0 + D(3 * i), "Branch", branch_id=br)
    for i in range(3):  # spread out over months: not structuring
        bank.tx("A2", "Cash Deposit", 9500, T0 + D(60 * i), "Branch")
    out = run(AMLAgent, "EXT2-R01", bank, thresholds)
    assert set(out.entity_id) == {"C1"}


def test_EXT2_R02_funnel_account(bank, thresholds):
    for i in range(10):
        bank.tx("A2", "e-Transfer In", 1000, T0 + H(12 * i), counterparty_account=f"EXT-{i}")
    bank.tx("A2", "Wire Out", 9000, T0 + D(7), counterparty_country="Cyprus")
    out = run(AMLAgent, "EXT2-R02", bank, thresholds)
    assert set(out.entity_id) == {"C2"} and out.severity.iloc[0] == "Critical"


def test_EXT2_R03_high_risk_wire(bank, thresholds):
    bank.tx("A1", "Wire Out", 20000, T0, "Branch", counterparty_country="Myanmar")
    bank.tx("A2", "Wire Out", 20000, T0, "Branch", counterparty_country="United Kingdom")
    out = run(AMLAgent, "EXT2-R03", bank, thresholds)
    assert set(out.entity_id) == {"C1"}


# ----------------------------------------------------------------------------- EXT-3
def test_EXT3_R01_shared_identity_attributes(bank, thresholds):
    bank.customer("S1", phone="416-555-7777", last_name="Alpha")
    bank.customer("S2", phone="416-555-7777", last_name="Beta")
    bank.customer("F1", address="9 Family Rd", last_name="Same")
    bank.customer("F2", address="9 Family Rd", last_name="Same")  # same family: not suspicious
    for c in ("S1", "S2", "F1", "F2"):
        bank.loan(c)
    out = run(IdentityAgent, "EXT3-R01", bank, thresholds)
    assert set(out.entity_id) == {"S1", "S2"}


def test_EXT3_R02_thin_file(bank, thresholds):
    bank.customer("THIN", credit_history_months=4, customer_since=T0 - D(20))
    bank.loan("THIN", requested_amount=80_000)
    bank.loan("C1", requested_amount=80_000)
    out = run(IdentityAgent, "EXT3-R02", bank, thresholds)
    assert set(out.entity_id) == {"THIN"}


def test_EXT3_R03_income_mismatch(bank, thresholds):
    for m in range(3):
        bank.tx("A1", "Payroll Deposit", 3600, T0 - D(30 * m), "Direct Deposit")
        bank.tx("A2", "Payroll Deposit", 3600, T0 - D(30 * m), "Direct Deposit")
    bank.loan("C1", stated_income_final=200_000)
    bank.loan("C2", stated_income_final=62_000)
    out = run(IdentityAgent, "EXT3-R03", bank, thresholds)
    assert set(out.entity_id) == {"C1"}


# ----------------------------------------------------------------------------- collusion linker
def test_LINK_R01_insider_viewed_ato_victims(bank, thresholds):
    victims = ["C1", "C2", "C3"]
    for c in victims:
        bank.access("E8", "Profile View", T0, customer_id=c, business_reason=None)
        bank.access("E2", "Profile View", T0 - D(40), customer_id=c)  # too long before: not linked
    ctx = {"findings": pd.DataFrame({"scenario_id": ["E1-01"] * 3, "entity_id": victims,
                                     "event_time": [T0 + D(5)] * 3})}
    out = run(CollusionLinker, "LINK-R01", bank, thresholds, ctx)
    assert set(out.entity_id) == {"E8"}


# ----------------------------------------------------------------------------- coverage + scoring
def test_every_rule_has_a_test(thresholds):
    import inspect
    import sys
    src = "".join(inspect.getsource(sys.modules[m]) for m in ("test_rules_internal", "test_rules_external"))
    orch = thresholds["orchestrator"]
    for path in orch["agents"] + orch["linkers"]:
        for spec in load_class(path).rules():
            assert f"test_{spec.rule_id.replace('-', '_')}_" in src, f"no test for {spec.rule_id}"


def test_score_combines_rules_and_anomaly(thresholds):
    cfg = thresholds["scoring"]
    f = pd.DataFrame({"entity_type": ["Employee"] * 3, "entity_id": ["E1", "E2", "E2"], "rule_id": ["R1", "R1", "R2"],
                      "severity": ["Critical", "Medium", "Medium"]})
    rs = scoring.rule_scores(f, cfg["severity_points"]).set_index("entity_id").rule_score
    assert rs["E1"] == 100 and rs["E2"] == 75  # two Medium rules reinforce: 1 - 0.5 * 0.5
    assert scoring.tier_of(0.7 * 100 + 0.3 * 50, cfg["tiers"]) == "Critical"
    assert scoring.tier_of(0.7 * 0 + 0.3 * 100, cfg["tiers"]) == "Low"  # anomaly alone never escalates


def test_anomaly_score_ranks_outlier_highest():
    feats = pd.DataFrame({"role": ["Teller"] * 30, "x": [1.0] * 29 + [50.0], "y": [2.0] * 29 + [40.0]},
                         index=[f"E{i}" for i in range(30)])
    s = scoring.anomaly_scores(feats, "role", {"n_estimators": 100, "random_state": 0})
    assert s.idxmax() == "E29"
