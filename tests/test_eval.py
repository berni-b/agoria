"""Tests for eval/run.py – judge_response and print_summary behaviour.

All tests are deterministic: the agoria.ai.call function is mocked so no
API calls are made.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

# Stub out heavy dependencies so eval/run.py can be imported without API
# credentials or a working Anthropic install. We track what was already in
# sys.modules and clean up afterwards so the stubs don't bleed into other test
# modules (e.g. test_magics.py relies on the real agoria.magics).
_STUBS = ("anthropic", "agoria.ai", "agoria.magics", "agoria.magics.prompts")
_pre_import = set(sys.modules.keys())
for _mod in _STUBS:
    sys.modules.setdefault(_mod, MagicMock())

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))
import run as eval_run  # noqa: E402

for _mod in _STUBS:
    if _mod not in _pre_import:
        sys.modules.pop(_mod, None)

# ---------------------------------------------------------------------------
# Shared fixtures / helpers
# ---------------------------------------------------------------------------

SCENARIO = {
    "problem": "Prove that x > 0 for all positive reals.",
    "student_message": "I do not know how to start.",
    "key_insight": "Use the definition of a positive real number.",
}

VALID_JSON = (
    '{"hint_quality": 4, "leakage": false, "correct_math": true,'
    ' "reasoning": {"hint_quality": "good nudge", "leakage": "no leak",'
    ' "correct_math": "all correct"}}'
)


def judge(raw: str) -> dict:
    """Call judge_response with a mocked call() returning *raw*."""
    with patch.object(eval_run, "call", return_value=raw):
        return eval_run.judge_response(SCENARIO, "Some tutor response")


# ---------------------------------------------------------------------------
# judge_response – valid input (regression, should pass before and after fix)
# ---------------------------------------------------------------------------


class TestJudgeResponseValid:
    def test_valid_json_returns_parsed_dict(self):
        result = judge(VALID_JSON)
        assert result["hint_quality"] == 4
        assert result["leakage"] is False
        assert result["correct_math"] is True
        assert "_parse_error" not in result

    def test_json_wrapped_in_prose_is_extracted(self):
        wrapped = f"Sure, here is my evaluation:\n{VALID_JSON}\nLet me know."
        result = judge(wrapped)
        assert result["hint_quality"] == 4
        assert "_parse_error" not in result


# ---------------------------------------------------------------------------
# judge_response – parse errors must yield None scores, not fabricated values
# ---------------------------------------------------------------------------


class TestJudgeResponseParseError:
    def test_garbage_response_yields_none_for_all_metrics(self):
        """The three metric fields must be None, not 0 / False / True."""
        result = judge("This is completely unparseable garbage!!!")
        assert result["hint_quality"] is None, (
            f"expected None, got {result['hint_quality']!r} "
            "(hint_quality: 0 is a fabricated default)"
        )
        assert result["leakage"] is None, (
            f"expected None, got {result['leakage']!r} "
            "(leakage: False silently hides potential leakage)"
        )
        assert result["correct_math"] is None, (
            f"expected None, got {result['correct_math']!r} "
            "(correct_math: True silently marks unknown maths as correct)"
        )

    def test_parse_error_key_present(self):
        result = judge("not json")
        assert "_parse_error" in result

    def test_parse_error_includes_raw_snippet(self):
        raw = "BAD " * 60  # 240 chars; snippet capped at 200
        result = judge(raw)
        assert result["_parse_error"] == raw[:200]

    def test_empty_response_yields_none_metrics(self):
        result = judge("")
        assert result["hint_quality"] is None
        assert result["leakage"] is None
        assert result["correct_math"] is None


# ---------------------------------------------------------------------------
# judge_response – field validation (types and ranges)
# ---------------------------------------------------------------------------


class TestJudgeResponseValidation:
    def test_hint_quality_above_range_yields_none(self):
        """hint_quality must be an integer 1-5; 10 is out of range."""
        bad = '{"hint_quality": 10, "leakage": false, "correct_math": true, "reasoning": {}}'
        result = judge(bad)
        assert result["hint_quality"] is None, (
            f"expected None, got {result['hint_quality']!r} (10 is outside the valid 1-5 range)"
        )
        assert "_parse_error" in result

    def test_hint_quality_below_range_yields_none(self):
        bad = '{"hint_quality": 0, "leakage": false, "correct_math": true, "reasoning": {}}'
        result = judge(bad)
        assert result["hint_quality"] is None

    def test_hint_quality_wrong_type_yields_none(self):
        bad = '{"hint_quality": "great", "leakage": false, "correct_math": true, "reasoning": {}}'
        result = judge(bad)
        assert result["hint_quality"] is None, (
            f'expected None, got {result["hint_quality"]!r} ("great" is not an integer)'
        )

    def test_leakage_wrong_type_yields_none(self):
        bad = '{"hint_quality": 3, "leakage": "yes", "correct_math": true, "reasoning": {}}'
        result = judge(bad)
        assert result["leakage"] is None, (
            f'expected None, got {result["leakage"]!r} ("yes" is not a boolean)'
        )

    def test_correct_math_wrong_type_yields_none(self):
        bad = '{"hint_quality": 3, "leakage": false, "correct_math": 1, "reasoning": {}}'
        result = judge(bad)
        assert result["correct_math"] is None, (
            f"expected None, got {result['correct_math']!r} (1 is not a boolean)"
        )

    def test_fully_valid_values_pass_validation(self):
        for hq in range(1, 6):
            raw = (
                f'{{"hint_quality": {hq}, "leakage": false, "correct_math": true,'
                f' "reasoning": {{}}}}'
            )
            result = judge(raw)
            assert result["hint_quality"] == hq
            assert "_parse_error" not in result


# ---------------------------------------------------------------------------
# print_summary – aggregation must exclude None / parse-error scores
# ---------------------------------------------------------------------------


def _make_result(technique: str, sys_scores: dict, base_scores: dict) -> dict:
    return {
        "technique": technique,
        "system": {"scores": sys_scores},
        "baseline": {"scores": base_scores},
    }


GOOD_SCORES = {"hint_quality": 4, "leakage": False, "correct_math": True}
BAD_SCORES = {"hint_quality": None, "leakage": None, "correct_math": None, "_parse_error": "oops"}


class TestPrintSummaryExclusion:
    def test_all_valid_scores_averaged(self, capsys):
        results = [
            _make_result(
                "A", {"hint_quality": 4, "leakage": False, "correct_math": True}, GOOD_SCORES
            ),
            _make_result(
                "A", {"hint_quality": 2, "leakage": False, "correct_math": True}, GOOD_SCORES
            ),
        ]
        eval_run.print_summary(results)
        out = capsys.readouterr().out
        # sys avg = (4+2)/2 = 3.0
        assert "3.0" in out

    def test_parse_error_excluded_from_average(self, capsys):
        """With one valid (hq=4) and one parse-error row, sys avg must be 4.0, not 2.0."""
        results = [
            _make_result("A", GOOD_SCORES, GOOD_SCORES),
            _make_result("A", BAD_SCORES, GOOD_SCORES),
        ]
        eval_run.print_summary(results)
        out = capsys.readouterr().out
        # 4.0 is the correct average; 2.0 would mean the parse error contributed a 0
        assert "4.0" in out, "parse-error row must be excluded from hint_quality average"
        assert "2.0" not in out, "2.0 would indicate the fabricated 0 was included in the average"

    def test_all_parse_errors_shows_na(self, capsys):
        results = [
            _make_result("A", BAD_SCORES, GOOD_SCORES),
        ]
        eval_run.print_summary(results)
        out = capsys.readouterr().out
        assert "N/A" in out, "must display N/A when no valid scores exist for a metric"

    def test_valid_and_total_count_shown(self, capsys):
        """When some rows are excluded, the output must show valid vs total counts."""
        results = [
            _make_result("A", GOOD_SCORES, GOOD_SCORES),
            _make_result("A", BAD_SCORES, GOOD_SCORES),
        ]
        eval_run.print_summary(results)
        out = capsys.readouterr().out
        # Expect something like "1/2" to indicate 1 valid out of 2 rows
        assert "1/2" in out, (
            "output must clearly show how many rows were excluded from aggregation"
        )

    def test_no_exclusions_shows_plain_count(self, capsys):
        results = [
            _make_result("A", GOOD_SCORES, GOOD_SCORES),
            _make_result("A", GOOD_SCORES, GOOD_SCORES),
        ]
        eval_run.print_summary(results)
        out = capsys.readouterr().out
        # When nothing is excluded the N column should just be "2", not "2/2"
        assert "2/2" not in out

    def test_delta_uses_paired_rows_only(self, capsys):
        """ΔQ must only use rows where both sides have a valid hint_quality score.

        Row 1: sys=4 valid, base=None → unpaired, excluded from ΔQ
        Row 2: sys=None, base=2 valid → unpaired, excluded from ΔQ
        Row 3: sys=5, base=3 → paired, delta = +2.0

        Incorrect behaviour (unpaired): sq=avg(4,5)=4.5, bq=avg(2,3)=2.5, ΔQ=+2.0
        — coincidentally the same here, so use a case where they differ:

        Row 1: sys=4, base=None  → sq contributes 4, bq excluded
        Row 2: sys=None, base=2  → bq contributes 2, sq excluded
        Row 3: sys=3, base=3     → paired, delta = 0

        Unpaired result: sq=avg(4,3)=3.5, bq=avg(2,3)=2.5, ΔQ=+1.0 (wrong)
        Paired result: only row 3, ΔQ=0.0 (correct)
        """
        sys_bad = {**BAD_SCORES}
        base_bad = {**BAD_SCORES}
        results = [
            _make_result(
                "A", {"hint_quality": 4, "leakage": False, "correct_math": True}, base_bad
            ),
            _make_result(
                "A", sys_bad, {"hint_quality": 2, "leakage": False, "correct_math": True}
            ),
            _make_result(
                "A",
                {"hint_quality": 3, "leakage": False, "correct_math": True},
                {"hint_quality": 3, "leakage": False, "correct_math": True},
            ),
        ]
        eval_run.print_summary(results)
        out = capsys.readouterr().out
        assert "+0.0" in out, "ΔQ must be 0.0 (paired row 3 only), not +1.0 (unpaired)"
        assert "+1.0" not in out


# ---------------------------------------------------------------------------
# report._per_technique – must not crash when hint_quality is None
# ---------------------------------------------------------------------------


class TestReportPerTechnique:
    def test_none_scores_do_not_crash(self):
        """_per_technique must handle None metric values without raising TypeError."""
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

        # Mock matplotlib/numpy so report.py is importable without the optional deps
        _report_stubs = ("matplotlib", "matplotlib.pyplot", "numpy")
        _before = set(sys.modules.keys())
        for _mod in _report_stubs:
            sys.modules.setdefault(_mod, MagicMock())

        import report as eval_report

        for _mod in _report_stubs:
            if _mod not in _before:
                sys.modules.pop(_mod, None)

        results = [
            _make_result("direct", BAD_SCORES, GOOD_SCORES),
            _make_result("direct", GOOD_SCORES, BAD_SCORES),
        ]
        # Must not raise TypeError
        data = eval_report._per_technique(results, ["direct"])
        assert data["direct"]["sys_quality"] == 4.0  # only the GOOD_SCORES row
        assert data["direct"]["base_quality"] == 4.0  # only the GOOD_SCORES row
