import os
from pathlib import Path

import typer


def get_study_dir() -> Path:
    """Return the content repo path from STUDY_DIR, or abort with a helpful message."""
    raw = os.environ.get("STUDY_DIR")
    if not raw:
        typer.echo(
            "Error: STUDY_DIR is not set.\n"
            "Point it at your agoria content repo:\n\n"
            "  export STUDY_DIR=~/agoria-content\n",
            err=True,
        )
        raise typer.Exit(1)
    path = Path(raw).expanduser().resolve()
    if not path.exists():
        typer.echo(
            f"Error: STUDY_DIR={path} does not exist.\n"
            "Run 'study init' to scaffold a new content repo there.\n",
            err=True,
        )
        raise typer.Exit(1)
    return path


def get_anthropic_key() -> str:
    """Return the Anthropic API key, or abort with a helpful message."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        typer.echo(
            "Error: ANTHROPIC_API_KEY is not set.\n"
            "Set it in your shell profile:\n\n"
            "  export ANTHROPIC_API_KEY=your_key_here\n",
            err=True,
        )
        raise typer.Exit(1)
    return key
