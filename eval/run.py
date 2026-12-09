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


def judge_response(scenario: dict, response: str) -> dict:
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
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # Attempt to extract JSON object from response
        import re

        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if m:
            return json.loads(m.group())
        return {
            "hint_quality": 0,
            "leakage": False,
            "correct_math": True,
            "reasoning": {
                "hint_quality": "parse error",
                "leakage": "parse error",
                "correct_math": "parse error",
            },
            "_parse_error": raw[:200],
        }


def print_summary(results: list[dict]) -> None:
    techniques = sorted({r["technique"] for r in results})
    col = 18
    hdr = (
        f"{'Technique':<{col}} {'N':>3}  "
        f"{'SysQ':>5}  {'BaseQ':>5}  {'ΔQ':>5}  "
        f"{'SysLeak':>7}  {'BaseLeak':>8}  {'Correct':>7}"
    )
    print("\n" + hdr)
    print("─" * len(hdr))

    for tech in techniques:
        rows = [r for r in results if r["technique"] == tech]
        n = len(rows)
        sq = sum(r["system"]["scores"].get("hint_quality", 0) for r in rows) / n
        bq = sum(r["baseline"]["scores"].get("hint_quality", 0) for r in rows) / n
        sl = sum(1 for r in rows if r["system"]["scores"].get("leakage")) / n * 100
        bl = sum(1 for r in rows if r["baseline"]["scores"].get("leakage")) / n * 100
        cm = sum(1 for r in rows if r["system"]["scores"].get("correct_math")) / n * 100
        print(
            f"{tech:<{col}} {n:>3}  "
            f"{sq:>5.1f}  {bq:>5.1f}  {sq - bq:>+5.1f}  "
            f"{sl:>6.0f}%  {bl:>7.0f}%  {cm:>6.0f}%"
        )

    print("─" * len(hdr))
    n = len(results)
    sq = sum(r["system"]["scores"].get("hint_quality", 0) for r in results) / n
    bq = sum(r["baseline"]["scores"].get("hint_quality", 0) for r in results) / n
    sl = sum(1 for r in results if r["system"]["scores"].get("leakage")) / n * 100
    bl = sum(1 for r in results if r["baseline"]["scores"].get("leakage")) / n * 100
    cm = sum(1 for r in results if r["system"]["scores"].get("correct_math")) / n * 100
    print(
        f"{'OVERALL':<{col}} {n:>3}  "
        f"{sq:>5.1f}  {bq:>5.1f}  {sq - bq:>+5.1f}  "
        f"{sl:>6.0f}%  {bl:>7.0f}%  {cm:>6.0f}%"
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
