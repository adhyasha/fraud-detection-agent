"""Excel risk workbook: the working file for analysts (filterable, one sheet per view)."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl.formatting.rule import DataBarRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .catalogue import rule_catalogue, scenario_summary
from .common import BANK, CREDIT, NOTICE, PROJECT, TIER_COLOR, TIER_TEXT, Inputs, money
from .controls import PROGRAMME, controls_table

HEAD = PatternFill("solid", fgColor="1F3A5F")
WRAP = {"reason", "top_reasons", "recommended_action", "scenario_names", "evidence", "preventive_control",
        "detective_control", "thresholds", "rule", "note", "thresholds_used", "description"}
MONEY = {"amount", "total_amount"}


def _sheet(xw, name: str, df: pd.DataFrame, tier_col: str | None = "tier", bar_col: str | None = None):
    df.to_excel(xw, sheet_name=name, index=False)
    ws = xw.sheets[name]
    for c in ws[1]:
        c.fill, c.font = HEAD, Font(bold=True, color="FFFFFF")
        c.alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 30
    for i, col in enumerate(df.columns, start=1):
        letter = get_column_letter(i)
        sample = df[col].astype(str).head(200)
        width = min(max(len(str(col)) + 2, int(sample.str.len().fillna(0).quantile(0.9)) + 2 if len(sample) else 10), 70)
        if col in WRAP:
            width = 70 if col in ("reason", "top_reasons", "evidence") else 45
        ws.column_dimensions[letter].width = max(width, 9)
        if col in WRAP or col in MONEY:
            for cell in ws[letter][1:]:
                if col in WRAP:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
                else:
                    cell.number_format = '"$"#,##0'
    if tier_col and tier_col in df.columns:
        idx = list(df.columns).index(tier_col) + 1
        for cell in ws[get_column_letter(idx)][1:]:
            t = cell.value
            if t in TIER_COLOR:
                cell.fill = PatternFill("solid", fgColor=TIER_COLOR[t].lstrip("#"))
                cell.font = Font(bold=True, color=TIER_TEXT[t].lstrip("#"))
    if bar_col and bar_col in df.columns and len(df):
        letter = get_column_letter(list(df.columns).index(bar_col) + 1)
        ws.conditional_formatting.add(f"{letter}2:{letter}{len(df) + 1}",
                                      DataBarRule(start_type="num", start_value=0, end_type="num", end_value=100,
                                                  color="338CED"))
    ws.freeze_panes = "B2"
    if len(df):
        ws.auto_filter.ref = ws.dimensions
    return ws


def _validation_line(inp: Inputs) -> str:
    if not inp.validation:
        return inp.validation_note
    s = inp.validation["summary"]
    return (f"Record recall {s['overall_record_recall']:.1%}, finding precision {s['overall_finding_precision']:.1%}; "
            f"{s['insiders_in_review_list']} of {s['planted_insiders']} planted insiders on the review list "
            f"(synthetic answer key; see 'Model Validation' sheet).")


def build_workbook(inp: Inputs, thresholds: dict, path: Path) -> Path:
    k = inp.kpi
    cover = [
        (PROJECT, ""), (BANK, ""), (CREDIT, ""), (NOTICE, ""), ("", ""),
        ("Run at", k["run_at"]), ("Dataset", k["dataset"]), ("Activity period", k["period"]),
        ("Staff / customers / transactions analysed", f"{k['staff']:,} / {k['customers']:,} / {k['transactions']:,}"),
        ("", ""),
        ("Findings (rule hits)", k["findings"]), ("Rules that fired", k["rules_fired"]),
        ("Employees flagged (any tier)", k["employees_flagged"]),
        ("Employees to Review (High + Critical)", k["employees_to_review"]),
        ("  of which Critical", k["employees_critical"]), ("Customers flagged", k["customers_flagged"]),
        ("Indicative exposure, internal findings", money(k["exposure_internal"])),
        ("Indicative exposure, external findings", money(k["exposure_external"])),
        ("", ""),
        ("Scoring", "70% explainable rules + 30% Isolation Forest anomaly; tiers Low <40, Medium 40-64, High 65-84, Critical 85+"),
        ("Model validation", _validation_line(inp)),
        ("Names", "Not shown by design: IDs and role only (need-to-know)."),
    ]
    sheets_help = [
        ("Employees to Review", "Ranked High/Critical employees with top reasons and recommended action"),
        ("Risk Register", "Every flagged employee and customer, with score and tier"),
        ("Findings", "Every rule hit: reason, severity, evidence record IDs, thresholds used"),
        ("Scenario Summary", "Findings and exposure by fraud scenario"),
        ("Controls", "Preventive and detective controls per scenario (Three Lines, COSO, reference)"),
        ("Rule Catalogue", "All rules, the data they use and their current thresholds"),
        ("Employee Scores", "All employees: behaviour features and anomaly score"),
    ]
    if inp.memory:
        s = inp.memory["summary"]
        cover.append(("Case memory", f"{s.get('previous_runs', 0)} earlier run(s) remembered; "
                      + ", ".join(f"{v} {k.lower()}" for k, v in s.get("status_counts", {}).items())))
        sheets_help += [("Case Memory", "New / Repeat / Rising / Returned / Reopened / Held back, with score change and notes"),
                        ("Decisions Log", "Reviewer decisions, append-only audit trail"),
                        ("Rule Feedback", "Per rule: reviewed cases, confirmed vs false positives, suggestion")]
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        cov = pd.DataFrame(cover, columns=["Item", "Value"])
        ws = _sheet(xw, "Summary", cov, tier_col=None)
        ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 45, 100
        for r in range(2, 6):
            ws[f"A{r}"].font = Font(bold=True, size=14 if r == 2 else 11, color="1F3A5F")
        start = len(cov) + 3
        ws.cell(row=start, column=1, value="Sheets in this workbook").font = Font(bold=True, color="1F3A5F")
        for i, (s, d) in enumerate(sheets_help, start=start + 1):
            ws.cell(row=i, column=1, value=s)
            ws.cell(row=i, column=2, value=d)
        ws.auto_filter.ref = None

        etr_cols = ["rank", "employee_id", "role", "branch_id", "risk_score", "tier", "rule_score", "anomaly_score",
                    "max_severity", "findings", "scenarios", "scenario_names", "total_amount", "top_reasons",
                    "recommended_action"]
        _sheet(xw, "Employees to Review", inp.review[[c for c in etr_cols if c in inp.review]], bar_col="risk_score")
        _sheet(xw, "Risk Register", inp.register, bar_col="risk_score")
        fcols = ["finding_id", "agent_id", "entity_type", "entity_id", "rule_id", "scenario_id", "scenario_name",
                 "severity", "reason", "event_time", "amount", "customer_id", "account_id", "evidence_count", "evidence",
                 "thresholds_used"]
        _sheet(xw, "Findings", inp.findings[[c for c in fcols if c in inp.findings]], tier_col="severity")
        _sheet(xw, "Scenario Summary", scenario_summary(inp.findings, inp.validation), tier_col=None)
        ctl = controls_table()
        prog = pd.DataFrame([dict(scenario_id=f"PROGRAMME: {a}", preventive_control=b, detective_control="",
                                  owner="Enterprise", coso="", reference=c) for a, b, c in PROGRAMME])
        _sheet(xw, "Controls", pd.concat([ctl, prog], ignore_index=True), tier_col=None)
        _sheet(xw, "Rule Catalogue", rule_catalogue(thresholds), tier_col=None)
        if inp.validation:
            _sheet(xw, "Model Validation", inp.validation["by_scenario"], tier_col=None)
            _sheet(xw, "Validation by Rule", inp.validation["by_rule"], tier_col=None)
        _sheet(xw, "Employee Scores", inp.employee_scores, bar_col="risk_score")
        if inp.memory:
            mcols = ["entity_type", "entity_id", "role", "risk_score", "tier", "memory_status", "previous_score",
                     "score_change", "runs_flagged", "first_flagged", "last_decision", "held_back", "memory_note"]
            _sheet(xw, "Case Memory", inp.register[[c for c in mcols if c in inp.register]])
            dec = inp.memory["decisions"]
            _sheet(xw, "Decisions Log", dec if len(dec) else pd.DataFrame(
                [{"note": "No reviewer decisions yet. Record them in outputs/memory/decisions.csv."}]), tier_col=None)
            fb = inp.memory["feedback"]
            _sheet(xw, "Rule Feedback", fb if len(fb) else pd.DataFrame(
                [{"note": "Appears once reviewers record decisions."}]), tier_col=None)
    return path
