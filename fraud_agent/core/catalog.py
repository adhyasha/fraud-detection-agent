"""Scenario names from docs/03_Fraud_Scenario_Catalogue.md (Wave 1 detectable scenarios)."""
from __future__ import annotations

SCENARIOS = {
    "C1-01": "Unauthorized withdrawals",
    "C1-02": "Dormant account manipulation",
    "C1-03": "Unauthorized fund transfers (instruction change)",
    "C1-04": "Account takeover assistance",
    "C1-05": "Unauthorized account modification (contact change)",
    "C1-06": "Cash transaction manipulation (teller skimming)",
    "C1-07": "Transaction reversal fraud",
    "C1-08": "Customer refund manipulation",
    "C1-09": "Unauthorized beneficiary changes",
    "C2-01": "Falsifying income",
    "C2-02": "Fictitious loan applications",
    "C2-03": "Bypassing credit checks",
    "C2-04": "Collusion with borrowers (kickbacks)",
    "C2-05": "Mortgage valuation manipulation",
    "C2-06": "Unauthorized loan modifications",
    "C2-07": "Loan disbursement fraud",
    "C2-09": "Credit limit manipulation",
    "C2-10": "Concealing loan defaults",
    "C5-02": "Customer data theft",
    "C5-03": "Unauthorized credit checks",
    "C5-04": "Trading on confidential information",
    "C5-05": "Credential sharing",
    "C5-06": "Confidential information disclosure",
    "C5-07": "Insider collusion",
    "C5-08": "Unauthorized customer profiling",
    "C5-10": "Customer information extraction",
    "E1-01": "Account takeover",
    "E1-02": "Card testing / velocity",
    "E1-03": "New payee + immediate large transfer",
    "E1-04": "Geographic impossibility",
    "E2-01": "Structuring under $10,000",
    "E2-02": "Rapid movement of funds (funnel)",
    "E2-03": "Round amounts to high-risk jurisdictions",
    "E3-01": "Synthetic identity ring",
    "E3-02": "Thin file, large loan",
    "E3-03": "Income inconsistent with deposits",
}


def scenario_name(sid: str) -> str:
    return SCENARIOS.get(sid, sid)
