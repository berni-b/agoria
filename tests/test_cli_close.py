"""Tests for the `study close` command."""

import subprocess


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
