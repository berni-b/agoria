"""Tests for agoria.notebook — session and review notebook generation."""

from pathlib import Path

import nbformat
import nbformat as _nbformat

from agoria.notebook import generate_session_notebook, parse_reflections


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
        assert cells[0]["type"] == "markdown"  # header
        assert cells[1]["type"] == "code"  # %load_ext
        assert cells[5]["type"] == "code"  # %%hint
        assert cells[6]["type"] == "code"  # %%unlock
        assert cells[7]["type"] == "markdown"  # reflection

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
        path = generate_session_notebook(study_dir, book_slug="test-book", chapter=2, exercise="4")
        nb = nbformat.read(str(path), as_version=4)
        meta = nb.metadata.get("agoria", {})
        assert meta["book_slug"] == "test-book"
        assert meta["chapter"] == 2
        assert meta["exercise"] == "4"

    def test_filename_includes_date_and_book(self, study_dir):
        path = generate_session_notebook(study_dir, book_slug="cummings-proofs", chapter=5)
        assert "cummings-proofs" in path.name
        assert "ch5" in path.name

    def test_blank_filename_includes_date_only(self, study_dir):
        path = generate_session_notebook(study_dir)
        assert path.name.endswith(".ipynb")
        # Should start with a date pattern YYYY-MM-DD
        assert path.name[:4].isdigit()


def _make_session_nb(
    path, *, book_slug=None, chapter=None, exercise=None, rating=None, notes=None
):
    """Write a minimal session notebook with an agoria reflection table."""
    rating_val = f"`{rating}`" if rating is not None else "` `"
    notes_val = f"`{notes}`" if notes else "` `"
    reflection = (
        "### Reflection\n\n"
        "| Field | Value |\n"
        "|---|---|\n"
        f"| Rating | {rating_val} |\n"
        f"| Notes | {notes_val} |\n"
    )
    nb = _nbformat.v4.new_notebook(cells=[_nbformat.v4.new_markdown_cell(reflection)])
    nb.metadata["agoria"] = {
        "book_slug": book_slug,
        "chapter": chapter,
        "exercise": exercise,
        "date": "2026-12-08",
    }
    _nbformat.write(nb, str(path))
    return path


class TestParseReflections:
    def test_unfilled_rating_returns_none(self, tmp_path):
        nb = _make_session_nb(tmp_path / "nb.ipynb", book_slug="b", chapter=1, exercise="1")
        result = parse_reflections(nb)
        assert result[0]["rating"] is None

    def test_integer_rating_parsed(self, tmp_path):
        nb = _make_session_nb(
            tmp_path / "nb.ipynb", book_slug="b", chapter=1, exercise="1", rating=4
        )
        result = parse_reflections(nb)
        assert result[0]["rating"] == 4

    def test_backtick_rating_parsed(self, tmp_path):
        # User may write the value without our helper — write the cell manually
        path = tmp_path / "nb.ipynb"
        reflection = "### Reflection\n\n| Rating | `3` |\n|---|---|\n| Notes | ` ` |"
        nb = _nbformat.v4.new_notebook(cells=[_nbformat.v4.new_markdown_cell(reflection)])
        nb.metadata["agoria"] = {"book_slug": "b", "chapter": 1, "exercise": "1", "date": ""}
        _nbformat.write(nb, str(path))
        result = parse_reflections(path)
        assert result[0]["rating"] == 3

    def test_out_of_range_rating_ignored(self, tmp_path):
        nb = _make_session_nb(
            tmp_path / "nb.ipynb", book_slug="b", chapter=1, exercise="1", rating=6
        )
        result = parse_reflections(nb)
        assert result[0]["rating"] is None

    def test_notes_extracted(self, tmp_path):
        nb = _make_session_nb(
            tmp_path / "nb.ipynb", book_slug="b", chapter=1, exercise="1", notes="struggled"
        )
        result = parse_reflections(nb)
        assert result[0]["notes"] == "struggled"

    def test_blank_notes_returns_none(self, tmp_path):
        nb = _make_session_nb(tmp_path / "nb.ipynb", book_slug="b", chapter=1, exercise="1")
        result = parse_reflections(nb)
        assert result[0]["notes"] is None

    def test_slug_built_from_metadata(self, tmp_path):
        nb = _make_session_nb(
            tmp_path / "nb.ipynb", book_slug="lang", chapter=3, exercise="5", rating=4
        )
        result = parse_reflections(nb)
        assert result[0]["problem_slug"] == "lang/ch3/ex5"

    def test_no_slug_when_metadata_incomplete(self, tmp_path):
        nb = _make_session_nb(tmp_path / "nb.ipynb", rating=4)  # no book/chapter/exercise
        result = parse_reflections(nb)
        assert result[0]["problem_slug"] is None

    def test_empty_notebook_returns_empty_list(self, tmp_path):
        path = tmp_path / "nb.ipynb"
        nb = _nbformat.v4.new_notebook(cells=[])
        nb.metadata["agoria"] = {}
        _nbformat.write(nb, str(path))
        assert parse_reflections(path) == []

    def test_review_notebook_returns_one_entry_per_problem(self, tmp_path):
        path = tmp_path / "review.ipynb"
        cells = []
        for i in range(3):
            reflection = (
                "### Reflection\n\n| Field | Value |\n|---|---|\n"
                f"| Rating | `{i + 1}` |\n| Notes | ` ` |"
            )
            cells.append(_nbformat.v4.new_markdown_cell(reflection))
        nb = _nbformat.v4.new_notebook(cells=cells)
        nb.metadata["agoria"] = {
            "review": True,
            "problem_slugs": ["b/ch1/ex1", "b/ch1/ex2", "b/ch1/ex3"],
        }
        _nbformat.write(nb, str(path))
        result = parse_reflections(path)
        assert len(result) == 3
        assert result[0]["rating"] == 1
        assert result[1]["problem_slug"] == "b/ch1/ex2"
        assert result[2]["rating"] == 3

    def _hint_cell(self, source: str, hint_number: int | None = None) -> _nbformat.NotebookNode:
        """Create a %%hint cell; if hint_number is given, add the magic's display output."""
        cell = _nbformat.v4.new_code_cell(source)
        if hint_number is not None:
            cell.execution_count = hint_number
            cell.outputs = [
                _nbformat.v4.new_output(
                    "display_data",
                    data={"text/markdown": f"**Tutor** *(hint {hint_number})*\n\nResponse."},
                )
            ]
        return cell

    def test_hints_used_zero_when_hint_not_run(self, tmp_path):
        path = tmp_path / "nb.ipynb"
        hint_cell = self._hint_cell("%%hint\nsome question")  # no output
        reflection = "### Reflection\n\n| Rating | `3` |\n|---|---|\n| Notes | ` ` |"
        nb = _nbformat.v4.new_notebook(
            cells=[hint_cell, _nbformat.v4.new_markdown_cell(reflection)]
        )
        nb.metadata["agoria"] = {"book_slug": "b", "chapter": 1, "exercise": "1", "date": ""}
        _nbformat.write(nb, str(path))
        result = parse_reflections(path)
        assert result[0]["hints_used"] == 0

    def test_hints_used_one_when_hint_run(self, tmp_path):
        path = tmp_path / "nb.ipynb"
        hint_cell = self._hint_cell("%%hint\nsome question", hint_number=1)
        reflection = "### Reflection\n\n| Rating | `3` |\n|---|---|\n| Notes | ` ` |"
        nb = _nbformat.v4.new_notebook(
            cells=[hint_cell, _nbformat.v4.new_markdown_cell(reflection)]
        )
        nb.metadata["agoria"] = {"book_slug": "b", "chapter": 1, "exercise": "1", "date": ""}
        _nbformat.write(nb, str(path))
        result = parse_reflections(path)
        assert result[0]["hints_used"] == 1

    def test_hints_used_counts_reruns(self, tmp_path):
        """Rerunning the same %%hint cell 3 times → hints_used = 3."""
        path = tmp_path / "nb.ipynb"
        # After 3 runs the cell output shows *(hint 3)* (previous outputs overwritten)
        hint_cell = self._hint_cell("%%hint\nsome question", hint_number=3)
        reflection = "### Reflection\n\n| Rating | `3` |\n|---|---|\n| Notes | ` ` |"
        nb = _nbformat.v4.new_notebook(
            cells=[hint_cell, _nbformat.v4.new_markdown_cell(reflection)]
        )
        nb.metadata["agoria"] = {"book_slug": "b", "chapter": 1, "exercise": "1", "date": ""}
        _nbformat.write(nb, str(path))
        result = parse_reflections(path)
        assert result[0]["hints_used"] == 3

    def test_hints_used_per_problem_in_review_notebook(self, tmp_path):
        path = tmp_path / "review.ipynb"
        # Problem 1: hint run once; Problem 2: hint not run
        hint1 = self._hint_cell("%%hint\nprob 1 question", hint_number=1)
        hint2 = self._hint_cell("%%hint\nprob 2 question")  # not run
        reflection = "### Reflection\n\n| Rating | `3` |\n|---|---|\n| Notes | ` ` |"
        cells = [
            hint1,
            _nbformat.v4.new_markdown_cell(reflection),
            hint2,
            _nbformat.v4.new_markdown_cell(reflection),
        ]
        nb = _nbformat.v4.new_notebook(cells=cells)
        nb.metadata["agoria"] = {
            "review": True,
            "problem_slugs": ["b/ch1/ex1", "b/ch1/ex2"],
        }
        _nbformat.write(nb, str(path))
        result = parse_reflections(path)
        assert result[0]["hints_used"] == 1
        assert result[1]["hints_used"] == 0

    def test_warmup_hints_not_counted_against_main_problem(self, tmp_path):
        """Warm-up has no reflection: its hints must not leak into the main problem's count."""
        path = tmp_path / "nb.ipynb"
        # Warm-up: agoria_problem + hint run TWICE (hints_used resets per problem)
        warmup_problem = _nbformat.v4.new_code_cell("%%agoria_problem\nWarm up text.")
        warmup_hint = self._hint_cell("%%hint\nwarm-up question", hint_number=2)
        # Main: agoria_problem + hint run ONCE + reflection
        main_problem = _nbformat.v4.new_code_cell("%%agoria_problem\nMain text.")
        main_hint = self._hint_cell("%%hint\nmain question", hint_number=1)
        reflection = "### Reflection\n\n| Rating | `4` |\n|---|---|\n| Notes | ` ` |"
        nb = _nbformat.v4.new_notebook(
            cells=[
                warmup_problem,
                warmup_hint,
                main_problem,
                main_hint,
                _nbformat.v4.new_markdown_cell(reflection),
            ]
        )
        nb.metadata["agoria"] = {"book_slug": "b", "chapter": 1, "exercise": "1", "date": ""}
        _nbformat.write(nb, str(path))
        result = parse_reflections(path)
        assert result[0]["hints_used"] == 1  # warm-up's 2 runs must not inflate this
