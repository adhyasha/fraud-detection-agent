"""Run the Fraud Detection Agent end-to-end.

    python run.py                                  # synthetic Aurora Maple Bank data
    python run.py --data-dir path/to/csvs --config-dir path/to/config

Writes to outputs/:
    findings.csv            every rule hit, with plain-English reason and evidence record ids
    risk_register.csv       one row per flagged employee or customer: 0-100 score, tier, action
    employees_to_review.csv employees in the review tiers (High + Critical), ranked
    employee_scores.csv     all employees: behaviour features, anomaly score, risk score
    run_summary.json        run statistics per sub-agent
    memory_*.csv            case memory: run log, reviewer decisions log, rule feedback

Case memory (outputs/memory/) remembers earlier runs and reviewer decisions:
flags are labelled New / Repeat / Rising / Returned / Reopened / Held back.
Record outcomes in outputs/memory/decisions.csv; they apply on the next run.

The agent never reads data/ground_truth/. To measure accuracy against the
synthetic answer key, run the separate evaluation step afterwards:
    python -m fraud_agent.evaluation.evaluate
"""
from __future__ import annotations

import argparse
import logging
import subprocess
import sys
import time
from pathlib import Path

from fraud_agent.orchestrator import Orchestrator

ROOT = Path(__file__).resolve().parent


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Fraud Detection Agent (synthetic data, fictional bank)")
    ap.add_argument("--data-dir", help="folder with source tables (default: source_dir in schema_map.yaml)")
    ap.add_argument("--config-dir", help="folder with schema_map.yaml and thresholds.yaml")
    ap.add_argument("--out", default=str(ROOT / "outputs"))
    ap.add_argument("--no-reports", action="store_true", help="skip the Excel/Word/PDF/dashboard build")
    ap.add_argument("--memory-dir", help="case memory folder (default: <out>/memory)")
    ap.add_argument("--no-memory", action="store_true", help="run without case memory (nothing remembered or used)")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO if a.verbose else logging.WARNING, format="%(levelname)s %(message)s")

    if not a.data_dir and not (ROOT / "data" / "synthetic" / "transactions.csv").exists():
        print("Synthetic data not found; generating it (about 45 seconds)...")
        subprocess.run([sys.executable, "-m", "fraud_agent.data_gen.generate"], check=True, cwd=ROOT)

    t0 = time.time()
    orch = Orchestrator(a.config_dir)
    data, report = orch.load(a.data_dir)
    print(f"Loaded {len(data)} tables ({sum(len(v) for v in data.values()):,} rows); "
          f"{len(report.warnings)} schema warning(s).")
    res = orch.run(data)
    mem_cfg = orch.thresholds.get("memory", {})
    if mem_cfg.get("enabled", True) and not a.no_memory:
        from fraud_agent.core.memory import apply_memory
        mem, rep = apply_memory(res, a.out, orch.thresholds, a.memory_dir)
        counts = ", ".join(f"{v} {k.lower()}" for k, v in rep.counts.items()) or "nothing flagged"
        print(f"Case memory: {rep.previous_runs} earlier run(s); {counts}; "
              f"{rep.decisions_imported} new reviewer decision(s) imported ({mem.decisions_path}).")
        for msg in rep.decisions_rejected:
            print(f"  decisions.csv: {msg}")
    out = orch.write(res, a.out)

    print("\nSub-agent results")
    for s in res.summary["agents"]:
        flag = f"  ERRORS: {s['errors']}" if s["errors"] else ""
        skip = f"  skipped: {len(s['skipped'])}" if s["skipped"] else ""
        print(f"  {s['agent_id']:<6} {s['agent']:<30} {s['rules']:>2} rules {s['findings']:>5} findings "
              f"{s['seconds']:>5}s{flag}{skip}")
    reg = res.register
    print(f"\nFlagged entities: {len(reg)}  (findings: {len(res.findings)})")
    if len(reg):
        print(reg.groupby(["entity_type", "tier"]).size().unstack(fill_value=0).to_string())
    print(f"\nEmployees to Review (High + Critical): {len(res.employees_to_review)}")
    cols = ["rank", "employee_id", "role", "branch_id", "risk_score", "tier", "scenarios"]
    if len(res.employees_to_review):
        print(res.employees_to_review[cols].head(30).to_string(index=False))
    print(f"\nOutputs written to {out}  ({time.time() - t0:.0f}s)")
    if not a.no_reports:
        from fraud_agent.reports.build import build_all
        paths = build_all(out, orch.thresholds)
        print(f"Reports (Excel, Word, PDF, dashboard) written to {paths['html'].parent}")
        print("Run `python -m fraud_agent.evaluation.evaluate` to add the Model Validation section.")
    return 1 if any(s["errors"] for s in res.summary["agents"]) else 0


if __name__ == "__main__":
    sys.exit(main())
