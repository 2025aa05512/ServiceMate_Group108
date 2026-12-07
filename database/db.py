import sqlite3
import os
from contextlib import contextmanager

DB_PATH = os.path.join(os.path.dirname(__file__), "servicemate.db")

@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_db():
    with open(os.path.join(os.path.dirname(__file__), "schema.sql"), "r") as f:
        schema = f.read()
    with get_connection() as conn:
        conn.executescript(schema)
    print("Database initialized successfully")