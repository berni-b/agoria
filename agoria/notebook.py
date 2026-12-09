"""Generate and parse dated Jupyter session notebooks."""

import re
from datetime import date
from pathlib import Path
from typing import Optional

import nbformat


def _md(source: str) -> nbformat.NotebookNode:
    return nbformat.v4.new_markdown_cell(source)


def _code(source: str) -> nbformat.NotebookNode:
    return nbformat.v4.new_code_cell(source)


def generate_session_notebook(
    study_dir: Path,
    *,
    book_slug: Optional[str] = None,
    chapter: Optional[int] = None,
    exercise: Optional[str] = None,
    problem_text: Optional[str] = None,
    warm_up_slug: Optional[str] = None,
    warm_up_text: Optional[str] = None,
    warm_up_rating: Optional[int] = None,
) -> Path:
    """Build a structured session notebook and write it to sessions/.

    Returns the path of the created notebook.
    """
    today = date.today().isoformat()
    parts = [today]
    if book_slug:
        parts.append(book_slug)
    if chapter is not None:
        parts.append(f"ch{chapter}")
    filename = "-".join(parts) + ".ipynb"
    out_path = study_dir / "sessions" / filename

    cells = []

    # ------------------------------------------------------------------ #
    # Header
    # ------------------------------------------------------------------ #
    header_parts = [f"# Agoria — {today}"]
    if book_slug:
        header_parts.append(f"**Book:** `{book_slug}`")
    if chapter is not None:
        header_parts.append(f"**Chapter:** {chapter}")
    if exercise:
        header_parts.append(f"**Exercise:** {exercise}")
    cells.append(_md("\n\n".join(header_parts)))

    # ------------------------------------------------------------------ #
    # Setup: load the magic extension
    # ------------------------------------------------------------------ #
    cells.append(_code("%load_ext agoria.magics"))

    # ------------------------------------------------------------------ #
    # Warm-up (optional)
    # ------------------------------------------------------------------ #
    if warm_up_slug and warm_up_text:
        rating_label = f"  *(your previous rating: {warm_up_rating}/5)*" if warm_up_rating else ""
        cells.append(
            _md(
                f"## Warm-up{rating_label}\n\n"
                f"This problem was flagged for review from a previous session.\n\n"
                f"**Problem `{warm_up_slug}`**"
            )
        )
        cells.append(_code(f"%%agoria_problem\n{warm_up_text}"))
        cells.append(_md("### Attempt\n\n<!-- Your attempt here -->"))
        cells.append(
            _code("%%hint\n# Describe where you are stuck — the tutor will give you a nudge.")
        )
        cells.append(
            _code("%%unlock\n# ⚠️  Run only when you have genuinely given up on the warm-up.")
        )
        cells.append(_md("---"))

    # ------------------------------------------------------------------ #
    # Main problem (optional)
    # ------------------------------------------------------------------ #
    if problem_text:
        problem_magic_args = []
        if book_slug:
            problem_magic_args.append(f"--book {book_slug}")
        if chapter is not None:
            problem_magic_args.append(f"--chapter {chapter}")
        if exercise:
            problem_magic_args.append(f"--exercise {exercise}")

        args_str = " ".join(problem_magic_args)
        cells.append(_md(f"## Problem{' — ' + exercise if exercise else ''}"))
        cells.append(_code(f"%%agoria_problem {args_str}\n{problem_text}"))
    elif not warm_up_slug:
        # Blank session — just provide the template
        cells.append(
            _md(
                "## Problem\n\n"
                "Load a problem with `%%agoria_problem`, or paste the problem text below."
            )
        )
        cells.append(_code("%%agoria_problem\n# Paste problem text here"))

    # ------------------------------------------------------------------ #
    # Attempt scratch space
    # ------------------------------------------------------------------ #
    cells.append(
        _md(
            "### Attempt\n\n"
            "<!-- Write your attempt here. LaTeX: inline `$f(x)$`, display `$$...$$` -->"
        )
    )

    # ------------------------------------------------------------------ #
    # Hint cell
    # ------------------------------------------------------------------ #
    cells.append(
        _code("%%hint\n# Describe where you are stuck — the tutor will nudge without solving.")
    )

    # ------------------------------------------------------------------ #
    # Unlock cell
    # ------------------------------------------------------------------ #
    cells.append(
        _code(
            "%%unlock\n"
            "# ⚠️  Run only when you have genuinely given up.\n"
            "# Optionally explain what you tried:"
        )
    )

    # ------------------------------------------------------------------ #
    # Reflection
    # ------------------------------------------------------------------ #
    cells.append(
        _md(
            "### Reflection\n\n"
            "Rate this problem **(1 = completely lost, 5 = solved cleanly)** "
            "and note what you learned or where you struggled.\n\n"
            "| Field | Value |\n"
            "|---|---|\n"
            "| Rating | ` ` |\n"
            "| Notes | ` ` |\n\n"
            "> Run `study close` in your terminal when you are done to commit this session."
        )
    )

    # ------------------------------------------------------------------ #
    # Write notebook
    # ------------------------------------------------------------------ #
    nb = nbformat.v4.new_notebook(cells=cells)
    nb.metadata["agoria"] = {
        "book_slug": book_slug,
        "chapter": chapter,
        "exercise": exercise,
        "date": today,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    nbformat.write(nb, str(out_path))
    return out_path


def generate_review_notebook(study_dir: Path, problems: list[dict]) -> Path:
    """Build a multi-problem review notebook and write it to sessions/.

    Each problem dict should have: slug, source (optional), book_slug
    (optional), chapter (optional), avg_rating (optional).
    Returns the path of the created notebook.
    """
    today = date.today().isoformat()
    filename = f"{today}-review.ipynb"
    out_path = study_dir / "sessions" / filename

    cells: list[nbformat.NotebookNode] = []
    cells.append(
        _md(
            f"# Agoria — Review Session — {today}\n\n{len(problems)} problem(s) queued for review."
        )
    )
    cells.append(_code("%load_ext agoria.magics"))

    for i, prob in enumerate(problems, 1):
        slug = prob.get("slug", f"problem-{i}")
        source = prob.get("source") or "*Problem text not stored — open the original session.*"
        rating = prob.get("avg_rating") or prob.get("rating")
        rating_note = f" *(previous rating: {rating}/5)*" if rating else ""

        cells.append(_md(f"---\n\n## Problem {i}: `{slug}`{rating_note}"))

        args = []
        if prob.get("book_slug"):
            args.append(f"--book {prob['book_slug']}")
        if prob.get("chapter"):
            args.append(f"--chapter {prob['chapter']}")

        cells.append(_code(f"%%agoria_problem {' '.join(args)}\n{source}"))
        cells.append(_md("### Attempt\n\n<!-- Your attempt here -->"))
        cells.append(
            _code("%%hint\n# Describe where you are stuck — the tutor will give you a nudge.")
        )
        cells.append(
            _code("%%unlock\n# ⚠️  Run only when you have genuinely given up on this problem.")
        )
        cells.append(
            _md(
                "### Reflection\n\n| Field | Value |\n|---|---|\n| Rating | ` ` |\n| Notes | ` ` |"
            )
        )

    nb = nbformat.v4.new_notebook(cells=cells)
    nb.metadata["agoria"] = {
        "date": today,
        "review": True,
        "problem_count": len(problems),
        "problem_slugs": [prob.get("slug") for prob in problems],
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    nbformat.write(nb, str(out_path))
    return out_path


def parse_reflections(nb_path: Path) -> list[dict]:
    """Parse reflection tables from a session notebook.

    Returns a list of dicts with keys: problem_slug, rating, notes, hints_used.
    For regular sessions returns one entry (the main problem).
    For review notebooks returns one entry per problem.
    """
    nb = nbformat.read(str(nb_path), as_version=4)
    agoria_meta = nb.metadata.get("agoria", {})
    is_review = agoria_meta.get("review", False)

    # Build a list of reflection cell indices for attribution
    reflection_indices = [
        i
        for i, c in enumerate(nb.cells)
        if c.cell_type == "markdown" and "### Reflection" in c.source
    ]
    if not reflection_indices:
        return []

    # Count hints per problem by reading *(hint N)* from each %%hint cell's last output.
    # This correctly handles reruns: Jupyter overwrites outputs, so the final output
    # always shows the cumulative count at the time of the last run.
    hints_per_reflection: list[int] = [0] * len(reflection_indices)
    for i, c in enumerate(nb.cells):
        if c.cell_type != "code" or not c.source.startswith("%%hint"):
            continue
        hint_count = 0
        for output in c.get("outputs", []):
            text = output.get("data", {}).get("text/markdown", "")
            m = re.search(r"\*\(hint (\d+)\)\*", text)
            if m:
                hint_count = max(hint_count, int(m.group(1)))
        if hint_count == 0:
            continue
        # Attribute to the nearest following reflection, but only if no %%agoria_problem
        # appears between the hint and that reflection (which would mean the hint belongs
        # to a different problem that has no reflection, e.g. a warm-up section).
        for ri, rcell_idx in enumerate(reflection_indices):
            if rcell_idx <= i:
                continue
            intervening_problem = any(
                c2.cell_type == "code" and c2.source.startswith("%%agoria_problem")
                for c2 in nb.cells[i + 1 : rcell_idx]
            )
            if not intervening_problem:
                hints_per_reflection[ri] = max(hints_per_reflection[ri], hint_count)
            break  # each hint considers only the nearest following reflection

    reflection_cells = [nb.cells[i] for i in reflection_indices]

    if is_review:
        slugs = agoria_meta.get("problem_slugs", [])
        result = []
        for i, cell in enumerate(reflection_cells):
            rating, notes = _parse_reflection_cell(cell.source)
            result.append(
                {
                    "problem_slug": slugs[i] if i < len(slugs) else None,
                    "rating": rating,
                    "notes": notes,
                    "hints_used": hints_per_reflection[i],
                }
            )
        return result

    # Regular session — one reflection, slug from metadata
    book_slug = agoria_meta.get("book_slug")
    chapter = agoria_meta.get("chapter")
    exercise = agoria_meta.get("exercise")
    problem_slug = (
        f"{book_slug}/ch{chapter}/ex{exercise}"
        if book_slug and chapter is not None and exercise
        else None
    )
    rating, notes = _parse_reflection_cell(reflection_cells[-1].source)
    return [
        {
            "problem_slug": problem_slug,
            "rating": rating,
            "notes": notes,
            "hints_used": hints_per_reflection[-1],
        }
    ]


def _parse_reflection_cell(source: str) -> tuple[Optional[int], Optional[str]]:
    """Extract (rating, notes) from a reflection markdown cell."""
    rating = None
    notes = None
    for line in source.splitlines():
        m = re.match(r"\|\s*Rating\s*\|\s*`?([^`|\n]*)`?\s*\|", line, re.IGNORECASE)
        if m:
            val = m.group(1).strip()
            try:
                r = int(val)
                if 1 <= r <= 5:
                    rating = r
            except (ValueError, TypeError):
                pass
        m = re.match(r"\|\s*Notes\s*\|\s*`?([^`|\n]*)`?\s*\|", line, re.IGNORECASE)
        if m:
            val = m.group(1).strip()
            if val and val != " ":
                notes = val
    return rating, notes
