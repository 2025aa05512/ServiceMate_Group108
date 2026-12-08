import os
import sqlite3
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

DB_PATH = os.getenv("SERVICEMATE_DB_PATH", str(Path(__file__).with_name("servicemate.db")))
_active_transaction = ContextVar("active_transaction", default=None)


@contextmanager
def get_connection(*, write=False):
    existing = _active_transaction.get()
    if existing is not None:
        yield existing
        return

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    token = None
    try:
        if write:
            connection.execute("BEGIN IMMEDIATE")
            token = _active_transaction.set(connection)
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        if token is not None:
            _active_transaction.reset(token)
        connection.close()


def init_db():
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with get_connection() as connection:
        connection.executescript(schema)
