"""Tests for the `study open` command."""

from pathlib import Path
from unittest.mock import patch

import pytest

from agoria.db import get_conn


class TestStudyOpen:
    def test_open_no_args_generates_notebook(self, invoke, study_dir):
        with patch("subprocess.run"):
            result = invoke(["open", "--no-warmup"])
        assert result.exit_code == 0
        notebooks = list((study_dir / "sessions").glob("*.ipynb"))
        assert len(notebooks) == 1

    def test_open_records_session_in_db(self, invoke, study_dir):
        with patch("subprocess.run"):
            invoke(["open", "--no-warmup"])
        with get_conn(study_dir) as conn:
            count = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        assert count == 1

    def test_open_with_valid_book_prefix(self, invoke, study_dir, sample_book):
        with patch("subprocess.run"):
            result = invoke(["open", "test", "1", "--no-warmup"])
        assert result.exit_code == 0
        assert "test-book" in result.output

    def test_open_invalid_book_errors(self, invoke, study_dir):
        with patch("subprocess.run"):
            result = invoke(["open", "nonexistent-book", "--no-warmup"])
        assert result.exit_code != 0
        assert "No book matching" in result.output

    def test_open_invalid_chapter_errors(self, invoke, study_dir, sample_book):
        with patch("subprocess.run"):
            result = invoke(["open", "test", "abc", "--no-warmup"])
        assert result.exit_code != 0
        assert "integer" in result.output

    def test_open_loads_problem_text(self, invoke, study_dir, sample_problem):
        with patch("subprocess.run"):
            result = invoke(["open", "test", "1", "1", "--no-warmup"])
        assert result.exit_code == 0
        notebooks = list((study_dir / "sessions").glob("*.ipynb"))
        assert len(notebooks) == 1
        content = notebooks[0].read_text()
        assert "Prove that" in content

    def test_open_note_when_problem_file_missing(self, invoke, study_dir, sample_book):
        with patch("subprocess.run"):
            result = invoke(["open", "test", "1", "99", "--no-warmup"])
        assert result.exit_code == 0
        assert "No problem file found" in result.output

    def test_open_session_has_correct_book_in_db(self, invoke, study_dir, sample_book):
        with patch("subprocess.run"):
            invoke(["open", "test", "1", "--no-warmup"])
        with get_conn(study_dir) as conn:
            row = conn.execute("SELECT book_slug FROM sessions LIMIT 1").fetchone()
        assert row["book_slug"] == "test-book"

    def test_open_notebook_filename_includes_book_and_chapter(
        self, invoke, study_dir, sample_book
    ):
        with patch("subprocess.run"):
            invoke(["open", "test", "1", "--no-warmup"])
        notebooks = list((study_dir / "sessions").glob("*.ipynb"))
        assert any("test-book" in nb.name for nb in notebooks)
        assert any("ch1" in nb.name for nb in notebooks)

    def test_open_no_study_dir_errors(self, runner):
        from agoria.cli import app
        with patch("subprocess.run"):
            result = runner.invoke(app, ["open", "--no-warmup"], env={})
        assert result.exit_code != 0

    def test_open_with_warm_up_includes_section(
        self, invoke, study_dir, sample_attempt
    ):
        # sample_attempt seeds a low-rated problem → should trigger warm-up
        with patch("subprocess.run"):
            result = invoke(["open"], input="y\n")  # accept warm-up
        assert result.exit_code == 0
        notebooks = list((study_dir / "sessions").glob("*.ipynb"))
        content = notebooks[0].read_text()
        assert "Warm-up" in content
