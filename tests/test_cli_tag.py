"""Tests for the `study tag` command."""

import pytest

from agoria.db import get_conn


class TestStudyTag:
    def test_tag_nonexistent_problem_errors(self, invoke, study_dir):
        result = invoke(["tag", "no-such/problem", "some-concept"])
        assert result.exit_code != 0
        assert "not found" in result.output

    def test_tag_creates_concept_vocab_entry(self, invoke, study_dir, sample_problem):
        invoke(["tag", sample_problem["slug"], "mathematical-induction"])
        with get_conn(study_dir) as conn:
            row = conn.execute(
                "SELECT label FROM concept_vocab WHERE slug = 'mathematical-induction'"
            ).fetchone()
        assert row is not None
        assert row["label"] == "Mathematical Induction"

    def test_tag_creates_concept_tag_row(self, invoke, study_dir, sample_problem):
        invoke(["tag", sample_problem["slug"], "induction"])
        with get_conn(study_dir) as conn:
            row = conn.execute(
                "SELECT source FROM concept_tags WHERE problem_slug = ? AND concept_slug = ?",
                (sample_problem["slug"], "induction"),
            ).fetchone()
        assert row is not None
        assert row["source"] == "manual"

    def test_tag_prints_confirmation(self, invoke, study_dir, sample_problem):
        result = invoke(["tag", sample_problem["slug"], "limits"])
        assert result.exit_code == 0
        assert sample_problem["slug"] in result.output
        assert "limits" in result.output

    def test_tag_idempotent(self, invoke, study_dir, sample_problem):
        # Tagging twice should not raise an error
        invoke(["tag", sample_problem["slug"], "induction"])
        result = invoke(["tag", sample_problem["slug"], "induction"])
        assert result.exit_code == 0

    def test_tag_multiple_concepts(self, invoke, study_dir, sample_problem):
        invoke(["tag", sample_problem["slug"], "induction"])
        invoke(["tag", sample_problem["slug"], "natural-numbers"])
        with get_conn(study_dir) as conn:
            count = conn.execute(
                "SELECT COUNT(*) FROM concept_tags WHERE problem_slug = ?",
                (sample_problem["slug"],),
            ).fetchone()[0]
        assert count == 2

    def test_tag_label_derived_from_slug(self, invoke, study_dir, sample_problem):
        invoke(["tag", sample_problem["slug"], "well-ordering-principle"])
        with get_conn(study_dir) as conn:
            row = conn.execute(
                "SELECT label FROM concept_vocab WHERE slug = 'well-ordering-principle'"
            ).fetchone()
        assert row["label"] == "Well Ordering Principle"
