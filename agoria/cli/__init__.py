import subprocess
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from agoria.config import get_study_dir
from agoria.db import init_db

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
        console.print(f"  [green]created[/green]  concepts/concepts.yaml")

    gitignore = path / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(_CONTENT_GITIGNORE)
        console.print(f"  [green]created[/green]  .gitignore")

    # --- SQLite database ---
    init_db(path)
    console.print(f"  [green]created[/green]  study.db")

    # --- git ---
    git_dir = path / ".git"
    if not git_dir.exists():
        result = subprocess.run(
            ["git", "init", str(path)],
            capture_output=True, text=True
        )
        if result.returncode != 0:
            console.print(f"[red]git init failed:[/red] {result.stderr.strip()}")
            raise typer.Exit(1)
        console.print(f"  [green]created[/green]  .git/")

        subprocess.run(["git", "-C", str(path), "add", "."], capture_output=True)
        subprocess.run(
            ["git", "-C", str(path), "commit", "-m", "init: scaffold agoria content repo"],
            capture_output=True,
        )
        console.print(f"  [green]committed[/green] initial scaffold\n")
    else:
        console.print(f"  [dim]skipped[/dim]   git init (already a repo)\n")

    console.print("[bold green]Done.[/bold green] Start studying:\n")
    console.print(f"  study add-book   # add your first book")
    console.print(f"  study open       # launch a session\n")


@app.command()
def open(
    book: Optional[str] = typer.Argument(None, help="Book slug, e.g. 'lang'"),
    chapter: Optional[str] = typer.Argument(None, help="Chapter number, e.g. '3'"),
    exercise: Optional[str] = typer.Argument(None, help="Exercise number, e.g. '5'"),
):
    """Launch a session notebook, optionally at a specific book/chapter/exercise."""
    study_dir = get_study_dir()
    target = " → ".join(filter(None, [book, chapter and f"ch{chapter}", exercise and f"ex{exercise}"]))
    console.print(f"[bold]Opening session[/bold]{': ' + target if target else ''} …")
    # TODO: surface warm-up problem, generate dated session notebook, launch Jupyter
    console.print("[dim]not yet implemented[/dim]")


@app.command()
def close():
    """Commit the current session notebook to git."""
    study_dir = get_study_dir()
    console.print("[bold]Closing session[/bold] …")
    # TODO: find the most recent open session notebook, git commit it
    console.print("[dim]not yet implemented[/dim]")


@app.command()
def stats(
    weak: bool = typer.Option(False, "--weak", help="Show only weak spots (rating ≤ 2)"),
    book: Optional[str] = typer.Option(None, "--book", help="Filter by book slug"),
):
    """Show progress overview, optionally filtered to weak spots or a single book."""
    study_dir = get_study_dir()
    filters = []
    if weak:
        filters.append("weak spots")
    if book:
        filters.append(f"book={book}")
    label = ", ".join(filters) if filters else "all"
    console.print(f"[bold]Stats[/bold] ({label}) …")
    # TODO: query SQLite, render progress table
    console.print("[dim]not yet implemented[/dim]")


@app.command("add-book")
def add_book():
    """Add a new book to the content repo via AI-assisted TOC parsing."""
    study_dir = get_study_dir()
    console.print("[bold]Adding book[/bold] …")
    console.print("Paste the table of contents below. Press [bold]Ctrl+D[/bold] when done.\n")
    # TODO: read TOC from stdin, call Claude to parse into book YAML, write to books/
    console.print("[dim]not yet implemented[/dim]")


@app.command()
def review():
    """Open a targeted session focused on weak-spot problems."""
    study_dir = get_study_dir()
    console.print("[bold]Opening review session[/bold] …")
    # TODO: query SQLite for low-rated problems, generate review session notebook
    console.print("[dim]not yet implemented[/dim]")


@app.command()
def tag(
    problem: str = typer.Argument(..., help="Problem identifier, e.g. 'lang/ch3/ex5'"),
    concept: str = typer.Argument(..., help="Concept slug, e.g. 'induction'"),
):
    """Manually attach a concept tag to a problem."""
    study_dir = get_study_dir()
    console.print(f"Tagging [bold]{problem}[/bold] → [cyan]{concept}[/cyan] …")
    # TODO: validate problem exists, upsert into concept_tags table
    console.print("[dim]not yet implemented[/dim]")


@app.command()
def log(
    n: int = typer.Option(10, "--last", "-n", help="Number of sessions to show"),
):
    """Show recent session history."""
    study_dir = get_study_dir()
    console.print(f"[bold]Last {n} sessions[/bold]\n")
    # TODO: query SQLite sessions table, render table with rich
    console.print("[dim]not yet implemented[/dim]")
