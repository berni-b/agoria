import subprocess
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

import yaml

from agoria.config import get_study_dir
from agoria.db import (
    create_session,
    get_conn,
    get_open_session,
    get_warm_up_problem,
    init_db,
    mark_session_committed,
    record_attempt,
    upsert_book,
)
from agoria.notebook import generate_review_notebook, generate_session_notebook, parse_reflections

app = typer.Typer(
    name="study",
    help="Agoria — a personal math self-study system.",
    no_args_is_help=True,
)

console = Console()


_CONCEPTS_STARTER = """\
# Concept vocabulary for this agoria content repo.
# Each entry: slug, label, optional description, optional prerequisites list.
# Grows incrementally as you study. Add entries via `study tag` or manually.
#
# Example:
# - slug: mathematical-induction
#   label: Mathematical Induction
#   description: A proof technique for statements about natural numbers.
#   prerequisites: [natural-numbers, well-ordering-principle]

concepts: []
"""

_CONTENT_GITIGNORE = """\
# SQLite write-ahead log artefacts
*.db-journal
*.db-wal
*.db-shm

# Jupyter checkpoint directories
.ipynb_checkpoints/

.DS_Store
"""


@app.command()
def init():
    """Scaffold a new content repo in STUDY_DIR."""
    import os

    raw = os.environ.get("STUDY_DIR")
    if not raw:
        console.print(
            "[red]Error:[/red] STUDY_DIR is not set.\n"
            "Set it first:\n\n"
            "  export STUDY_DIR=~/agoria-content"
        )
        raise typer.Exit(1)

    path = Path(raw).expanduser().resolve()

    if path.exists() and any(path.iterdir()):
        console.print(f"[yellow]Warning:[/yellow] {path} already exists and is not empty.")
        typer.confirm("Continue anyway?", abort=True)

    console.print(f"\n[bold]Scaffolding content repo at[/bold] {path}\n")

    # --- directories ---
    dirs = [
        path / "books",
        path / "content",
        path / "sessions",
        path / "concepts",
    ]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
        console.print(f"  [green]created[/green]  {d.relative_to(path)}/")

    # --- starter files ---
    concepts_file = path / "concepts" / "concepts.yaml"
    if not concepts_file.exists():
        concepts_file.write_text(_CONCEPTS_STARTER)
        console.print("  [green]created[/green]  concepts/concepts.yaml")

    gitignore = path / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(_CONTENT_GITIGNORE)
        console.print("  [green]created[/green]  .gitignore")

    # --- SQLite database ---
    init_db(path)
    console.print("  [green]created[/green]  study.db")

    # --- git ---
    git_dir = path / ".git"
    if not git_dir.exists():
        result = subprocess.run(["git", "init", str(path)], capture_output=True, text=True)
        if result.returncode != 0:
            console.print(f"[red]git init failed:[/red] {result.stderr.strip()}")
            raise typer.Exit(1)
        console.print("  [green]created[/green]  .git/")

        subprocess.run(["git", "-C", str(path), "add", "."], capture_output=True)
        subprocess.run(
            ["git", "-C", str(path), "commit", "-m", "init: scaffold agoria content repo"],
            capture_output=True,
        )
        console.print("  [green]committed[/green] initial scaffold\n")
    else:
        console.print("  [dim]skipped[/dim]   git init (already a repo)\n")

    console.print("[bold green]Done.[/bold green] Start studying:\n")
    console.print("  study add-book   # add your first book")
    console.print("  study open       # launch a session\n")


def _resolve_book_slug(study_dir: Path, query: str) -> Optional[str]:
    """Find a book slug in books/ whose filename contains query (case-insensitive)."""
    books_dir = study_dir / "books"
    if not books_dir.exists():
        return None
    for yaml_file in sorted(books_dir.glob("*.yaml")):
        if query.lower() in yaml_file.stem.lower():
            return yaml_file.stem
    return None


def _load_problem(study_dir: Path, book_slug: str, chapter: int, exercise: str) -> Optional[str]:
    """Read problem source text from content/{book_slug}/ch{chapter:02d}/ex{exercise}.md."""
    path = study_dir / "content" / book_slug / f"ch{chapter:02d}" / f"ex{exercise}.md"
    if not path.exists():
        return None
    raw = path.read_text()
    # Strip YAML frontmatter if present
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        return parts[2].strip() if len(parts) >= 3 else raw
    return raw.strip()


@app.command()
def open(
    book: Optional[str] = typer.Argument(None, help="Book slug or prefix, e.g. 'lang'"),
    chapter: Optional[str] = typer.Argument(None, help="Chapter number, e.g. '3'"),
    exercise: Optional[str] = typer.Argument(None, help="Exercise number, e.g. '5'"),
    no_warmup: bool = typer.Option(False, "--no-warmup", help="Skip warm-up suggestion"),
    jupyter: str = typer.Option(
        "jupyter lab", "--jupyter", envvar="AGORIA_JUPYTER", help="Jupyter command to use"
    ),
):
    """Launch a session notebook, optionally at a specific book/chapter/exercise."""
    study_dir = get_study_dir()

    # --- resolve book slug ---
    book_slug: Optional[str] = None
    chapter_int: Optional[int] = None

    if book:
        book_slug = _resolve_book_slug(study_dir, book)
        if not book_slug:
            console.print(f"[red]Error:[/red] No book matching '{book}' found in books/.")
            raise typer.Exit(1)

    if chapter:
        try:
            chapter_int = int(chapter)
        except ValueError:
            console.print(f"[red]Error:[/red] Chapter must be an integer, got '{chapter}'.")
            raise typer.Exit(1)

    # --- load problem text ---
    problem_text: Optional[str] = None
    if book_slug and chapter_int is not None and exercise:
        problem_text = _load_problem(study_dir, book_slug, chapter_int, exercise)
        if problem_text is None:
            console.print(
                f"[yellow]Note:[/yellow] No problem file found at "
                f"content/{book_slug}/ch{chapter_int:02d}/ex{exercise}.md — "
                "opening blank session."
            )

    # --- warm-up ---
    warm_up = None
    if not no_warmup:
        warm_up = get_warm_up_problem(study_dir)
        if warm_up:
            console.print(
                f"\n[yellow]Warm-up suggested:[/yellow] "
                f"[bold]{warm_up['slug']}[/bold] "
                f"(previous rating: {warm_up['rating']}/5)\n"
            )
            include = typer.confirm("Include warm-up at the top of this session?", default=True)
            if not include:
                warm_up = None

    # --- generate notebook ---
    nb_path = generate_session_notebook(
        study_dir,
        book_slug=book_slug,
        chapter=chapter_int,
        exercise=exercise,
        problem_text=problem_text,
        warm_up_slug=warm_up["slug"] if warm_up else None,
        warm_up_text=warm_up["source"] if warm_up else None,
        warm_up_rating=warm_up["rating"] if warm_up else None,
    )

    # --- record session in DB ---
    create_session(
        study_dir,
        notebook_path=str(nb_path),
        book_slug=book_slug,
        chapter=chapter_int,
    )

    target = " → ".join(
        filter(
            None,
            [
                book_slug,
                chapter_int is not None and f"ch{chapter_int}",
                exercise and f"ex{exercise}",
            ],
        )
    )
    console.print(
        f"\n[bold green]Session ready[/bold green]{': ' + target if target else ''}\n  {nb_path}\n"
    )

    # --- launch Jupyter ---
    jupyter_cmd = jupyter.split() + [str(nb_path)]
    subprocess.run(jupyter_cmd)


@app.command()
def close():
    """Commit the current session notebook to git."""
    study_dir = get_study_dir()

    session = get_open_session(study_dir)
    if not session:
        console.print("[yellow]No open session to close.[/yellow]")
        return

    nb_path = Path(session["notebook_path"])
    if not nb_path.exists():
        console.print(f"[red]Error:[/red] Notebook not found: {nb_path}")
        raise typer.Exit(1)

    msg_parts = [f"session: {session['date']}"]
    if session["book_slug"]:
        msg_parts.append(session["book_slug"])
    if session["chapter"]:
        msg_parts.append(f"ch{session['chapter']}")
    commit_msg = " ".join(msg_parts)

    result = subprocess.run(
        ["git", "-C", str(study_dir), "add", str(nb_path)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        console.print(f"[red]git add failed:[/red] {result.stderr.strip()}")
        raise typer.Exit(1)

    result = subprocess.run(
        ["git", "-C", str(study_dir), "commit", "-m", commit_msg],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        console.print(f"[red]git commit failed:[/red] {result.stderr.strip()}")
        raise typer.Exit(1)

    mark_session_committed(study_dir, session["id"])

    # Parse reflection tables and record attempts
    reflections = parse_reflections(nb_path)
    recorded = 0
    for ref in reflections:
        if ref.get("problem_slug") and ref.get("rating") is not None:
            record_attempt(
                study_dir,
                problem_slug=ref["problem_slug"],
                session_id=session["id"],
                rating=ref["rating"],
                notes=ref.get("notes"),
                hints_used=ref.get("hints_used", 0),
            )
            recorded += 1

    console.print(f"[bold green]Session closed:[/bold green] {commit_msg}")
    console.print(f"  {nb_path.name}")
    if recorded:
        console.print(f"  {recorded} attempt(s) recorded")


@app.command()
def stats(
    weak: bool = typer.Option(False, "--weak", help="Show only weak spots (rating ≤ 2)"),
    book: Optional[str] = typer.Option(None, "--book", help="Filter by book slug"),
):
    """Show progress overview, optionally filtered to weak spots or a single book."""
    study_dir = get_study_dir()

    where_clauses = []
    having_clauses = []
    params: list = []

    if book:
        book_slug = _resolve_book_slug(study_dir, book)
        where_clauses.append("p.book_slug = ?")
        params.append(book_slug or book)

    where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

    if weak:
        having_clauses.append("AVG(a.rating) IS NOT NULL AND AVG(a.rating) <= 2")

    having_sql = ("HAVING " + " AND ".join(having_clauses)) if having_clauses else ""

    query = f"""
        SELECT
            p.slug,
            p.book_slug,
            p.chapter,
            COUNT(a.id)                         AS attempt_count,
            ROUND(AVG(a.rating), 1)             AS avg_rating,
            COALESCE(SUM(a.hints_used), 0)      AS total_hints,
            MAX(a.completed_at)                 AS last_attempted
        FROM problems p
        LEFT JOIN attempts a ON a.problem_slug = p.slug
        {where_sql}
        GROUP BY p.slug
        {having_sql}
        ORDER BY
            CASE WHEN MAX(a.completed_at) IS NULL THEN 1 ELSE 0 END,
            MAX(a.completed_at) DESC
    """

    with get_conn(study_dir) as conn:
        rows = conn.execute(query, params).fetchall()

    if not rows:
        console.print("[dim]No problems match. Work some exercises first.[/dim]")
        return

    table = Table(title="Progress", show_header=True, header_style="bold")
    table.add_column("Problem", no_wrap=True, min_width=22)
    table.add_column("Book")
    table.add_column("Ch", justify="right")
    table.add_column("Attempts", justify="right")
    table.add_column("Avg Rating", justify="right")
    table.add_column("Hints", justify="right")
    table.add_column("Last Attempted")

    for row in rows:
        rating = row["avg_rating"]
        if rating is None:
            rating_str = "[dim]—[/dim]"
        elif rating <= 2:
            rating_str = f"[red]{rating}[/red]"
        elif rating <= 3:
            rating_str = f"[yellow]{rating}[/yellow]"
        else:
            rating_str = f"[green]{rating}[/green]"

        last = (row["last_attempted"] or "")[:10] or "—"

        table.add_row(
            row["slug"],
            row["book_slug"] or "—",
            str(row["chapter"]) if row["chapter"] else "—",
            str(row["attempt_count"]),
            rating_str,
            str(row["total_hints"]),
            last,
        )

    console.print(table)


_TOC_SYSTEM = """\
You are a precise data-extraction assistant. The user will paste a table of contents
from a mathematics or logic textbook. Your job is to convert it into a YAML document
that follows this exact schema:

slug: <lowercase-hyphenated-identifier, e.g. "lang-basic-mathematics">
title: <full book title>
author: <author full name>
chapters:
  - number: <integer>
    title: <chapter title>
    sections:
      - number: <integer>
        title: <section title>
        exercises: <integer or null if unknown>

Rules:
- Infer the slug from author surname + short title (e.g. "cummings-proofs").
- Include ALL chapters and sections visible in the TOC.
- If exercise counts are not listed in the TOC, set exercises to null.
- Output ONLY the YAML — no explanation, no markdown fences, no extra text.
"""


@app.command("add-book")
def add_book():
    """Add a new book to the content repo via AI-assisted TOC parsing."""

    from agoria.ai import call
    from agoria.config import get_anthropic_key

    study_dir = get_study_dir()
    get_anthropic_key()  # fail fast if key is missing

    console.print("[bold]Adding book[/bold]\n")
    console.print(
        "Paste the table of contents, then press [bold]Ctrl+D[/bold] (or Ctrl+Z on Windows).\n"
    )

    toc = sys.stdin.read().strip()
    if not toc:
        console.print("[red]Error:[/red] No input received.")
        raise typer.Exit(1)

    console.print("\n[dim]Parsing with Claude…[/dim]")

    raw_yaml = call(
        system=_TOC_SYSTEM,
        messages=[{"role": "user", "content": toc}],
    )

    # validate it parses as YAML before writing
    try:
        data = yaml.safe_load(raw_yaml)
    except yaml.YAMLError as e:
        console.print(f"[red]Error:[/red] Claude returned invalid YAML:\n{e}")
        raise typer.Exit(1)

    slug = data.get("slug")
    if not slug:
        console.print("[red]Error:[/red] Parsed YAML has no 'slug' field.")
        raise typer.Exit(1)

    # preview
    title = data.get("title", slug)
    author = data.get("author", "unknown")
    n_chapters = len(data.get("chapters", []))
    console.print(f"\n  [bold]{title}[/bold] — {author}")
    console.print(f"  {n_chapters} chapter(s) parsed")
    console.print(f"  slug: [cyan]{slug}[/cyan]\n")

    out_path = study_dir / "books" / f"{slug}.yaml"
    if out_path.exists():
        typer.confirm(f"{out_path.name} already exists. Overwrite?", abort=True)

    out_path.write_text(raw_yaml)
    console.print(f"[green]Saved[/green] books/{slug}.yaml")

    # Keep the DB in sync
    with get_conn(study_dir) as conn:
        upsert_book(conn, slug, data.get("title", slug), data.get("author"))
    console.print("[green]Registered[/green] in study.db\n")

    console.print(
        f"Next: add exercises under [bold]content/{slug}/[/bold] "
        "or run [bold]study open[/bold] to start."
    )


@app.command()
def review(
    limit: int = typer.Option(5, "--limit", "-l", help="Max number of weak problems to include"),
    jupyter: str = typer.Option(
        "jupyter lab", "--jupyter", envvar="AGORIA_JUPYTER", help="Jupyter command to use"
    ),
):
    """Open a targeted session focused on weak-spot problems."""
    study_dir = get_study_dir()

    with get_conn(study_dir) as conn:
        rows = conn.execute(
            """
            SELECT p.slug, p.source, p.book_slug, p.chapter, p.number,
                   ROUND(AVG(a.rating), 1) AS avg_rating,
                   SUM(a.hints_used)        AS total_hints
            FROM attempts a
            JOIN problems p ON p.slug = a.problem_slug
            WHERE a.rating IS NOT NULL AND a.rating <= 2
            GROUP BY p.slug
            ORDER BY AVG(a.rating) ASC, SUM(a.hints_used) DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    if not rows:
        console.print("[bold green]No weak spots found.[/bold green] Keep studying!")
        return

    console.print(f"\n[bold]Review session[/bold] — {len(rows)} weak problem(s):\n")
    for row in rows:
        console.print(f"  [red]•[/red] [bold]{row['slug']}[/bold]  avg {row['avg_rating']}/5")

    nb_path = generate_review_notebook(study_dir, [dict(r) for r in rows])

    top = rows[0]
    create_session(
        study_dir,
        notebook_path=str(nb_path),
        book_slug=top["book_slug"],
        chapter=top["chapter"],
    )

    console.print(f"\n[bold green]Review notebook ready:[/bold green]\n  {nb_path}\n")
    subprocess.run(jupyter.split() + [str(nb_path)])


@app.command()
def tag(
    problem: str = typer.Argument(..., help="Problem identifier, e.g. 'lang/ch3/ex5'"),
    concept: str = typer.Argument(..., help="Concept slug, e.g. 'mathematical-induction'"),
):
    """Manually attach a concept tag to a problem."""
    study_dir = get_study_dir()

    with get_conn(study_dir) as conn:
        exists = conn.execute("SELECT slug FROM problems WHERE slug = ?", (problem,)).fetchone()
        if not exists:
            console.print(
                f"[red]Error:[/red] Problem [bold]{problem}[/bold] not found in DB.\n"
                "Open a session that includes this problem first so it gets registered."
            )
            raise typer.Exit(1)

        # Upsert concept vocab entry (auto-label from slug)
        label = concept.replace("-", " ").title()
        conn.execute(
            "INSERT OR IGNORE INTO concept_vocab (slug, label) VALUES (?, ?)",
            (concept, label),
        )

        # Upsert the tag (manual source)
        conn.execute(
            "INSERT OR IGNORE INTO concept_tags (problem_slug, concept_slug, source)"
            " VALUES (?, ?, 'manual')",
            (problem, concept),
        )

    console.print(f"Tagged [bold]{problem}[/bold] → [cyan]{concept}[/cyan]")


@app.command()
def log(
    n: int = typer.Option(10, "--last", "-n", help="Number of sessions to show"),
):
    """Show recent session history."""
    study_dir = get_study_dir()

    with get_conn(study_dir) as conn:
        rows = conn.execute(
            """
            SELECT
                s.id,
                s.date,
                s.book_slug,
                s.chapter,
                s.notebook_path,
                s.committed,
                COUNT(a.id) AS attempts
            FROM sessions s
            LEFT JOIN attempts a ON a.session_id = s.id
            GROUP BY s.id
            ORDER BY s.created_at DESC
            LIMIT ?
            """,
            (n,),
        ).fetchall()

    if not rows:
        console.print("[dim]No sessions yet. Run [bold]study open[/bold] to start.[/dim]")
        return

    table = Table(
        title=f"Last {min(n, len(rows))} session(s)", show_header=True, header_style="bold"
    )
    table.add_column("Date")
    table.add_column("Book")
    table.add_column("Ch", justify="right")
    table.add_column("Attempts", justify="right")
    table.add_column("Status")
    table.add_column("Notebook")

    for row in rows:
        status = "[green]committed[/green]" if row["committed"] else "[yellow]open[/yellow]"
        nb_name = Path(row["notebook_path"]).name if row["notebook_path"] else "—"
        table.add_row(
            row["date"] or "—",
            row["book_slug"] or "—",
            str(row["chapter"]) if row["chapter"] else "—",
            str(row["attempts"]),
            status,
            nb_name,
        )

    console.print(table)
