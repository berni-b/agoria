"""Tests for agoria.db — schema, queries, helpers."""

import sqlite3
from pathlib import Path

import pytest

from agoria.db import (
    create_session,
    get_conn,
    get_warm_up_problem,
    init_db,
    upsert_book,
)


def _tables(study_dir: Path) -> set[str]:
    db_path = study_dir / "study.db"
    conn = sqlite3.connect(db_path)
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()
    conn.close()
    return {r[0] for r in rows}


class TestInitDb:
    def test_creates_all_tables(self, study_dir):
        tables = _tables(study_dir)
        assert {"books", "sessions", "problems", "attempts",
                "concept_vocab", "concept_tags"}.issubset(tables)

    def test_idempotent(self, study_dir):
        init_db(study_dir)  # calling twice should not raise
        tables = _tables(study_dir)
        assert "problems" in tables


class TestUpsertBook:
    def test_inserts_new_book(self, study_dir):
        with get_conn(study_dir) as conn:
            upsert_book(conn, "my-book", "My Book", "Author")
            row = conn.execute(
                "SELECT title, author FROM books WHERE slug = 'my-book'"
            ).fetchone()
        assert row["title"] == "My Book"
        assert row["author"] == "Author"

    def test_ignores_duplicate(self, study_dir):
        with get_conn(study_dir) as conn:
            upsert_book(conn, "my-book", "My Book", "Author")
            upsert_book(conn, "my-book", "Different Title", "Other")
            count = conn.execute(
                "SELECT COUNT(*) FROM books WHERE slug = 'my-book'"
            ).fetchone()[0]
        assert count == 1


class TestGetWarmUpProblem:
    def test_returns_none_when_no_attempts(self, study_dir, sample_problem):
        result = get_warm_up_problem(study_dir)
        assert result is None

    def test_returns_low_rated_problem(self, study_dir, sample_attempt):
        result = get_warm_up_problem(study_dir)
        assert result is not None
        assert result["slug"] == sample_attempt["slug"]
        assert result["rating"] <= 2

    def test_ignores_high_rated_problem(self, study_dir, sample_problem):
        with get_conn(study_dir) as conn:
            conn.execute(
                "INSERT INTO attempts (problem_slug, rating) VALUES (?, ?)",
                (sample_problem["slug"], 4),
            )
        result = get_warm_up_problem(study_dir)
        assert result is None

    def test_ignores_unrated_attempt(self, study_dir, sample_problem):
        with get_conn(study_dir) as conn:
            conn.execute(
                "INSERT INTO attempts (problem_slug, hints_used) VALUES (?, ?)",
                (sample_problem["slug"], 5),
            )
        result = get_warm_up_problem(study_dir)
        assert result is None

    def test_returns_oldest_first(self, study_dir, sample_book):
        with get_conn(study_dir) as conn:
            conn.execute(
                "INSERT INTO problems (slug, book_slug, chapter, number) VALUES (?, ?, ?, ?)",
                ("test-book/ch1/ex2", "test-book", 1, 2),
            )
            conn.execute(
                "INSERT INTO problems (slug, book_slug, chapter, number) VALUES (?, ?, ?, ?)",
                ("test-book/ch1/ex3", "test-book", 1, 3),
            )
            conn.execute(
                "INSERT INTO attempts (problem_slug, rating, completed_at) VALUES (?, ?, ?)",
                ("test-book/ch1/ex2", 1, "2026-01-01"),
            )
            conn.execute(
                "INSERT INTO attempts (problem_slug, rating, completed_at) VALUES (?, ?, ?)",
                ("test-book/ch1/ex3", 2, "2026-06-01"),
            )
        result = get_warm_up_problem(study_dir)
        assert result["slug"] == "test-book/ch1/ex2"


class TestCreateSession:
    def test_creates_session_row(self, study_dir):
        session_id = create_session(study_dir, notebook_path="/tmp/nb.ipynb")
        assert isinstance(session_id, int)
        with get_conn(study_dir) as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
        assert row is not None
        assert row["notebook_path"] == "/tmp/nb.ipynb"
        assert row["committed"] == 0

    def test_records_book_and_chapter(self, study_dir, sample_book):
        session_id = create_session(
            study_dir,
            notebook_path="/tmp/nb.ipynb",
            book_slug="test-book",
            chapter=3,
        )
        with get_conn(study_dir) as conn:
            row = conn.execute(
                "SELECT book_slug, chapter FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
        assert row["book_slug"] == "test-book"
        assert row["chapter"] == 3

    def test_upserts_missing_book_from_yaml(self, study_dir, sample_book):
        # Remove book from DB, verify create_session re-inserts from YAML
        with get_conn(study_dir) as conn:
            conn.execute("DELETE FROM books WHERE slug = 'test-book'")
        create_session(study_dir, notebook_path="/tmp/nb.ipynb", book_slug="test-book")
        with get_conn(study_dir) as conn:
            row = conn.execute(
                "SELECT slug FROM books WHERE slug = 'test-book'"
            ).fetchone()
        assert row is not None
