"""Tests for the `study review` command."""

from unittest.mock import patch

import nbformat

from agoria.db import get_conn


def _seed_weak(study_dir, slug, rating=1):
    with get_conn(study_dir) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO problems (slug, book_slug, chapter, number, source)"
            " VALUES (?,?,?,?,?)",
            (slug, "test-book", 1, 1, f"Prove something for {slug}."),
        )
        conn.execute(
            "INSERT INTO attempts (problem_slug, rating, hints_used) VALUES (?,?,?)",
            (slug, rating, 3),
        )


class TestStudyReview:
    def test_no_weak_problems_message(self, invoke, study_dir):
        result = invoke(["review", "--jupyter", "true"])
        assert result.exit_code == 0
        assert "No weak spots" in result.output

    def test_generates_review_notebook(self, invoke, study_dir, sample_book, sample_attempt):
        with patch("subprocess.run"):
            result = invoke(["review"])
        assert result.exit_code == 0
        notebooks = list((study_dir / "sessions").glob("*review*.ipynb"))
        assert len(notebooks) == 1

    def test_notebook_contains_weak_problem(self, invoke, study_dir, sample_book, sample_attempt):
        with patch("subprocess.run"):
            invoke(["review"])
        notebooks = list((study_dir / "sessions").glob("*review*.ipynb"))
        nb = nbformat.read(str(notebooks[0]), as_version=4)
        sources = " ".join("".join(c.source) for c in nb.cells)
        assert sample_attempt["slug"] in sources

    def test_notebook_has_hint_and_unlock_per_problem(
        self, invoke, study_dir, sample_book, sample_attempt
    ):
        with patch("subprocess.run"):
            invoke(["review"])
        notebooks = list((study_dir / "sessions").glob("*review*.ipynb"))
        nb = nbformat.read(str(notebooks[0]), as_version=4)
        sources = [c.source for c in nb.cells if c.cell_type == "code"]
        hint_cells = [s for s in sources if "%%hint" in "".join(s)]
        unlock_cells = [s for s in sources if "%%unlock" in "".join(s)]
        assert len(hint_cells) >= 1
        assert len(unlock_cells) >= 1

    def test_records_session_in_db(self, invoke, study_dir, sample_book, sample_attempt):
        with patch("subprocess.run"):
            invoke(["review"])
        with get_conn(study_dir) as conn:
            count = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        assert count == 1

    def test_multiple_weak_problems_in_notebook(self, invoke, study_dir, sample_book):
        for i in range(3):
            _seed_weak(study_dir, f"test-book/ch1/ex{i + 10}", rating=1)
        with patch("subprocess.run"):
            invoke(["review"])
        notebooks = list((study_dir / "sessions").glob("*review*.ipynb"))
        nb = nbformat.read(str(notebooks[0]), as_version=4)
        # Each problem gets: md header, agoria_problem, attempt md, hint, unlock, reflection
        problem_cells = [
            c
            for c in nb.cells
            if c.cell_type == "markdown"
            and "Problem" in "".join(c.source)
            and "##" in "".join(c.source)
        ]
        assert len(problem_cells) >= 3

    def test_limit_flag_caps_problems(self, invoke, study_dir, sample_book):
        for i in range(5):
            _seed_weak(study_dir, f"test-book/ch1/ex{i + 20}", rating=2)
        with patch("subprocess.run"):
            invoke(["review", "--limit", "2"])
        notebooks = list((study_dir / "sessions").glob("*review*.ipynb"))
        nb = nbformat.read(str(notebooks[0]), as_version=4)
        meta = nb.metadata.get("agoria", {})
        assert meta.get("problem_count") == 2

    def test_high_rated_problems_excluded(self, invoke, study_dir, sample_book):
        with get_conn(study_dir) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO problems (slug, book_slug, chapter, number)"
                " VALUES (?,?,?,?)",
                ("test-book/ch1/ex99", "test-book", 1, 99),
            )
            conn.execute(
                "INSERT INTO attempts (problem_slug, rating) VALUES (?,?)",
                ("test-book/ch1/ex99", 5),
            )
        result = invoke(["review", "--jupyter", "true"])
        assert "No weak spots" in result.output
