"""Shared fixtures for the agoria test suite."""

import subprocess
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from agoria.cli import app
from agoria.db import get_conn, init_db


# ---------------------------------------------------------------------------
# Core fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def study_dir(tmp_path: Path) -> Path:
    """A fully initialised content repo with a git repo and configured user."""
    for d in ["books", "content", "sessions", "concepts"]:
        (tmp_path / d).mkdir()
    (tmp_path / "concepts" / "concepts.yaml").write_text("concepts: []\n")
    (tmp_path / ".gitignore").write_text("*.db-wal\n*.db-shm\n")

    init_db(tmp_path)

    subprocess.run(["git", "init", str(tmp_path)], capture_output=True, check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "config", "user.email", "test@agoria.test"],
        capture_output=True,
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(tmp_path), "config", "user.name", "Agoria Test"],
        capture_output=True,
        check=True,
    )
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], capture_output=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "commit", "-m", "init"],
        capture_output=True,
        check=True,
    )
    return tmp_path


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture
def invoke(runner: CliRunner, study_dir: Path):
    """Invoke a CLI command with STUDY_DIR pre-set."""

    def _invoke(args, input=None, extra_env=None):
        env = {"STUDY_DIR": str(study_dir)}
        if extra_env:
            env.update(extra_env)
        return runner.invoke(app, args, input=input, env=env)

    return _invoke


# ---------------------------------------------------------------------------
# Data-seeding helpers
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_book(study_dir: Path) -> dict:
    """Write a minimal book YAML and insert into DB. Returns the book dict."""
    book = {
        "slug": "test-book",
        "title": "Test Book",
        "author": "Test Author",
        "chapters": [
            {
                "number": 1,
                "title": "Chapter One",
                "sections": [{"number": 1, "title": "Section One", "exercises": 5}],
            }
        ],
    }
    yaml_path = study_dir / "books" / "test-book.yaml"
    yaml_path.write_text(yaml.dump(book))

    with get_conn(study_dir) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO books (slug, title, author) VALUES (?, ?, ?)",
            (book["slug"], book["title"], book["author"]),
        )
    return book


@pytest.fixture
def sample_problem(study_dir: Path, sample_book: dict) -> dict:
    """Insert a problem row into the DB and create its content file. Returns the problem dict."""
    prob = {
        "slug": "test-book/ch1/ex1",
        "book_slug": "test-book",
        "chapter": 1,
        "section": 1,
        "number": 1,
        "source": "Prove that $1 + 1 = 2$.",
        "difficulty": 2,
    }
    content_dir = study_dir / "content" / "test-book" / "ch01"
    content_dir.mkdir(parents=True, exist_ok=True)
    (content_dir / "ex1.md").write_text(
        "---\n"
        f"book: {prob['book_slug']}\n"
        f"chapter: {prob['chapter']}\n"
        f"number: {prob['number']}\n"
        "---\n\n"
        f"{prob['source']}\n"
    )
    with get_conn(study_dir) as conn:
        conn.execute(
            """INSERT OR IGNORE INTO problems
               (slug, book_slug, chapter, section, number, source, difficulty)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                prob["slug"],
                prob["book_slug"],
                prob["chapter"],
                prob["section"],
                prob["number"],
                prob["source"],
                prob["difficulty"],
            ),
        )
    return prob


@pytest.fixture
def sample_attempt(study_dir: Path, sample_problem: dict) -> dict:
    """Insert a low-rated attempt. Returns the attempt dict."""
    with get_conn(study_dir) as conn:
        cur = conn.execute(
            """INSERT INTO attempts (problem_slug, hints_used, rating, notes)
               VALUES (?, ?, ?, ?)""",
            (sample_problem["slug"], 3, 2, "Struggled with base case."),
        )
        attempt_id = cur.lastrowid
    return {"id": attempt_id, **sample_problem, "hints_used": 3, "rating": 2}


@pytest.fixture
def sample_session(study_dir: Path, sample_book: dict) -> dict:
    """Insert a session row and create a stub notebook file. Returns the session dict."""
    nb_path = study_dir / "sessions" / "2026-12-08-test-book-ch1.ipynb"
    # minimal valid notebook JSON
    nb_path.write_text('{"nbformat": 4, "nbformat_minor": 5, "metadata": {}, "cells": []}')
    with get_conn(study_dir) as conn:
        cur = conn.execute(
            """INSERT INTO sessions (date, book_slug, chapter, notebook_path, committed)
               VALUES (?, ?, ?, ?, ?)""",
            ("2026-12-08", "test-book", 1, str(nb_path), 0),
        )
        session_id = cur.lastrowid
    return {"id": session_id, "notebook_path": str(nb_path), "committed": 0}
