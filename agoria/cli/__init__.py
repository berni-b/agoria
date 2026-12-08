from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from agoria.config import get_study_dir

app = typer.Typer(
    name="study",
    help="Agoria — a personal math self-study system.",
    no_args_is_help=True,
)

console = Console()


@app.command()
def init():
    """Scaffold a new content repo in STUDY_DIR."""
    import os
    from pathlib import Path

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

    console.print(f"[bold]Scaffolding content repo at[/bold] {path} …")
    # TODO: create directory structure, initialize git, write starter files
    console.print("[dim]not yet implemented[/dim]")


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
