"""Draw docs/img/decision_tree.png: how the Fraud Detection Agent was built (phase -> decision -> chosen / not chosen).

    python docs/img/make_decision_tree.py
"""
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

PHASES = [
    ("1. Discovery\n& scoping", [
        ("D1  What data?", "Synthetic fictional bank\n(Ontario, 500 staff, ~10k customers)", "Real or anonymised\nbank data"),
        ("D2  How much first?", "Wave 1: 6 sub-agents + linker,\nWave 2 as plug-ins", "All 10 sub-agents\nat once"),
        ("D3  Which standards?", "OSFI E-21 / B-13 / E-23, FINTRAC,\nThree Lines, COSO, ACFE", "Generic fraud\nbest practice"),
    ]),
    ("2. Design", [
        ("D4  How to structure it?", "Specialist sub-agents + collusion\nlinker, run by an orchestrator", "One monolithic\nmodel"),
        ("D5  How to detect?", "Explainable rules (70%) +\nIsolation Forest anomaly (30%)", "Black-box ML,\nor rules only"),
        ("D6  How to rank and act?", "0-100 score, 4 tiers, an action per tier;\nreview list = High + Critical", "Fraud / not-fraud\nverdict"),
        ("D7  How to reuse on other data?", "YAML schema map + thresholds;\nmissing tables skipped", "Hard-coded\ncolumns"),
    ]),
    ("3. Build &\nvalidation", [
        ("D8  How to measure accuracy?", "Separate evaluation step; the agent\ncannot read the answer key", "Score inside\nthe same run"),
        ("D9  How to show people?", "IDs and role only;\nnames never carried", "Names in\nreports"),
    ]),
    ("4. Delivery &\nshowcase", [
        ("D10  What outputs?", "Excel + Word/PDF +\noffline HTML dashboard", "BI platform\n(Power BI, Tableau)"),
        ("D11  How to showcase?", "Public GitHub repo + Pages +\nsharmila-adhya.com", "Private demo\nonly"),
    ]),
    ("5. Operations", [
        ("D12  How to learn from reviews?", "Case memory: run history + reviewer\ndecisions; people retune rules", "Automatic\nretraining"),
    ]),
]

INK, MUTED, RULE = "#0B1B33", "#516073", "#C2CCD6"
ROOT_BG, PHASE_BG, Q_BG = "#0B1B33", "#1F3A5F", "#EEF2F6"
YES_BG, YES_EDGE, NO_BG = "#D8F0EA", "#00796B", "#F4F4F4"


def box(ax, x, y, w, h, text, bg, edge, color=INK, size=10, weight="normal", dashed=False):
    ax.add_patch(FancyBboxPatch((x, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=bg, ec=edge, lw=1.2, ls="--" if dashed else "-"))
    ax.text(x + w / 2, y, text, ha="center", va="center", fontsize=size, color=color, weight=weight, linespacing=1.25)


def link(ax, x1, y1, x2, y2, color=RULE, xm=None):
    xm = (x1 + x2) / 2 if xm is None else xm
    ax.plot([x1, xm, xm, x2], [y1, y1, y2, y2], color=color, lw=1.3, solid_capstyle="round", zorder=0)


def main(out: Path):
    rows = sum(len(d) for _, d in PHASES)
    row_h, gap = 1.55, 0.55
    height = rows * row_h + gap * (len(PHASES) - 1)
    fig, ax = plt.subplots(figsize=(15, height * 0.62 + 1.6))
    ax.set_xlim(0, 21.4)
    ax.set_ylim(-0.6, height + 1.6)
    ax.axis("off")
    X = dict(root=0.1, phase=3.5, q=6.8, yes=13.6, no=13.6)
    W = dict(root=2.9, phase=2.7, q=5.9, yes=7.6, no=7.6)

    y = height
    phase_ys = []
    for phase, decisions in PHASES:
        q_ys = []
        for q, yes, no in decisions:
            yc = y - row_h / 2
            q_ys.append(yc)
            box(ax, X["q"], yc, W["q"], 0.72, q, Q_BG, RULE, size=10.5, weight="bold")
            box(ax, X["yes"], yc + 0.30, W["yes"], 0.78, "Chosen: " + yes, YES_BG, YES_EDGE, size=9.5)
            box(ax, X["no"], yc - 0.47, W["no"], 0.46, "Not chosen: " + no.replace("\n", " "), NO_BG, RULE,
                color=MUTED, size=8.5, dashed=True)
            elbow = X["q"] + W["q"] + 0.35
            link(ax, X["q"] + W["q"], yc, X["no"], yc - 0.47, xm=elbow)
            link(ax, X["q"] + W["q"], yc, X["yes"], yc + 0.30, YES_EDGE, xm=elbow)
            y -= row_h
        py = sum(q_ys) / len(q_ys)
        phase_ys.append(py)
        box(ax, X["phase"], py, W["phase"], 0.95, phase, PHASE_BG, PHASE_BG, color="white", size=10.5, weight="bold")
        for qy in q_ys:
            link(ax, X["phase"] + W["phase"], py, X["q"], qy)
        y -= gap
    ry = sum(phase_ys) / len(phase_ys)
    box(ax, X["root"], ry, W["root"], 1.5, "Fraud Detection\nAgent for a\nCanadian bank", ROOT_BG, ROOT_BG,
        color="white", size=11.5, weight="bold")
    for py in phase_ys:
        link(ax, X["root"] + W["root"], ry, X["phase"], py)
    ax.text(0.1, height + 1.2, "How the Fraud Detection Agent was built: decision tree", fontsize=16, weight="bold", color=INK)
    ax.text(0.1, height + 0.15, "Project phase  >  decision  >  option chosen (green) and main alternative not chosen (grey, dashed).\n"
            "The rationale for each decision is in docs/08_Design_Decisions_and_Guardrails.md.", fontsize=10, color=MUTED)
    fig.savefig(out, dpi=150, bbox_inches="tight", facecolor="white")
    print(out)


if __name__ == "__main__":
    main(Path(__file__).with_name("decision_tree.png"))
