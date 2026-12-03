"""Static charts (PNG) for the Word and PDF reports. The dashboard draws its own interactive versions."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from .common import AXIS, GRID, INK, INK2, SERIES, TIER_COLOR, Inputs, scenario_family  # noqa: E402

plt.rcParams.update({"font.family": ["Segoe UI", "DejaVu Sans"], "font.size": 9, "axes.edgecolor": AXIS,
                     "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK, "axes.titlesize": 11,
                     "axes.titleweight": "bold", "axes.titlecolor": INK, "axes.titlelocation": "left"})


def _frame(ax, axis="x"):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.grid(axis=axis, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def entities_by_subagent(inp: Inputs, path: Path) -> Path:
    f = inp.findings.copy()
    f["sub_agent"] = f.scenario_id.map(scenario_family)
    f.loc[f.category == "Linker", "sub_agent"] = "Collusion linker"
    g = f.groupby(["sub_agent", "category"]).entity_id.nunique().reset_index().sort_values("entity_id")
    fig, ax = plt.subplots(figsize=(7, 3.2), dpi=200)
    colors = g.category.map(lambda c: SERIES["External"] if c == "External" else SERIES["Internal"])
    ax.barh(g.sub_agent, g.entity_id, color=colors, height=0.55)
    for y, v in enumerate(g.entity_id):
        ax.text(v, y, f"  {v}", va="center", color=INK, fontsize=8)
    _frame(ax)
    ax.set_xlabel("Distinct employees or customers flagged")
    ax.set_title("Who each sub-agent flagged")
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=SERIES["Internal"], label="Internal (employees)"),
                       Patch(color=SERIES["External"], label="External (customers)")],
              frameon=False, loc="lower right", fontsize=8)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def review_list(inp: Inputs, path: Path) -> Path:
    r = inp.review.sort_values("risk_score")
    fig, ax = plt.subplots(figsize=(7, max(2.5, 0.24 * len(r) + 0.9)), dpi=200)
    labels = r.employee_id + "  " + r.role.str.replace("Operations Specialist", "Ops Specialist")
    ax.barh(labels, r.risk_score, color=r.tier.map(TIER_COLOR), height=0.6)
    for y, (v, t) in enumerate(zip(r.risk_score, r.tier)):
        ax.text(v, y, f"  {v:.0f} {t}", va="center", color=INK, fontsize=7)
    ax.axvline(85, color=AXIS, linewidth=0.8)
    ax.axvline(65, color=AXIS, linewidth=0.8)
    ax.text(85, len(r) - 0.3, " Critical 85+", color=INK2, fontsize=7, va="bottom")
    ax.text(65, len(r) - 0.3, " High 65+", color=INK2, fontsize=7, va="bottom")
    ax.set_xlim(0, 112)
    _frame(ax)
    ax.tick_params(axis="y", labelsize=7)
    ax.set_xlabel("Risk score (0-100)")
    ax.set_title("Employees to Review, ranked by risk score")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def validation_recall(inp: Inputs, path: Path) -> Path | None:
    if not inp.validation:
        return None
    allv = inp.validation["by_scenario"].dropna(subset=["record_recall"])
    v = allv[(allv.record_recall < 1) | (allv.precision.fillna(1) < 1)].sort_values("scenario_id", ascending=False)
    if v.empty:
        return None
    perfect = len(allv) - len(v)
    fig, ax = plt.subplots(figsize=(7, 0.42 * len(v) + 1.5), dpi=200)
    y = list(range(len(v)))
    ax.scatter(v.record_recall * 100, y, s=40, color=SERIES["Internal"], label="Recall (planted records found)",
               zorder=3, edgecolors="white", linewidths=1.5)
    ax.scatter(v.precision * 100, y, s=40, color=SERIES["External"], marker="D",
               label="Precision (findings that were planted fraud)", zorder=3, edgecolors="white", linewidths=1.5)
    for yi, (rc, pr) in enumerate(zip(v.record_recall, v.precision)):
        ax.text(rc * 100 - 0.4, yi + 0.18, f"{rc:.0%}", ha="right", fontsize=7, color=INK2)
    ax.set_yticks(y, v.scenario_id + "  " + v.scenario_name, fontsize=8)
    ax.set_ylim(-0.6, len(v) - 0.4)
    ax.set_xlim(80, 101)
    _frame(ax)
    ax.set_xlabel("% on the synthetic answer key")
    ax.set_title(f"Scenarios below 100% (the other {perfect} scored 100% on both)")
    fig.legend(frameon=False, fontsize=7.5, loc="lower center", ncol=2, bbox_to_anchor=(0.5, 0))
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(path)
    plt.close(fig)
    return path


def build_charts(inp: Inputs, folder: Path) -> dict[str, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    out = {"subagents": entities_by_subagent(inp, folder / "chart_subagents.png")}
    if len(inp.review):
        out["review"] = review_list(inp, folder / "chart_review.png")
    v = validation_recall(inp, folder / "chart_validation.png")
    if v:
        out["validation"] = v
    return out
