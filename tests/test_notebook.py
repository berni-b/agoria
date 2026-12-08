"""Tests for agoria.notebook — session and review notebook generation."""

import json
from pathlib import Path

import nbformat
import pytest

from agoria.notebook import generate_session_notebook


def _cells(nb_path: Path) -> list[dict]:
    nb = nbformat.read(str(nb_path), as_version=4)
    return [{"type": c.cell_type, "source": "".join(c.source)} for c in nb.cells]


class TestGenerateSessionNotebook:
    def test_creates_file(self, study_dir):
        path = generate_session_notebook(study_dir)
        assert path.exists()
        assert path.suffix == ".ipynb"
        assert path.parent == study_dir / "sessions"

    def test_blank_session_cell_count(self, study_dir):
        path = generate_session_notebook(study_dir)
        cells = _cells(path)
        # header, setup, problem md, problem code, attempt, hint, unlock, reflection
        assert len(cells) == 8

    def test_cell_types_in_order(self, study_dir):
        path = generate_session_notebook(study_dir)
        cells = _cells(path)
        assert cells[0]["type"] == "markdown"   # header
        assert cells[1]["type"] == "code"        # %load_ext
        assert cells[5]["type"] == "code"        # %%hint
        assert cells[6]["type"] == "code"        # %%unlock
        assert cells[7]["type"] == "markdown"    # reflection

    def test_setup_cell_loads_extension(self, study_dir):
        path = generate_session_notebook(study_dir)
        cells = _cells(path)
        assert "%load_ext agoria.magics" in cells[1]["source"]

    def test_hint_cell_uses_magic(self, study_dir):
        path = generate_session_notebook(study_dir)
        cells = _cells(path)
        hint_cell = next(c for c in cells if "%%hint" in c["source"])
        assert hint_cell["type"] == "code"

    def test_unlock_cell_uses_magic(self, study_dir):
        path = generate_session_notebook(study_dir)
        cells = _cells(path)
        unlock_cell = next(c for c in cells if "%%unlock" in c["source"])
        assert unlock_cell["type"] == "code"

    def test_header_includes_book_and_chapter(self, study_dir):
        path = generate_session_notebook(
            study_dir, book_slug="lang-basic-math", chapter=3, exercise="5"
        )
        cells = _cells(path)
        header = cells[0]["source"]
        assert "lang-basic-math" in header
        assert "3" in header
        assert "5" in header

    def test_problem_text_injected(self, study_dir):
        path = generate_session_notebook(
            study_dir,
            book_slug="test-book",
            chapter=1,
            exercise="1",
            problem_text="Prove that $1 + 1 = 2$.",
        )
        cells = _cells(path)
        problem_cell = next(c for c in cells if "%%agoria_problem" in c["source"])
        assert "Prove that" in problem_cell["source"]

    def test_warm_up_section_added(self, study_dir):
        path = generate_session_notebook(
            study_dir,
            warm_up_slug="old-book/ch1/ex3",
            warm_up_text="Prove something hard.",
            warm_up_rating=1,
        )
        cells = _cells(path)
        sources = " ".join(c["source"] for c in cells)
        assert "Warm-up" in sources
        assert "old-book/ch1/ex3" in sources
        assert "1/5" in sources

    def test_warm_up_increases_cell_count(self, study_dir):
        path_plain = generate_session_notebook(study_dir)
        path_warmup = generate_session_notebook(
            study_dir,
            book_slug="test-book",
            warm_up_slug="test-book/ch1/ex1",
            warm_up_text="A problem.",
        )
        assert len(_cells(path_warmup)) > len(_cells(path_plain))

    def test_agoria_metadata_stored(self, study_dir):
        path = generate_session_notebook(
            study_dir, book_slug="test-book", chapter=2, exercise="4"
        )
        nb = nbformat.read(str(path), as_version=4)
        meta = nb.metadata.get("agoria", {})
        assert meta["book_slug"] == "test-book"
        assert meta["chapter"] == 2
        assert meta["exercise"] == "4"

    def test_filename_includes_date_and_book(self, study_dir):
        path = generate_session_notebook(
            study_dir, book_slug="cummings-proofs", chapter=5
        )
        assert "cummings-proofs" in path.name
        assert "ch5" in path.name

    def test_blank_filename_includes_date_only(self, study_dir):
        path = generate_session_notebook(study_dir)
        assert path.name.endswith(".ipynb")
        # Should start with a date pattern YYYY-MM-DD
        assert path.name[:4].isdigit()
