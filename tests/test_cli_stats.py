"""Tests for the `study stats` command."""

import pytest

from agoria.db import get_conn


def _seed_attempt(study_dir, problem_slug, rating, hints=0):
    with get_conn(study_dir) as conn:
        conn.execute(
            "INSERT INTO attempts (problem_slug, rating, hints_used) VALUES (?, ?, ?)",
            (problem_slug, rating, hints),
        )


class TestStudyStats:
    def test_empty_stats_message(self, invoke, study_dir):
        result = invoke(["stats"])
        assert result.exit_code == 0
        assert "No problems" in result.output

    def test_shows_problem_rows(self, invoke, study_dir, sample_problem):
        _seed_attempt(study_dir, sample_problem["slug"], 3, hints=1)
        result = invoke(["stats"])
        assert result.exit_code == 0
        assert sample_problem["slug"] in result.output

    def test_shows_attempt_count(self, invoke, study_dir, sample_problem):
        _seed_attempt(study_dir, sample_problem["slug"], 4)
        _seed_attempt(study_dir, sample_problem["slug"], 3)
        result = invoke(["stats"])
        assert "2" in result.output  # attempt count

    def test_shows_avg_rating(self, invoke, study_dir, sample_problem):
        _seed_attempt(study_dir, sample_problem["slug"], 4)
        _seed_attempt(study_dir, sample_problem["slug"], 2)
        result = invoke(["stats"])
        assert "3.0" in result.output  # avg of 4 and 2

    def test_shows_total_hints(self, invoke, study_dir, sample_problem):
        _seed_attempt(study_dir, sample_problem["slug"], 3, hints=5)
        result = invoke(["stats"])
        assert "5" in result.output

    def test_weak_filter_shows_only_low_rated(self, invoke, study_dir, sample_book):
        with get_conn(study_dir) as conn:
            conn.execute(
                "INSERT INTO problems (slug, book_slug, chapter, number) VALUES (?,?,?,?)",
                ("test-book/ch1/ex2", "test-book", 1, 2),
            )
            conn.execute(
                "INSERT INTO problems (slug, book_slug, chapter, number) VALUES (?,?,?,?)",
                ("test-book/ch1/ex3", "test-book", 1, 3),
            )
            conn.execute(
                "INSERT INTO attempts (problem_slug, rating) VALUES (?,?)",
                ("test-book/ch1/ex2", 1),
            )
            conn.execute(
                "INSERT INTO attempts (problem_slug, rating) VALUES (?,?)",
                ("test-book/ch1/ex3", 5),
            )
        result = invoke(["stats", "--weak"])
        assert result.exit_code == 0
        assert "test-book/ch1/ex2" in result.output
        assert "test-book/ch1/ex3" not in result.output

    def test_weak_filter_empty_when_all_good(self, invoke, study_dir, sample_problem):
        _seed_attempt(study_dir, sample_problem["slug"], 5)
        result = invoke(["stats", "--weak"])
        assert "No problems" in result.output

    def test_book_filter(self, invoke, study_dir, sample_book):
        # Add a second book and problem
        with get_conn(study_dir) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO books (slug, title) VALUES (?,?)",
                ("other-book", "Other Book"),
            )
            conn.execute(
                "INSERT INTO problems (slug, book_slug, chapter, number) VALUES (?,?,?,?)",
                ("test-book/ch1/ex1", "test-book", 1, 1),
            )
            conn.execute(
                "INSERT INTO problems (slug, book_slug, chapter, number) VALUES (?,?,?,?)",
                ("other-book/ch1/ex1", "other-book", 1, 1),
            )
        result = invoke(["stats", "--book", "test"])
        assert result.exit_code == 0
        assert "test-book/ch1/ex1" in result.output
        assert "other-book/ch1/ex1" not in result.output

    def test_problem_with_no_attempts_shown(self, invoke, study_dir, sample_problem):
        result = invoke(["stats"])
        assert sample_problem["slug"] in result.output
        # avg rating should show dash
        assert "—" in result.output
