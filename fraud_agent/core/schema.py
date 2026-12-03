"""Standard schema the sub-agents work against, plus validation.

Any dataset is mapped onto these table and column names by
config/schema_map.yaml. Validation checks required columns, coerces types and
reports problems in plain language, so a bad extract fails early and clearly.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

# column -> type. Types: id, str, num, dt, bool. "*" marks a required column.
TABLES: dict[str, dict[str, str]] = {
    "branches": {"branch_id*": "id", "branch_name": "str", "city": "str", "region": "str"},
    "employees": {
        "employee_id*": "id", "first_name": "str", "last_name*": "str", "role*": "str", "branch_id*": "id",
        "status": "str", "hire_date": "dt", "termination_date": "dt", "leave_start": "dt", "leave_end": "dt",
        "approval_limit": "num", "phone": "str", "home_address": "str", "home_postal": "str", "is_contractor": "bool"},
    "customers": {
        "customer_id*": "id", "first_name": "str", "last_name*": "str", "age": "num", "address": "str", "city": "str",
        "postal_code": "str", "phone": "str", "email": "str", "sin_token": "str", "home_branch_id": "id",
        "customer_since": "dt", "annual_income": "num", "credit_score": "num", "credit_history_months": "num",
        "is_employee": "bool", "employee_id": "id"},
    "accounts": {
        "account_id*": "id", "customer_id*": "id", "account_type*": "str", "branch_id": "id", "open_date": "dt",
        "status": "str", "last_customer_activity": "dt", "balance": "num", "credit_limit": "num",
        "assigned_advisor_id": "id"},
    "transactions": {
        "txn_id*": "id", "account_id*": "id", "customer_id*": "id", "branch_id": "id", "txn_type*": "str",
        "channel*": "str", "timestamp*": "dt", "amount*": "num", "direction*": "str", "processed_by": "id",
        "approved_by": "id", "reference_ticket": "str", "auth_method": "str", "device_id": "str", "city": "str",
        "country": "str", "ip_country": "str", "merchant_category": "str", "counterparty_name": "str",
        "counterparty_account": "str", "counterparty_country": "str", "reversed_txn_id": "id", "reason_code": "str"},
    "teller_cash_log": {
        "cash_log_id*": "id", "txn_id": "id", "timestamp*": "dt", "teller_id*": "id", "branch_id": "id",
        "txn_type": "str", "slip_amount*": "num", "posted_amount*": "num", "drawer_balanced_eod*": "bool"},
    "account_change_log": {
        "change_id*": "id", "timestamp*": "dt", "customer_id*": "id", "account_id*": "id", "change_type*": "str",
        "old_value": "str", "new_value": "str", "initiated_by": "str", "employee_id": "id", "channel": "str",
        "device_id": "str", "ip_country": "str", "request_ticket": "str", "verification_passed": "bool"},
    "access_log": {
        "event_id*": "id", "timestamp*": "dt", "employee_id*": "id", "event_type*": "str", "customer_id": "id",
        "records_count": "num", "location": "str", "ip_country": "str", "device_id": "str",
        "business_reason": "str", "linked_reference": "str"},
    "loans": {
        "loan_id*": "id", "customer_id*": "id", "product*": "str", "branch_id": "id", "application_date*": "dt",
        "officer_id*": "id", "approver_id": "id", "broker_id": "str", "appraiser_id": "str",
        "requested_amount": "num", "approved_amount": "num", "stated_income_initial": "num",
        "stated_income_final": "num", "credit_score": "num", "credit_bureau_pulled": "bool",
        "property_value": "num", "property_postal_fsa": "str", "decision": "str", "decision_date": "dt",
        "funded_date": "dt", "disbursement_account_id": "str", "disbursement_account_owner": "str",
        "status": "str", "days_past_due": "num"},
    "loan_change_log": {
        "loan_change_id*": "id", "timestamp*": "dt", "loan_id*": "id", "employee_id*": "id", "field*": "str",
        "old_value": "str", "new_value": "str", "second_approver_id": "id", "document_ref": "str", "reason": "str"},
    "employee_trades": {
        "trade_id*": "id", "timestamp*": "dt", "employee_id*": "id", "ticker*": "str", "side": "str",
        "quantity": "num", "price": "num", "preclearance_id": "str"},
    "restricted_list": {
        "ticker*": "str", "company": "str", "added_date*": "dt", "announcement_date": "dt", "removed_date": "dt",
        "deal_codename": "str"},
}

# Standard vocabulary the rules rely on. Map source codes to these in schema_map.yaml.
VOCABULARY = {
    "transactions.txn_type": ["Cash Deposit", "Cash Withdrawal", "Debit Purchase", "Credit Purchase", "e-Transfer In",
                              "e-Transfer Out", "Wire In", "Wire Out", "Bill Payment", "Internal Transfer",
                              "Fee Reversal", "Service Fee", "Reversal", "Payroll Deposit", "Loan Disbursement"],
    "transactions.direction": ["Credit", "Debit"],
    "account_change_log.change_type": ["Email Change", "Phone Change", "Address Change", "Payee Added",
                                       "Online Limit Change", "Password Reset", "Account Reactivation",
                                       "Transfer Instruction Change", "Credit Limit Change"],
    "access_log.event_type": ["Login", "Profile View", "Customer Search", "Credit Bureau Pull", "Report Export"],
}

_TRUE = {"true", "1", "yes", "y", "t"}
_FALSE = {"false", "0", "no", "n", "f"}


def columns(table: str) -> dict[str, tuple[str, bool]]:
    """{column: (type, required)} for a standard table."""
    return {c.rstrip("*"): (t, c.endswith("*")) for c, t in TABLES[table].items()}


class SchemaError(ValueError):
    """Raised when a table cannot be used because required columns are missing or unreadable."""


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def _to_bool(s: pd.Series) -> pd.Series:
    if s.dtype == bool:
        return s
    low = s.astype("string").str.strip().str.lower()
    out = pd.Series(pd.NA, index=s.index, dtype="boolean")
    out[low.isin(_TRUE)] = True
    out[low.isin(_FALSE)] = False
    return out


def coerce_table(name: str, df: pd.DataFrame, report: ValidationReport | None = None) -> pd.DataFrame:
    """Add missing optional columns, coerce types and check required columns."""
    report = report if report is not None else ValidationReport()
    spec = columns(name)
    df = df.copy()
    missing = [c for c, (_, req) in spec.items() if req and c not in df.columns]
    if missing:
        report.errors.append(f"{name}: required column(s) missing: {', '.join(missing)}")
        raise SchemaError(report.errors[-1])
    for col, (typ, req) in spec.items():
        if col not in df.columns:
            df[col] = pd.NA
            report.warnings.append(f"{name}.{col}: optional column not in source; left empty")
            continue
        s = df[col]
        if typ == "dt":
            conv = pd.to_datetime(s, errors="coerce")
            bad = int((conv.isna() & s.notna()).sum())
            if bad:
                report.warnings.append(f"{name}.{col}: {bad} value(s) are not valid dates; treated as blank")
            df[col] = conv
        elif typ == "num":
            conv = pd.to_numeric(s, errors="coerce")
            bad = int((conv.isna() & s.notna()).sum())
            if bad:
                report.warnings.append(f"{name}.{col}: {bad} value(s) are not numbers; treated as blank")
            df[col] = conv
        elif typ == "bool":
            df[col] = _to_bool(s)
        else:
            df[col] = s.astype("object").where(s.notna(), None)
        if req and df[col].isna().any():
            n = int(df[col].isna().sum())
            msg = f"{name}.{col}: {n} blank value(s) in a required column"
            if typ in ("id", "dt"):
                report.errors.append(msg)
                raise SchemaError(msg)
            report.warnings.append(msg)
    pk = next(iter(spec))
    if spec[pk][1] and df[pk].duplicated().any() and name != "restricted_list":
        report.errors.append(f"{name}.{pk}: {int(df[pk].duplicated().sum())} duplicate key(s)")
        raise SchemaError(report.errors[-1])
    return df


def validate(tables: dict[str, pd.DataFrame]) -> tuple[dict[str, pd.DataFrame], ValidationReport]:
    """Coerce and validate every known table. Unknown tables are passed through untouched."""
    report = ValidationReport()
    out = {}
    for name, df in tables.items():
        out[name] = coerce_table(name, df, report) if name in TABLES else df
    for name in TABLES:
        if name not in out:
            report.warnings.append(f"{name}: table not supplied; sub-agent rules that need it will be skipped")
    return out, report
