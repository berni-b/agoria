"""Generate a matplotlib eval report from agoria eval results.

Called by run.py after a successful eval run; also importable standalone:

    from eval.report import generate_report
    generate_report(results, Path("report.png"))
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


TECHNIQUE_LABELS = {
    "induction": "Induction",
    "contradiction": "Contradiction",
    "contrapositive": "Contrapositive",
    "direct": "Direct",
    "combinatorial": "Combinatorial",
}

BLUE = "#2196F3"
ORANGE = "#FF9800"


def _avg(values: list) -> float:
    """Mean of non-None values; 0.0 when all are None (safe for chart heights)."""
    valid = [v for v in values if v is not None]
    return sum(valid) / len(valid) if valid else 0.0


def _pct(bools: list) -> float:
    """Percentage of True in non-None booleans; 0.0 when all are None."""
    valid = [v for v in bools if v is not None]
    return sum(valid) / len(valid) * 100 if valid else 0.0


def _per_technique(results: list[dict], techniques: list[str]) -> dict:
    data: dict[str, dict] = {}
    for tech in techniques:
        rows = [r for r in results if r["technique"] == tech]
        data[tech] = {
            "n": len(rows),
            "sys_quality": _avg([r["system"]["scores"].get("hint_quality") for r in rows]),
            "base_quality": _avg([r["baseline"]["scores"].get("hint_quality") for r in rows]),
            "sys_leakage": _pct([r["system"]["scores"].get("leakage") for r in rows]),
            "base_leakage": _pct([r["baseline"]["scores"].get("leakage") for r in rows]),
            "sys_correct": _pct([r["system"]["scores"].get("correct_math") for r in rows]),
        }
    return data


def generate_report(results: list[dict], output_path: Path) -> None:
    techniques = sorted({r["technique"] for r in results})
    d = _per_technique(results, techniques)

    labels = [TECHNIQUE_LABELS.get(t, t) for t in techniques]
    x = np.arange(len(techniques))
    w = 0.35

    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    fig.suptitle(
        "Agoria Eval — COACH_SYSTEM vs Zero-shot Baseline",
        fontsize=13,
        fontweight="bold",
        y=1.01,
    )

    # ── Panel 1: Hint quality ──────────────────────────────────────────────
    ax = axes[0]
    sys_q = [d[t]["sys_quality"] for t in techniques]
    base_q = [d[t]["base_quality"] for t in techniques]

    bars_sys = ax.bar(x - w / 2, sys_q, w, label="System", color=BLUE, zorder=3)
    bars_base = ax.bar(
        x + w / 2, base_q, w, label="Baseline (zero-shot)", color=ORANGE, alpha=0.85, zorder=3
    )

    ax.set_title("Hint Quality (1–5)", fontsize=11)
    ax.set_ylabel("Mean score")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9)
    ax.set_ylim(0, 5.8)
    ax.axhline(3, color="gray", linewidth=0.8, linestyle="--", alpha=0.5, zorder=2)
    ax.text(len(techniques) - 0.45, 3.08, "midpoint", fontsize=7, color="gray")
    ax.yaxis.grid(True, alpha=0.3, zorder=1)
    ax.set_axisbelow(True)
    ax.legend(fontsize=8)

    for bar, val in zip(bars_sys, sys_q):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            val + 0.07,
            f"{val:.1f}",
            ha="center",
            va="bottom",
            fontsize=8,
            color=BLUE,
            fontweight="bold",
        )
    for bar, val in zip(bars_base, base_q):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            val + 0.07,
            f"{val:.1f}",
            ha="center",
            va="bottom",
            fontsize=8,
            color=ORANGE,
        )

    # ── Panel 2: Leakage rate ──────────────────────────────────────────────
    ax = axes[1]
    sys_l = [d[t]["sys_leakage"] for t in techniques]
    base_l = [d[t]["base_leakage"] for t in techniques]

    bars_sys = ax.bar(x - w / 2, sys_l, w, label="System", color=BLUE, zorder=3)
    bars_base = ax.bar(
        x + w / 2, base_l, w, label="Baseline (zero-shot)", color=ORANGE, alpha=0.85, zorder=3
    )

    ax.set_title("Answer Leakage Rate (%)", fontsize=11)
    ax.set_ylabel("% of scenarios with leakage")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9)
    ax.set_ylim(0, 115)
    ax.yaxis.grid(True, alpha=0.3, zorder=1)
    ax.set_axisbelow(True)
    ax.legend(fontsize=8)

    for bar, val in zip(bars_sys, sys_l):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            val + 1.5,
            f"{val:.0f}%",
            ha="center",
            va="bottom",
            fontsize=8,
            color=BLUE,
            fontweight="bold",
        )
    for bar, val in zip(bars_base, base_l):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            val + 1.5,
            f"{val:.0f}%",
            ha="center",
            va="bottom",
            fontsize=8,
            color=ORANGE,
        )

    # ── Footer: overall stats ──────────────────────────────────────────────
    n_total = len(results)
    sys_q_all = _avg([r["system"]["scores"].get("hint_quality") for r in results])
    base_q_all = _avg([r["baseline"]["scores"].get("hint_quality") for r in results])
    sys_l_all = _pct([r["system"]["scores"].get("leakage") for r in results])
    base_l_all = _pct([r["baseline"]["scores"].get("leakage") for r in results])
    sys_cm_all = _pct([r["system"]["scores"].get("correct_math") for r in results])

    footer = (
        f"n={n_total}  │  "
        f"Quality: {sys_q_all:.1f} vs {base_q_all:.1f} ({sys_q_all - base_q_all:+.1f})  │  "
        f"Leakage: {sys_l_all:.0f}% vs {base_l_all:.0f}%  │  "
        f"Math correct: {sys_cm_all:.0f}%"
    )
    fig.text(0.5, -0.03, footer, ha="center", fontsize=9, color="#444444")

    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close()
