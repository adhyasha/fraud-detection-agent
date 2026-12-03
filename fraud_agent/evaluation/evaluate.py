"""Evaluation step: compare the agent's outputs with the synthetic answer key.

This is the ONLY code that reads data/ground_truth/. It runs after
`python run.py` and never feeds anything back into detection.

    python -m fraud_agent.evaluation.evaluate

Writes to outputs/:
    evaluation_by_scenario.csv  record- and entity-level recall, and precision, per planted scenario
    evaluation_by_rule.csv      precision of each rule (share of its findings backed by planted records)
    evaluation_summary.json     headline numbers, incl. the Employees to Review list vs planted insiders

Definitions
    record recall   share of a scenario's labelled records that appear as evidence in any finding
    entity recall   share of a scenario's labelled culprits (employee, or customer for external
                    scenarios) that the agent flagged at all
    precision       share of a rule's findings whose evidence contains at least one labelled record
                    (any scenario). A finding on planted fraud under a different scenario still counts.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]


def evaluate(outputs: Path, labels_path: Path) -> dict:
    f = pd.read_csv(outputs / "findings.csv")
    reg = pd.read_csv(outputs / "risk_register.csv")
    etr = pd.read_csv(outputs / "employees_to_review.csv")
    lab = pd.read_csv(labels_path)
    lab["ref"] = lab.record_table + ":" + lab.record_id.astype(str)

    f["refs"] = f.evidence.fillna("").str.split("; ")
    evidence = set(r for refs in f.refs for r in refs if r)
    flagged = set(reg.entity_id)
    labelled = set(lab.ref)

    # --- per scenario
    rows = []
    for (sid, name, agent), g in lab.groupby(["scenario_id", "scenario_name", "sub_agent"]):
        rec = g[g.record_table != "employees"]
        hit = rec.ref.isin(evidence) | ((rec.record_table == "customers") & rec.record_id.isin(flagged))
        internal = sid.startswith("C")
        ents = set(g.employee_id.dropna()) if internal else set(g.customer_id.dropna())
        ents_hit = {e for e in ents if e in flagged}
        fs = f[f.scenario_id == sid]
        prec = fs.refs.map(lambda r: any(x in labelled for x in r)).mean() if len(fs) else None
        rows.append(dict(sub_agent=agent, scenario_id=sid, scenario_name=name,
                         labelled_records=len(rec), records_detected=int(hit.sum()),
                         record_recall=round(hit.mean(), 3) if len(rec) else None,
                         labelled_entities=len(ents), entities_flagged=len(ents_hit),
                         entity_recall=round(len(ents_hit) / len(ents), 3) if ents else None,
                         findings=len(fs), precision=round(prec, 3) if prec is not None else None))
    by_sc = pd.DataFrame(rows).sort_values("scenario_id")

    # --- per rule
    f["tp"] = f.refs.map(lambda r: any(x in labelled for x in r))
    by_rule = (f.groupby(["agent_id", "rule_id", "rule_name", "scenario_id"])
               .agg(findings=("finding_id", "size"), true_positives=("tp", "sum")).reset_index())
    by_rule["precision"] = (by_rule.true_positives / by_rule.findings).round(3)

    # --- employees to review vs planted insiders
    insiders = set(lab.employee_id.dropna())
    review = set(etr.employee_id)
    flagged_emp = set(reg[reg.entity_type == "Employee"].entity_id)
    ext = lab[lab.sub_agent.str.startswith("EXT")]
    victims = set(ext.customer_id.dropna())
    cust_flag = set(reg[reg.entity_type == "Customer"].entity_id)
    run = json.loads((outputs / "run_summary.json").read_text()) if (outputs / "run_summary.json").exists() else {}
    summary = dict(
        findings_run_at=run.get("run_at"),
        planted_scenarios=int(lab.scenario_id.nunique()), labelled_records=len(lab),
        overall_record_recall=round(lab[lab.record_table != "employees"].ref.isin(evidence).mean(), 3),
        overall_finding_precision=round(f.tp.mean(), 3),
        planted_insiders=len(insiders), employees_to_review=len(review),
        insiders_in_review_list=len(insiders & review),
        review_list_precision=round(len(insiders & review) / len(review), 3) if review else None,
        review_list_recall=round(len(insiders & review) / len(insiders), 3) if insiders else None,
        insiders_missed=sorted(insiders - review), non_insiders_in_review=sorted(review - insiders),
        employees_flagged_any_tier=len(flagged_emp),
        external_customers_planted=len(victims), external_customers_flagged=len(victims & cust_flag),
        customers_flagged=len(cust_flag), customers_flagged_not_planted=len(cust_flag - set(lab.customer_id.dropna())),
        scenarios_below_80pct_record_recall=by_sc[by_sc.record_recall < 0.8].scenario_id.tolist(),
    )
    by_sc.to_csv(outputs / "evaluation_by_scenario.csv", index=False)
    by_rule.to_csv(outputs / "evaluation_by_rule.csv", index=False)
    (outputs / "evaluation_summary.json").write_text(json.dumps(summary, indent=2))
    return dict(by_scenario=by_sc, by_rule=by_rule, summary=summary)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--outputs", default=str(ROOT / "outputs"))
    ap.add_argument("--labels", default=str(ROOT / "data" / "ground_truth" / "fraud_labels.csv"))
    ap.add_argument("--no-reports", action="store_true", help="do not rebuild the reports afterwards")
    a = ap.parse_args(argv)
    res = evaluate(Path(a.outputs), Path(a.labels))
    pd.set_option("display.width", 200)
    print(res["by_scenario"].drop(columns=["sub_agent"]).to_string(index=False))
    print()
    print(res["by_rule"].to_string(index=False))
    print(json.dumps(res["summary"], indent=2))
    if not a.no_reports:
        # Reports read only the evaluation outputs written above, never the answer key itself.
        from ..reports.build import build_all
        paths = build_all(a.outputs)
        print(f"\nReports rebuilt with the Model Validation section: {paths['html'].parent}")


if __name__ == "__main__":
    main()
