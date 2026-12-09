"""Tests for the `study log` command."""

from unittest.mock import patch

import pytest

from agoria.db import get_conn


def _seed_session(study_dir, date, book_slug=None, chapter=None, committed=0, created_at=None):
    nb_path = study_dir / "sessions" / f"{date}-test.ipynb"
    nb_path.write_text('{"nbformat":4,"nbformat_minor":5,"metadata":{},"cells":[]}')
    with get_conn(study_dir) as conn:
        cur = conn.execute(
            "INSERT INTO sessions (date, book_slug, chapter, notebook_path, committed, created_at)"
            " VALUES (?,?,?,?,?,COALESCE(?, datetime('now')))",
            (date, book_slug, chapter, str(nb_path), committed, created_at),
        )
        return cur.lastrowid


class TestStudyLog:
    def test_empty_log_message(self, invoke, study_dir):
        result = invoke(["log"])
        assert result.exit_code == 0
        assert "No sessions" in result.output

    def test_shows_session_date(self, invoke, study_dir, sample_book):
        _seed_session(study_dir, "2026-11-01", "test-book", 1)
        result = invoke(["log"])
        assert result.exit_code == 0
        assert "2026-11-01" in result.output

    def test_shows_book_slug(self, invoke, study_dir, sample_book):
        _seed_session(study_dir, "2026-11-01", "test-book", 1)
        result = invoke(["log"])
        assert "test-book" in result.output

    def test_shows_open_status(self, invoke, study_dir, sample_book):
        _seed_session(study_dir, "2026-11-01", committed=0)
        result = invoke(["log"])
        assert "open" in result.output

    def test_shows_committed_status(self, invoke, study_dir, sample_book):
        _seed_session(study_dir, "2026-11-01", committed=1)
        result = invoke(["log"])
        assert "committed" in result.output

    def test_shows_notebook_filename(self, invoke, study_dir, sample_book):
        _seed_session(study_dir, "2026-11-01")
        result = invoke(["log"])
        assert "2026-11-01-test.ipynb" in result.output

    def test_last_n_limits_output(self, invoke, study_dir, sample_book):
        for i in range(5):
            _seed_session(study_dir, f"2024-01-0{i+1}")
        result = invoke(["log", "--last", "3"])
        # Exactly 3 of the 5 dates should appear; oldest 2 should not
        shown = sum(1 for i in range(5) if f"2024-01-0{i+1}" in result.output)
        assert shown == 3

    def test_most_recent_first(self, invoke, study_dir, sample_book):
        _seed_session(study_dir, "2026-01-01", created_at="2026-01-01 10:00:00")
        _seed_session(study_dir, "2026-12-01", created_at="2026-12-01 10:00:00")
        result = invoke(["log"])
        idx_dec = result.output.index("2026-12-01")
        idx_jan = result.output.index("2026-01-01")
        assert idx_dec < idx_jan  # December appears before January

    def test_shows_attempt_count(self, invoke, study_dir, sample_book, sample_problem):
        session_id = _seed_session(study_dir, "2026-11-01")
        with get_conn(study_dir) as conn:
            conn.execute(
                "INSERT INTO attempts (problem_slug, session_id, rating) VALUES (?,?,?)",
                (sample_problem["slug"], session_id, 3),
            )
            conn.execute(
                "INSERT INTO attempts (problem_slug, session_id, rating) VALUES (?,?,?)",
                (sample_problem["slug"], session_id, 4),
            )
        result = invoke(["log"])
        assert "2" in result.output  # 2 attempts

    def test_no_study_dir_errors(self, runner):
        from agoria.cli import app
        result = runner.invoke(app, ["log"], env={})
        assert result.exit_code != 0
