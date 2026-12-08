"""Tests for the `study init` command."""

import sqlite3
import subprocess
from pathlib import Path

import pytest


class TestStudyInit:
    def test_creates_all_directories(self, runner, tmp_path):
        result = runner.invoke(
            __import__("agoria.cli", fromlist=["app"]).app,
            ["init"],
            env={"STUDY_DIR": str(tmp_path / "content")},
            input="\n",
        )
        assert result.exit_code == 0
        for d in ["books", "content", "sessions", "concepts"]:
            assert (tmp_path / "content" / d).is_dir()

    def test_creates_sqlite_database(self, runner, tmp_path):
        target = tmp_path / "content"
        runner.invoke(
            __import__("agoria.cli", fromlist=["app"]).app,
            ["init"],
            env={"STUDY_DIR": str(target)},
            input="\n",
        )
        db_path = target / "study.db"
        assert db_path.exists()
        conn = sqlite3.connect(db_path)
        tables = {
            r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        conn.close()
        assert "problems" in tables
        assert "attempts" in tables

    def test_creates_gitignore(self, runner, tmp_path):
        target = tmp_path / "content"
        runner.invoke(
            __import__("agoria.cli", fromlist=["app"]).app,
            ["init"],
            env={"STUDY_DIR": str(target)},
            input="\n",
        )
        assert (target / ".gitignore").exists()

    def test_creates_concepts_yaml(self, runner, tmp_path):
        target = tmp_path / "content"
        runner.invoke(
            __import__("agoria.cli", fromlist=["app"]).app,
            ["init"],
            env={"STUDY_DIR": str(target)},
            input="\n",
        )
        concepts = target / "concepts" / "concepts.yaml"
        assert concepts.exists()
        assert "concepts" in concepts.read_text()

    def test_initialises_git_repo(self, runner, tmp_path):
        target = tmp_path / "content"
        runner.invoke(
            __import__("agoria.cli", fromlist=["app"]).app,
            ["init"],
            env={"STUDY_DIR": str(target)},
            input="\n",
        )
        assert (target / ".git").is_dir()

    def test_git_has_initial_commit(self, runner, tmp_path):
        target = tmp_path / "content"
        runner.invoke(
            __import__("agoria.cli", fromlist=["app"]).app,
            ["init"],
            env={"STUDY_DIR": str(target)},
            input="\n",
        )
        result = subprocess.run(
            ["git", "-C", str(target), "log", "--oneline"],
            capture_output=True, text=True,
        )
        assert result.returncode == 0
        assert "init" in result.stdout

    def test_error_when_study_dir_not_set(self, runner):
        from agoria.cli import app
        result = runner.invoke(app, ["init"], env={})
        assert result.exit_code != 0
        assert "STUDY_DIR" in result.output

    def test_prints_done_message(self, runner, tmp_path):
        target = tmp_path / "content"
        from agoria.cli import app
        result = runner.invoke(app, ["init"], env={"STUDY_DIR": str(target)}, input="\n")
        assert "Done" in result.output
