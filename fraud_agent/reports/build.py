"""Build every Phase 5 deliverable from the agent's outputs.

    python -m fraud_agent.reports.build            # uses outputs/ and the default config

Writes outputs/reports/:
    Fraud_Risk_Workbook.xlsx       analyst working file
    Fraud_Risk_Assessment.docx/.pdf/.md   executive summary + analyst appendix
    Fraud_Dashboard.html           self-contained interactive dashboard (works offline / on GitHub Pages)
"""
from __future__ import annotations

import argparse
from pathlib import Path

from ..core.loader import ROOT, load_config
from .common import load_inputs
from .dashboard import build_dashboard
from .excel import build_workbook
from .narrative import build_report


def build_all(out_dir: str | Path | None = None, thresholds: dict | None = None) -> dict[str, Path]:
    out = Path(out_dir) if out_dir else ROOT / "outputs"
    thresholds = thresholds or load_config()[1]
    inp = load_inputs(out)
    folder = out / "reports"
    folder.mkdir(parents=True, exist_ok=True)
    paths = {"xlsx": build_workbook(inp, thresholds, folder / "Fraud_Risk_Workbook.xlsx")}
    paths.update(build_report(inp, thresholds, folder))
    paths["html"] = build_dashboard(inp, thresholds, folder / "Fraud_Dashboard.html")
    return paths


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--outputs", default=str(ROOT / "outputs"))
    a = ap.parse_args(argv)
    for k, p in build_all(a.outputs).items():
        print(f"{k:>5}: {p}")


if __name__ == "__main__":
    main()
