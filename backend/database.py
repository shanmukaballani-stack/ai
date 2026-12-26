"""SQLite connection handling and schema for pharmacy.db."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent.parent / "pharmacy.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS medicines (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT    NOT NULL COLLATE NOCASE,
    batch_no     TEXT    NOT NULL COLLATE NOCASE,
    category     TEXT    NOT NULL,
    manufacturer TEXT    NOT NULL DEFAULT '',
    expiry_date  TEXT    NOT NULL,
    quantity     INTEGER NOT NULL CHECK (quantity >= 0),
    unit_price   REAL    NOT NULL CHECK (unit_price > 0),
    UNIQUE (name, batch_no)
);

CREATE TABLE IF NOT EXISTS dispensings (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    medicine_id  INTEGER NOT NULL REFERENCES medicines(id) ON DELETE RESTRICT,
    quantity     INTEGER NOT NULL CHECK (quantity > 0),
    dispensed_at TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_medicines_expiry ON medicines(expiry_date);
"""


def db_path() -> str:
    return os.environ.get("PHARMACY_DB", str(DEFAULT_DB))


@contextmanager
def get_connection():
    """Yield a connection; commit on success, roll back on error, always close."""
    conn = sqlite3.connect(db_path(), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(SCHEMA)
