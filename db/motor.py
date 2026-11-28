import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = Path(__file__).with_suffix(".sql").read_text(encoding="utf-8")


@contextmanager
def conectar(arquivo):
    db = sqlite3.connect(arquivo, timeout=10)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript(SCHEMA)
        with db:
            yield db
    finally:
        db.close()
