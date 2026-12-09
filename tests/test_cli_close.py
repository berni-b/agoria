"""Tests for the `study close` command."""

import subprocess

import nbformat

from agoria.db import get_conn


class TestStudyClose:
    def test_close_no_open_session(self, invoke, study_dir):
        result = invoke(["close"])
        assert result.exit_code == 0
        assert "No open session" in result.output

    def test_close_commits_notebook_to_git(self, invoke, study_dir, sample_session):
        result = invoke(["close"])
        assert result.exit_code == 0
        log = subprocess.run(
            ["git", "-C", str(study_dir), "log", "--oneline"],
            capture_output=True,
            text=True,
        )
        assert "session:" in log.stdout

    def test_close_marks_session_committed_in_db(self, invoke, study_dir, sample_session):
        invoke(["close"])
        with get_conn(study_dir) as conn:
            row = conn.execute(
                "SELECT committed FROM sessions WHERE id = ?",
                (sample_session["id"],),
            ).fetchone()
        assert row["committed"] == 1

    def test_close_prints_commit_message(self, invoke, study_dir, sample_session):
        result = invoke(["close"])
        assert "Session closed" in result.output
        assert "session:" in result.output

    def test_close_includes_book_in_commit_message(self, invoke, study_dir, sample_session):
        result = invoke(["close"])
        assert "test-book" in result.output

    def test_close_error_when_notebook_missing(self, invoke, study_dir):
        # Insert a session pointing to a non-existent file
        with get_conn(study_dir) as conn:
            conn.execute(
                "INSERT INTO sessions (date, notebook_path, committed) VALUES (?, ?, ?)",
                ("2026-12-08", "/tmp/does-not-exist.ipynb", 0),
            )
        result = invoke(["close"])
        assert result.exit_code != 0
        assert "not found" in result.output

    def test_close_second_call_finds_no_session(self, invoke, study_dir, sample_session):
        invoke(["close"])
        result = invoke(["close"])
        assert "No open session" in result.output

    def test_close_prefers_most_recent_session(self, invoke, study_dir):
        # Create two open sessions
        nb1 = study_dir / "sessions" / "nb1.ipynb"
        nb2 = study_dir / "sessions" / "nb2.ipynb"
        nb1.write_text('{"nbformat":4,"nbformat_minor":5,"metadata":{},"cells":[]}')
        nb2.write_text('{"nbformat":4,"nbformat_minor":5,"metadata":{},"cells":[]}')
        with get_conn(study_dir) as conn:
            conn.execute(
                "INSERT INTO sessions (date, notebook_path, committed, created_at)"
                " VALUES (?,?,?,?)",
                ("2026-12-07", str(nb1), 0, "2026-12-07 10:00:00"),
            )
            conn.execute(
                "INSERT INTO sessions (date, notebook_path, committed, created_at)"
                " VALUES (?,?,?,?)",
                ("2026-12-08", str(nb2), 0, "2026-12-08 10:00:00"),
            )
        result = invoke(["close"])
        assert "nb2.ipynb" in result.output


def _make_session_nb_with_rating(path, book_slug, chapter, exercise, rating):
    """Create a notebook with a filled reflection and agoria metadata."""
    reflection = (
        "### Reflection\n\n"
        "| Field | Value |\n"
        "|---|---|\n"
        f"| Rating | `{rating}` |\n"
        "| Notes | `clear proof` |\n"
    )
    nb = nbformat.v4.new_notebook(cells=[nbformat.v4.new_markdown_cell(reflection)])
    nb.metadata["agoria"] = {
        "book_slug": book_slug,
        "chapter": chapter,
        "exercise": exercise,
        "date": "2026-12-08",
    }
    nbformat.write(nb, str(path))


class TestStudyCloseRecordsAttempts:
    def test_close_records_attempt_to_db(self, invoke, study_dir, sample_book):
        nb_path = study_dir / "sessions" / "2026-12-08-test-book-ch1.ipynb"
        _make_session_nb_with_rating(nb_path, "test-book", 1, "1", rating=4)
        with get_conn(study_dir) as conn:
            conn.execute(
                "INSERT INTO sessions (date, book_slug, chapter, notebook_path, committed)"
                " VALUES (?, ?, ?, ?, ?)",
                ("2026-12-08", "test-book", 1, str(nb_path), 0),
            )
        invoke(["close"])
        with get_conn(study_dir) as conn:
            row = conn.execute(
                "SELECT rating FROM attempts WHERE problem_slug = ?", ("test-book/ch1/ex1",)
            ).fetchone()
        assert row is not None
        assert row["rating"] == 4

    def test_close_prints_attempt_count(self, invoke, study_dir, sample_book):
        nb_path = study_dir / "sessions" / "2026-12-08-test-book-ch1.ipynb"
        _make_session_nb_with_rating(nb_path, "test-book", 1, "1", rating=3)
        with get_conn(study_dir) as conn:
            conn.execute(
                "INSERT INTO sessions (date, book_slug, chapter, notebook_path, committed)"
                " VALUES (?, ?, ?, ?, ?)",
                ("2026-12-08", "test-book", 1, str(nb_path), 0),
            )
        result = invoke(["close"])
        assert "1 attempt" in result.output

    def test_close_records_hints_used(self, invoke, study_dir, sample_book):
        nb_path = study_dir / "sessions" / "2026-12-08-test-book-ch1.ipynb"
        hint_cell = nbformat.v4.new_code_cell("%%hint\nsome question")
        hint_cell.execution_count = 1
        hint_cell.outputs = [
            nbformat.v4.new_output(
                "display_data",
                data={"text/markdown": "**Tutor** *(hint 1)*\n\nResponse."},
            )
        ]
        reflection = (
            "### Reflection\n\n| Field | Value |\n|---|---|\n| Rating | `4` |\n| Notes | ` ` |"
        )
        nb = nbformat.v4.new_notebook(cells=[hint_cell, nbformat.v4.new_markdown_cell(reflection)])
        nb.metadata["agoria"] = {
            "book_slug": "test-book",
            "chapter": 1,
            "exercise": "1",
            "date": "2026-12-08",
        }
        nbformat.write(nb, str(nb_path))
        with get_conn(study_dir) as conn:
            conn.execute(
                "INSERT INTO sessions (date, book_slug, chapter, notebook_path, committed)"
                " VALUES (?, ?, ?, ?, ?)",
                ("2026-12-08", "test-book", 1, str(nb_path), 0),
            )
        invoke(["close"])
        with get_conn(study_dir) as conn:
            row = conn.execute(
                "SELECT hints_used FROM attempts WHERE problem_slug = ?",
                ("test-book/ch1/ex1",),
            ).fetchone()
        assert row["hints_used"] == 1

    def test_close_no_attempt_when_rating_blank(self, invoke, study_dir, sample_book):
        nb_path = study_dir / "sessions" / "2026-12-08-test-book-ch1.ipynb"
        # Rating left as placeholder
        reflection = "### Reflection\n\n| Rating | ` ` |\n|---|---|\n| Notes | ` ` |"
        nb = nbformat.v4.new_notebook(cells=[nbformat.v4.new_markdown_cell(reflection)])
        nb.metadata["agoria"] = {
            "book_slug": "test-book",
            "chapter": 1,
            "exercise": "1",
            "date": "",
        }
        nbformat.write(nb, str(nb_path))
        with get_conn(study_dir) as conn:
            conn.execute(
                "INSERT INTO sessions (date, book_slug, chapter, notebook_path, committed)"
                " VALUES (?, ?, ?, ?, ?)",
                ("2026-12-08", "test-book", 1, str(nb_path), 0),
            )
        invoke(["close"])
        with get_conn(study_dir) as conn:
            row = conn.execute("SELECT id FROM attempts").fetchone()
        assert row is None
