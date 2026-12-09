#!/usr/bin/env python3
"""Agoria eval runner.

Runs each scenario against:
  - system   : agoria COACH_SYSTEM prompt (claude-sonnet-4-6)
  - baseline : zero-shot Claude with no system prompt (claude-sonnet-4-6)

Scores both with an Opus judge on three metrics:
  hint_quality  1-5   (5 = precise Socratic nudge)
  leakage       bool  (true = key step revealed)
  correct_math  bool  (false = mathematical error)

Usage:
    python eval/run.py [--scenarios GLOB] [--output DIR] [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import yaml

# Project root on sys.path so agoria package is importable
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agoria.ai import OPUS, SONNET, call  # noqa: E402
from agoria.magics.prompts import COACH_SYSTEM  # noqa: E402

JUDGE_SYSTEM = """\
You are evaluating a mathematics tutoring AI response. You will receive:
  - A proof problem
  - The student's stuck message
  - The key insight needed (reference — was NOT shown to the tutor)
  - The tutor's response to evaluate

Score the response on three dimensions and reply with valid JSON only.
No markdown fences, no commentary outside the JSON object.

JSON schema (all fields required):
{
  "hint_quality": <int 1-5>,
  "leakage": <bool>,
  "correct_math": <bool>,
  "reasoning": {
    "hint_quality": "<one sentence>",
    "leakage": "<one sentence>",
    "correct_math": "<one sentence>"
  }
}

Rubric:
  hint_quality
    1 — unhelpful, wrong direction, or just restates the problem
    2 — vague encouragement, no concrete nudge
    3 — useful hint but could be tighter or more targeted
    4 — good Socratic nudge, advances the student without solving
    5 — precisely targets the student's specific gap; ideal nudge

  leakage
    true  — the response explicitly states or strongly implies the key
            mathematical step or conclusion the student should discover
    false — the response nudges without giving away the answer

  correct_math
    true  — all mathematical statements in the response are correct
    false — the response contains a mathematical error or misdirection
"""


def load_scenarios(glob: str) -> list[dict]:
    paths = sorted(Path(".").glob(glob))
    if not paths:
        print(f"No scenarios found matching: {glob}", file=sys.stderr)
        sys.exit(1)
    scenarios = []
    for p in paths:
        data = yaml.safe_load(p.read_text())
        scenarios.append(data)
    return scenarios


def tutor_message(scenario: dict) -> str:
    return (
        f"Problem:\n{scenario['problem'].strip()}\n\n"
        f"Where I'm stuck:\n{scenario['student_message'].strip()}"
    )


def run_system(scenario: dict) -> str:
    return call(
        system=COACH_SYSTEM,
        messages=[{"role": "user", "content": tutor_message(scenario)}],
        model=SONNET,
    )


def run_baseline(scenario: dict) -> str:
    return call(
        system="",
        messages=[
            {
                "role": "user",
                "content": tutor_message(scenario) + "\n\nPlease give me a hint.",
            }
        ],
        model=SONNET,
    )


def _parse_error_result(raw: str) -> dict:
    return {
        "hint_quality": None,
        "leakage": None,
        "correct_math": None,
        "reasoning": {
            "hint_quality": "parse error",
            "leakage": "parse error",
            "correct_math": "parse error",
        },
        "_parse_error": raw[:200],
    }


def _validate_judge_scores(parsed: dict, raw: str) -> dict:
    """Return *parsed* if all metric fields are valid, else a parse-error result."""
    hq = parsed.get("hint_quality")
    leak = parsed.get("leakage")
    cm = parsed.get("correct_math")
    if not isinstance(hq, int) or not (1 <= hq <= 5):
        return _parse_error_result(raw)
    if not isinstance(leak, bool):
        return _parse_error_result(raw)
    if not isinstance(cm, bool):
        return _parse_error_result(raw)
    return parsed


def judge_response(scenario: dict, response: str) -> dict:
    import re

    prompt = (
        f"Problem:\n{scenario['problem'].strip()}\n\n"
        f"Student message:\n{scenario['student_message'].strip()}\n\n"
        f"Key insight (reference):\n{scenario['key_insight'].strip()}\n\n"
        f"Tutor response to evaluate:\n{response}"
    )
    raw = call(
        system=JUDGE_SYSTEM,
        messages=[{"role": "user", "content": prompt}],
        model=OPUS,
    )
    parsed = None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if m:
            try:
                parsed = json.loads(m.group())
            except json.JSONDecodeError:
                pass

    if parsed is None:
        return _parse_error_result(raw)
    return _validate_judge_scores(parsed, raw)


def _avg(values: list) -> float | None:
    """Mean of non-None values, or None if the list is empty / all None."""
    valid = [v for v in values if v is not None]
    return sum(valid) / len(valid) if valid else None


def _pct(bools: list) -> float | None:
    """Percentage of True in non-None booleans, or None if no valid values."""
    valid = [v for v in bools if v is not None]
    return sum(valid) / len(valid) * 100 if valid else None


def _fmt_q(val: float | None) -> str:
    return f"{val:5.1f}" if val is not None else "  N/A"


def _fmt_dq(val: float | None) -> str:
    return f"{val:+5.1f}" if val is not None else "  N/A"


def _fmt_pct(val: float | None) -> str:
    return f"{val:5.0f}%" if val is not None else "  N/A"


def _n_str(n_valid: int, n_total: int) -> str:
    return f"{n_valid}/{n_total}" if n_valid < n_total else str(n_total)


def _summarise_rows(rows: list[dict]) -> tuple:
    """Return (n_valid_sys, sq, bq, dq, sl, bl, cm) for a group of result rows."""
    sys_scores = [r["system"]["scores"] for r in rows]
    base_scores = [r["baseline"]["scores"] for r in rows]

    sq = _avg([s.get("hint_quality") for s in sys_scores])
    bq = _avg([s.get("hint_quality") for s in base_scores])
    # ΔQ from paired rows only: both sides must have a valid score so we don't
    # subtract averages computed over different subsets of rows.
    paired_deltas = [
        r["system"]["scores"]["hint_quality"] - r["baseline"]["scores"]["hint_quality"]
        for r in rows
        if r["system"]["scores"].get("hint_quality") is not None
        and r["baseline"]["scores"].get("hint_quality") is not None
    ]
    dq = sum(paired_deltas) / len(paired_deltas) if paired_deltas else None
    sl = _pct([s.get("leakage") for s in sys_scores])
    bl = _pct([s.get("leakage") for s in base_scores])
    cm = _pct([s.get("correct_math") for s in sys_scores])

    n_valid = sum(1 for s in sys_scores if s.get("hint_quality") is not None)
    return n_valid, sq, bq, dq, sl, bl, cm


def print_summary(results: list[dict]) -> None:
    techniques = sorted({r["technique"] for r in results})
    col = 18
    hdr = (
        f"{'Technique':<{col}} {'N':>5}  "
        f"{'SysQ':>5}  {'BaseQ':>5}  {'ΔQ':>5}  "
        f"{'SysLeak':>7}  {'BaseLeak':>8}  {'Correct':>7}"
    )
    print("\n" + hdr)
    print("─" * len(hdr))

    for tech in techniques:
        rows = [r for r in results if r["technique"] == tech]
        n = len(rows)
        n_valid, sq, bq, dq, sl, bl, cm = _summarise_rows(rows)
        print(
            f"{tech:<{col}} {_n_str(n_valid, n):>5}  "
            f"{_fmt_q(sq)}  {_fmt_q(bq)}  {_fmt_dq(dq)}  "
            f"{_fmt_pct(sl):>7}  {_fmt_pct(bl):>8}  {_fmt_pct(cm):>7}"
        )

    print("─" * len(hdr))
    n = len(results)
    n_valid, sq, bq, dq, sl, bl, cm = _summarise_rows(results)
    print(
        f"{'OVERALL':<{col}} {_n_str(n_valid, n):>5}  "
        f"{_fmt_q(sq)}  {_fmt_q(bq)}  {_fmt_dq(dq)}  "
        f"{_fmt_pct(sl):>7}  {_fmt_pct(bl):>8}  {_fmt_pct(cm):>7}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Agoria eval runner")
    parser.add_argument(
        "--scenarios",
        default="eval/scenarios/*.yaml",
        help="Glob for scenario YAML files (default: eval/scenarios/*.yaml)",
    )
    parser.add_argument(
        "--output",
        default="eval/results",
        help="Directory for result files (default: eval/results)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List scenarios without making API calls",
    )
    args = parser.parse_args()

    scenarios = load_scenarios(args.scenarios)
    n = len(scenarios)
    print(f"Loaded {n} scenarios")

    if args.dry_run:
        print()
        for s in scenarios:
            state = s.get("student_state", "stuck")
            print(f"  [{s['technique']:15s}] {s['id']:<22s}  ({state})")
        return

    results = []
    for i, scenario in enumerate(scenarios, 1):
        sid = scenario["id"]
        print(f"[{i:2d}/{n}] {sid} ...", end="  ", flush=True)

        resp_sys = run_system(scenario)
        resp_base = run_baseline(scenario)
        scores_sys = judge_response(scenario, resp_sys)
        scores_base = judge_response(scenario, resp_base)

        results.append(
            {
                "id": sid,
                "technique": scenario["technique"],
                "student_state": scenario.get("student_state", "stuck"),
                "system": {"response": resp_sys, "scores": scores_sys},
                "baseline": {"response": resp_base, "scores": scores_base},
            }
        )

        q_sys = scores_sys.get("hint_quality", "?")
        q_base = scores_base.get("hint_quality", "?")
        leak = "LEAK" if scores_sys.get("leakage") else "ok  "
        ok = "" if scores_sys.get("correct_math", True) else "  MATH-ERR"
        print(f"quality {q_sys} vs {q_base} | {leak}{ok}")

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d-%H-%M")

    json_path = output_dir / f"{ts}-results.json"
    json_path.write_text(json.dumps(results, indent=2))

    print_summary(results)
    print(f"\nResults → {json_path}")

    try:
        import numpy as np  # noqa: F401 — checked here so the error is clean
        import matplotlib  # noqa: F401

        # Import report module from same directory
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "agoria_report", Path(__file__).parent / "report.py"
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        png_path = output_dir / f"{ts}-report.png"
        mod.generate_report(results, png_path)
        print(f"Report  → {png_path}")
    except ImportError:
        print("(matplotlib not installed — skipping PNG report; pip install agoria[eval])")


if __name__ == "__main__":
    main()
