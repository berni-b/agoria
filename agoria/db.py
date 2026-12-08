import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator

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
