import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Generator, Optional

DB_FILENAME = "study.db"

SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS books (
    slug        TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    author      TEXT,
    created_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS sessions (
    id              INTEGER PRIMARY KEY,
    date            TEXT NOT NULL,
    book_slug       TEXT REFERENCES books(slug),
    chapter         INTEGER,
    notebook_path   TEXT,
    committed       INTEGER DEFAULT 0,
    created_at      TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS problems (
    slug        TEXT PRIMARY KEY,         -- e.g. "lang/ch3/ex5"
    book_slug   TEXT REFERENCES books(slug),
    chapter     INTEGER,
    section     INTEGER,
    number      INTEGER,
    source      TEXT,                     -- problem text (Markdown+LaTeX)
    difficulty  INTEGER DEFAULT 1,        -- 1–5
    created_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS attempts (
    id              INTEGER PRIMARY KEY,
    problem_slug    TEXT NOT NULL REFERENCES problems(slug),
    session_id      INTEGER REFERENCES sessions(id),
    hints_used      INTEGER DEFAULT 0,
    rating          INTEGER,              -- 1–5 self-rating
    unlocked        INTEGER DEFAULT 0,    -- 1 if user triggered %%unlock
    notes           TEXT,
    completed_at    TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS concept_vocab (
    slug            TEXT PRIMARY KEY,
    label           TEXT NOT NULL,
    description     TEXT,
    prerequisites   TEXT DEFAULT '[]'     -- JSON array of slugs
);

CREATE TABLE IF NOT EXISTS concept_tags (
    problem_slug    TEXT NOT NULL REFERENCES problems(slug),
    concept_slug    TEXT NOT NULL REFERENCES concept_vocab(slug),
    source          TEXT DEFAULT 'ai',    -- 'ai' or 'manual'
    created_at      TEXT DEFAULT (datetime('now')),
    PRIMARY KEY (problem_slug, concept_slug)
);

CREATE INDEX IF NOT EXISTS idx_attempts_problem ON attempts(problem_slug);
CREATE INDEX IF NOT EXISTS idx_attempts_session ON attempts(session_id);
CREATE INDEX IF NOT EXISTS idx_concept_tags_concept ON concept_tags(concept_slug);
"""


def init_db(study_dir: Path) -> None:
    """Create study.db in study_dir and apply the full schema."""
    db_path = study_dir / DB_FILENAME
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def get_warm_up_problem(study_dir: Path) -> Optional[sqlite3.Row]:
    """Return the oldest low-rated problem (rating ≤ 2) for warm-up, or None."""
    with get_conn(study_dir) as conn:
        return conn.execute(
            """
            SELECT p.slug, p.source, p.book_slug, p.chapter, p.number,
                   a.rating, a.hints_used
            FROM attempts a
            JOIN problems p ON p.slug = a.problem_slug
            WHERE a.rating IS NOT NULL AND a.rating <= 2
            ORDER BY a.completed_at ASC
            LIMIT 1
            """
        ).fetchone()


def get_open_session(study_dir: Path) -> Optional[sqlite3.Row]:
    """Return the most recent uncommitted session, or None."""
    with get_conn(study_dir) as conn:
        return conn.execute(
            """
            SELECT id, notebook_path, date, book_slug, chapter
            FROM sessions
            WHERE committed = 0
            ORDER BY created_at DESC
            LIMIT 1
            """
        ).fetchone()


def upsert_problem(conn: sqlite3.Connection, slug: str) -> None:
    """Ensure a problem row exists, deriving book_slug and chapter from the slug."""
    parts = slug.split("/")
    book_slug = parts[0] if parts else None
    chapter = None
    if len(parts) > 1 and parts[1].startswith("ch"):
        try:
            chapter = int(parts[1][2:])
        except ValueError:
            pass
    # Only link to book if it already exists (avoid FK failure on unknown books)
    if book_slug:
        exists = conn.execute("SELECT 1 FROM books WHERE slug = ?", (book_slug,)).fetchone()
        if not exists:
            book_slug = None
    conn.execute(
        "INSERT OR IGNORE INTO problems (slug, book_slug, chapter) VALUES (?, ?, ?)",
        (slug, book_slug, chapter),
    )


def record_attempt(
    study_dir: Path,
    *,
    problem_slug: str,
    session_id: int,
    rating: Optional[int] = None,
    notes: Optional[str] = None,
    hints_used: int = 0,
) -> int:
    """Record a problem attempt. Auto-creates the problem row if needed. Returns attempt id."""
    with get_conn(study_dir) as conn:
        upsert_problem(conn, problem_slug)
        cur = conn.execute(
            "INSERT INTO attempts (problem_slug, session_id, rating, notes, hints_used)"
            " VALUES (?, ?, ?, ?, ?)",
            (problem_slug, session_id, rating, notes, hints_used),
        )
        return cur.lastrowid


def mark_session_committed(study_dir: Path, session_id: int) -> None:
    """Set committed = 1 for the given session."""
    with get_conn(study_dir) as conn:
        conn.execute("UPDATE sessions SET committed = 1 WHERE id = ?", (session_id,))


def upsert_book(conn: sqlite3.Connection, slug: str, title: str, author: Optional[str]) -> None:
    """Insert or ignore a book record."""
    conn.execute(
        "INSERT OR IGNORE INTO books (slug, title, author) VALUES (?, ?, ?)",
        (slug, title, author),
    )


def create_session(
    study_dir: Path,
    *,
    notebook_path: str,
    book_slug: Optional[str] = None,
    chapter: Optional[int] = None,
) -> int:
    """Insert a new session row and return its id.

    If book_slug is provided and not yet in the DB, reads the YAML and upserts it.
    """
    with get_conn(study_dir) as conn:
        if book_slug:
            existing = conn.execute(
                "SELECT slug FROM books WHERE slug = ?", (book_slug,)
            ).fetchone()
            if not existing:
                # Read from YAML as fallback
                yaml_path = study_dir / "books" / f"{book_slug}.yaml"
                if yaml_path.exists():
                    import yaml as _yaml

                    data = _yaml.safe_load(yaml_path.read_text())
                    upsert_book(conn, book_slug, data.get("title", book_slug), data.get("author"))

        cur = conn.execute(
            """
            INSERT INTO sessions (date, book_slug, chapter, notebook_path)
            VALUES (?, ?, ?, ?)
            """,
            (date.today().isoformat(), book_slug, chapter, notebook_path),
        )
        return cur.lastrowid


@contextmanager
def get_conn(study_dir: Path) -> Generator[sqlite3.Connection, None, None]:
    """Yield a SQLite connection with row_factory, WAL mode, and FK enforcement."""
    db_path = study_dir / DB_FILENAME
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
