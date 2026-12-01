import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

ACCOUNT_ID = 1
SCHEMA_PATH = Path(__file__).parent / "schema.sql"


def get_db_path() -> str:
    return os.environ.get("WELCOUNT_DB", "welcount.db")


def connect(path: str | Path) -> sqlite3.Connection:
    # isolation_level=None: no implicit transactions, we open them ourselves
    # with BEGIN IMMEDIATE where a read-then-write must be atomic.
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_PATH.read_text())
    conn.execute(
        "INSERT OR IGNORE INTO accounts (id, currency) VALUES (?, 'EUR')",
        (ACCOUNT_ID,),
    )


@contextmanager
def atomic(conn: sqlite3.Connection) -> Iterator[None]:
    """Like Django's transaction.atomic(), but takes the write lock up front.

    BEGIN IMMEDIATE locks the database for writing before we read anything,
    so a balance we check cannot change before we insert.
    """
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def get_db() -> Iterator[sqlite3.Connection]:
    """FastAPI dependency: one connection per request."""
    conn = connect(get_db_path())
    try:
        yield conn
    finally:
        conn.close()
