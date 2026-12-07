"""Fraud Risk Assessment report (Word + PDF): executive summary first, analyst appendix after.

Every sentence is generated from the run's outputs, so another dataset gets its own story.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .catalogue import rule_catalogue, scenario_summary
from .charts import build_charts
from .common import BANK, CREDIT, FOOTER, NOTICE, PROJECT, Inputs, exposure, held_back, money
from .controls import PROGRAMME, controls_table
from .md_export import to_docx, to_pdf

EXT_ACTION = {
    "Likely victim (account compromised)": "Contact the customer, secure the account, recover funds where possible",
    "Subject of AML review": "AML analyst assessment; file an STR with FINTRAC where reasonable grounds to suspect",
    "Suspected applicant fraud": "Hold or decline pending identity and income verification; review the funded loans",
}

PDF_WIDTHS = {
    ("#", "Employee", "Role", "Branch", "Score", "Tier", "Scenarios", "Main reason"): [4.5, 9.5, 11, 8, 7, 8, 11, 35],
    ("Customer", "Branch", "Score", "Tier", "Scenarios", "Main reason"): [10, 8, 7, 8, 11, 46],
    ("Group", "Customers", "Critical", "Indicative amount", "Next step"): [18, 9, 8, 11, 40],
    ("Rule", "Severity", "Reason", "Evidence"): [11, 9, 50, 20],
    ("Scenario", "Preventive control", "Detective control", "Owner", "Reference"): [8.5, 25, 22, 11, 14],
    ("Scenario", "Name", "Sub-agent", "Flagged", "Critical", "Indicative amount"): [9, 25, 21, 8, 8, 12],
    ("Rule", "Scenario", "Rule description", "Thresholds"): [11, 9, 31, 29],
    ("Scenario", "Name", "Records", "Recall", "Precision"): [8, 40, 9, 9, 9],
}


def cell(x, limit: int | None = None) -> str:
    s = "" if x is None or (isinstance(x, float) and pd.isna(x)) else str(x)
    s = s.replace("|", "/").replace("\n", " ")
    return s if not limit or len(s) <= limit else s[: limit - 3].rsplit(" ", 1)[0] + "..."


def table(headers: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(cell(c) for c in r) + " |" for r in rows]
    return "\n".join(out) + "\n"


def _evidence(ev: str, n: int = 4) -> str:
    ids = [e.split(":", 1)[-1] for e in str(ev).split("; ") if e]
    return ", ".join(ids[:n]) + (f" (+{len(ids) - n} more)" if len(ids) > n else "")


def build_markdown(inp: Inputs, thresholds: dict, chart_dir: Path) -> str:
    k, f, reg, rev = inp.kpi, inp.findings, inp.register, inp.review
    charts = build_charts(inp, chart_dir)
    rel = lambda p: p.name  # noqa: E731  (images live next to the markdown)
    sc = scenario_summary(f, inp.validation)
    cust = reg[reg.entity_type == "Customer"]
    L: list[str] = []
    a = L.append
    sev = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    first = (f.assign(_s=f.severity.map(sev)).sort_values(["_s", "amount"], ascending=[True, False])
             .drop_duplicates(["entity_type", "entity_id"]).set_index(["entity_type", "entity_id"]).reason)

    def why(entity_type: str, entity_id: str) -> str:
        """Most severe finding's reason (reasons may contain '|', so never split the joined top_reasons)."""
        return str(first.get((entity_type, entity_id), ""))

    # ---------------------------------------------------------------- cover + executive summary
    a(f"# Fraud Risk Assessment: {BANK}")
    a(f"**{PROJECT}** | {CREDIT} | Run {pd.Timestamp(k['run_at']):%d %B %Y}")
    a(f"> {NOTICE} Individuals are shown by ID and role only.")
    a("## 1. Executive summary")
    a(f"The agent reviewed **{k['staff']:,} staff, {k['customers']:,} customers and {k['transactions']:,} transactions** "
      f"({k['period']}). It raised **{k['findings']} findings** across **{k['scenarios']} fraud scenarios**. "
      f"**{k['employees_to_review']} employees** reach the review threshold ({k['employees_critical']} Critical, "
      f"{k['employees_high']} High), and **{k['customers_flagged']} customers** are flagged for external fraud. "
      f"Indicative amounts linked to the findings total **{money(k['exposure_internal'])} internal** and "
      f"**{money(k['exposure_external'])} external** (each transaction or loan counted once, even when several "
      f"rules flag it; these are amounts at risk for review, not confirmed losses).")
    a(table(["Measure", "Result"], [
        ["Employees to Review (High + Critical)", f"{k['employees_to_review']} of {k['staff']:,} staff"],
        ["  of which Critical (escalate within 24 hours)", k["employees_critical"]],
        ["Employees on the Medium watchlist", k["employees_medium"]],
        ["Customers flagged (victims, AML subjects, applicants)", k["customers_flagged"]],
        ["Findings / rules that fired", f"{k['findings']} / {k['rules_fired']}"],
        ["Model validation (synthetic answer key)", _val_line(inp)],
    ]))
    a("### Frauds most likely to be occurring")
    for cat, label in (("Internal", "Internal (staff)"), ("External", "External (customers and outsiders)")):
        top = sc[sc.category == cat].sort_values(["critical", "entities", "amount"], ascending=False).head(5)
        if len(top):
            a(f"**{label}:** " + "; ".join(f"{r.scenario_name} ({r.entities} flagged)" for r in top.itertuples()) + ".")
    a("### Immediate actions")
    acts = []
    if k["employees_critical"]:
        acts.append(f"Escalate the {k['employees_critical']} Critical employees to Fraud Investigations within 24 hours; "
                    f"consider restricting their system access pending review (Appendix A).")
    if k["employees_high"]:
        acts.append(f"Complete a second-line review of the {k['employees_high']} High-tier employee(s) within 5 business days.")
    for persp, n in cust.perspective.value_counts().items():
        acts.append(f"{n} customer(s), {persp[0].lower() + persp[1:]}: {EXT_ACTION.get(persp, 'review')}.")
    if k["employees_medium"]:
        acts.append(f"Keep {k['employees_medium']} Medium-tier employee(s) on a monitoring watchlist; they may have been "
                    f"exploited by others rather than complicit.")
    a("\n".join(f"{i}. {x}" for i, x in enumerate(acts, 1)))
    a("### Top preventive measures")
    top_sc = sc.sort_values(["critical", "entities"], ascending=False).scenario_id.head(5)
    ct = controls_table(top_sc).set_index("scenario_id").reindex(top_sc).dropna(how="all")
    a("\n".join(f"- **{sid}:** {r.preventive_control} ({r.reference})." for sid, r in ct.iterrows()))
    a("<<<PAGEBREAK>>>")

    # ---------------------------------------------------------------- 2. scope & approach
    a("## 2. Scope and approach")
    a("**Data analysed:** " + ", ".join(f"{t} ({n:,})" for t, n in inp.summary.get("rows", {}).items()) + ".")
    a("**Method.** Ten specialist sub-agents are planned. Wave 1 runs six of them plus a collusion linker, and each "
      "applies explainable rules taken from the Fraud Scenario Catalogue. Every finding states its reason in plain "
      "English and lists the records behind it. An Isolation Forest scores how unusual each employee is compared with "
      "peers in the same role, and each customer compared with all customers. The 0-100 risk score is 70% rules and "
      "30% anomaly, so an anomaly alone never rises above Low. Tiers: Low under 40, Medium 40-64, High 65-84, "
      "Critical 85 and above.")
    stats = pd.DataFrame(inp.summary.get("agents", []))
    if len(stats):
        a(table(["Sub-agent", "Type", "Rules", "Findings"],
                [[f"{r.agent_id} {r.agent}", r.category, r.rules, r.findings] for r in stats.itertuples()]))
    a(table(["Framework", "How this agent applies it"], [
        ["OSFI E-21 Operational Risk & Resilience", "Internal fraud treated as an operational-risk event type; findings feed the loss-event and control-testing process"],
        ["OSFI B-13 Technology & Cyber Risk", "Access-log analytics: credential sharing, data exfiltration, privileged look-ups"],
        ["OSFI E-23 Model Risk Management", "Documented rules and thresholds, explainable scores, independent validation against a labelled test set (Section 7)"],
        ["FINTRAC / PCMLTFA", "Structuring under the $10,000 LCTR threshold, funnel accounts and higher-risk wires routed for STR assessment"],
        ["Three Lines model", "Controls owned by 1L, alerts monitored by 2L, rules tested by 3L (Section 6)"],
        ["COSO 2013 / ACFE Fraud Tree", "Controls mapped to COSO components; scenarios follow ACFE categories (asset misappropriation, corruption)"],
    ]))
    a("**Outside the scope of this run:** Wave 2 categories (payroll and expenses, financial reporting, vendors, "
      "cyber and digital channel), case management, and live data feeds.")

    # ---------------------------------------------------------------- 3. employees to review
    a("## 3. Employees to Review")
    a(f"All employees in the High or Critical tier, ranked by risk score. The full detail behind each is in Appendix A "
      f"and the Excel workbook.")
    if "review" in charts:
        a(f"![Risk score by employee; colour shows tier, labelled on each bar.]({rel(charts['review'])})")
    a(table(["#", "Employee", "Role", "Branch", "Score", "Tier", "Scenarios", "Main reason"],
            [[r.rank, r.employee_id, r.role, r.branch_id, f"{r.risk_score:.0f}", r.tier, r.scenarios,
              cell(why("Employee", r.employee_id), 230)] for r in rev.itertuples()]))
    wl = reg[(reg.entity_type == "Employee") & (reg.tier == "Medium")]
    if len(wl):
        a("**Medium watchlist:** " + "; ".join(f"{r.entity_id} ({r.role}, {r.branch_id}, score {r.risk_score:.0f}): "
                                               f"{cell(why('Employee', r.entity_id), 200)}" for r in wl.itertuples()))
    if inp.memory and "memory_status" in reg:
        s = inp.memory["summary"]
        cnt = reg.memory_status.value_counts()
        a("### Case memory: what changed since the last run")
        if not s.get("previous_runs"):
            a("This is the first run the agent's case memory has seen, so every flag is new. From the next run, each flag "
              "is labelled New, Repeat, Rising, Returned or Reopened, and reviewer decisions recorded in "
              "`outputs/memory/decisions.csv` are applied.")
        else:
            a(f"Compared with {s['previous_runs']} earlier run(s): " + ", ".join(f"{int(cnt.get(x, 0))} {x.lower()}" for x in
              ["New", "Rising", "Returned", "Reopened", "Review due", "Held back", "Repeat"] if cnt.get(x, 0)) + ".")
            hot = reg[reg.memory_status.isin(["Rising", "Returned", "Reopened", "Review due"])].head(15)
            if len(hot):
                a(table(["ID", "Type", "Status", "Score", "Tier", "Note"],
                        [[r.entity_id, r.entity_type, r.memory_status, f"{r.risk_score:.0f}", r.tier, cell(r.memory_note, 220)]
                         for r in hot.itertuples()]))
            hb = reg[held_back(reg)]
            if len(hb):
                a("**Held back after review** (not on the list above): " + "; ".join(
                    f"{r.entity_id} ({cell(r.memory_note, 200)})" for r in hb.head(10).itertuples()))
        fb = inp.memory["feedback"]
        flag = fb[fb.suggestion.astype(str).str.contains("review this rule")] if len(fb) else fb
        if len(flag):
            a("**Rule feedback from reviewer decisions:** " + "; ".join(f"{r.rule_id}: {r.suggestion}" for r in flag.itertuples()))
    a("<<<PAGEBREAK>>>")

    # ---------------------------------------------------------------- 4. typology
    a("## 4. Results by fraud typology")
    a(f"![Distinct employees or customers flagged by each sub-agent.]({rel(charts['subagents'])})")
    a(table(["Scenario", "Name", "Sub-agent", "Flagged", "Critical", "Indicative amount"],
            [[r.scenario_id, r.scenario_name, r.sub_agent, r.entities, r.critical, money(r.amount)] for r in sc.itertuples()]))
    a("Indicative amounts are the values on the flagged records. They are not confirmed losses.")

    # ---------------------------------------------------------------- 5. external
    a("## 5. External fraud: customers affected")
    pc = cust.groupby("perspective").agg(n=("entity_id", "size"), crit=("tier", lambda s: int((s == "Critical").sum())),
                                         ids=("entity_id", set)).reset_index()
    cf = inp.findings[inp.findings.entity_type == "Customer"]
    pc["amt"] = [exposure(cf[cf.entity_id.isin(ids)]) for ids in pc.ids]
    a(table(["Group", "Customers", "Critical", "Indicative amount", "Next step"],
            [[r.perspective, r.n, r.crit, money(r.amt), EXT_ACTION.get(r.perspective, "")] for r in pc.itertuples()]))
    top = cust.head(10)
    a(table(["Customer", "Branch", "Score", "Tier", "Scenarios", "Main reason"],
            [[r.entity_id, r.branch_id, f"{r.risk_score:.0f}", r.tier, r.scenarios, cell(why("Customer", r.entity_id), 200)]
             for r in top.itertuples()]))
    a("<<<PAGEBREAK>>>")

    # ---------------------------------------------------------------- 6. controls
    a("## 6. Recommended preventive measures")
    a("Controls for each scenario the agent detected, with the owning line of defence and the most relevant Canadian "
      "reference. Preventive controls stop the fraud happening. Detective controls are what this agent automates.")
    ct = controls_table(sc.scenario_id)
    a(table(["Scenario", "Preventive control", "Detective control", "Owner", "Reference"],
            [[r.scenario_id, r.preventive_control, r.detective_control, r.owner, r.reference] for r in ct.itertuples()]))
    a("### Programme-level measures")
    a(table(["Area", "Measure", "Reference"], [list(p) for p in PROGRAMME]))

    # ---------------------------------------------------------------- 7. validation
    a("## 7. Model validation (OSFI E-23)")
    if inp.validation:
        s, v = inp.validation["summary"], inp.validation["by_scenario"]
        a(f"The synthetic dataset contains {s['labelled_records']:,} planted fraud records across "
          f"{s['planted_scenarios']} scenarios and {s['planted_insiders']} insiders, held in an answer key that the "
          f"detection agent never reads. A separate evaluation step compared the findings with that key.")
        a(table(["Measure", "Result"], [
            ["Record recall (planted records found)", f"{s['overall_record_recall']:.1%}"],
            ["Finding precision (findings backed by planted fraud)", f"{s['overall_finding_precision']:.1%}"],
            ["Planted insiders on the review list", f"{s['insiders_in_review_list']} of {s['planted_insiders']}"],
            ["Review-list precision", f"{s['review_list_precision']:.0%}"],
            ["External cases flagged", f"{s['external_customers_flagged']} of {s['external_customers_planted']}"],
            ["Customers flagged that were not planted", s["customers_flagged_not_planted"]]]))
        if "validation" in charts:
            a(f"![Recall and precision per scenario on the synthetic answer key.]({rel(charts['validation'])})")
        miss = v[v.record_recall < 1].dropna(subset=["record_recall"])
        if len(miss):
            a("**Known misses:** " + "; ".join(f"{r.scenario_id} {r.scenario_name} ({r.records_detected}/{r.labelled_records})"
                                                for r in miss.itertuples()) + ". These are boundary cases kept at the approved thresholds.")
        a("> Caveat: the rules and the planted data come from the same scenario catalogue, so these results show the "
          "pipeline works end to end, not how accurate it would be in production. Real data will need threshold "
          "tuning with the first line, ongoing alert-quality monitoring and independent validation.")
    else:
        a(inp.validation_note)

    # ---------------------------------------------------------------- 8. limitations
    a("## 8. Limitations and next steps")
    a("\n".join(f"- {x}" for x in [
        "Rules find only the patterns they describe; new schemes need new rules (Wave 2 adds four sub-agents as plug-ins).",
        "Household links (same surname and address) are leads, not proof of a relationship.",
        "Thresholds are catalogue defaults and should be tuned on real alert outcomes.",
        "The anomaly score ranks how unusual behaviour is; it is not a probability of fraud.",
        "Amounts are indicative values on flagged records, not confirmed losses.",
        "Every finding needs human review before any employment or customer action (procedural fairness, privacy).",
    ]))

    # ---------------------------------------------------------------- appendices
    a("<<<PAGEBREAK>>>")
    a("## Appendix A. Employee case detail")
    for r in rev.itertuples():
        a(f"### {r.rank}. {r.employee_id}: {r.role}, {r.branch_id} ({r.tier}, score {r.risk_score:.0f})")
        a(f"**Recommended action:** {r.recommended_action} Rule score {r.rule_score:.0f}, anomaly percentile "
          f"{r.anomaly_score:.0f}.")
        ef = f[(f.entity_type == "Employee") & (f.entity_id == r.employee_id)]
        a(table(["Rule", "Severity", "Reason", "Evidence"],
                [[x.rule_id, x.severity, x.reason, _evidence(x.evidence)] for x in ef.itertuples()]))
    a("## Appendix B. Rule catalogue")
    rc = rule_catalogue(thresholds)
    a(table(["Rule", "Scenario", "Rule description", "Thresholds"],
            [[r.rule_id, r.scenario_id, r.rule, r.thresholds.replace('"', "").strip("{}") or "fixed logic"]
             for r in rc.itertuples()]))
    return "\n\n".join(L)


def _val_line(inp: Inputs) -> str:
    if not inp.validation:
        return "Not run for this output"
    s = inp.validation["summary"]
    return (f"{s['overall_record_recall']:.1%} recall, {s['overall_finding_precision']:.1%} precision; "
            f"{s['insiders_in_review_list']}/{s['planted_insiders']} insiders found")


def build_report(inp: Inputs, thresholds: dict, folder: Path) -> dict[str, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    md = build_markdown(inp, thresholds, folder)
    mdp = folder / "Fraud_Risk_Assessment.md"
    mdp.write_text(md, encoding="utf-8")
    to_docx(md, folder / "Fraud_Risk_Assessment.docx", base=folder, footer=FOOTER)
    to_pdf(md, folder / "Fraud_Risk_Assessment.pdf", base=folder, footer_text=FOOTER, col_widths=PDF_WIDTHS)
    return {"md": mdp, "docx": folder / "Fraud_Risk_Assessment.docx", "pdf": folder / "Fraud_Risk_Assessment.pdf"}
