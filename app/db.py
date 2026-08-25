import os
import sqlite3
from contextlib import contextmanager

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.environ.get("LAB_DATA_DIR", os.path.join(BASE_DIR, "data"))
DB_PATH = os.environ.get("LAB_DB_PATH", os.path.join(DATA_DIR, "lab.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS test_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT    NOT NULL UNIQUE,
    name        TEXT    NOT NULL,
    unit        TEXT    NOT NULL DEFAULT '',
    normal_min  REAL,
    normal_max  REAL,
    warning_min REAL,
    warning_max REAL,
    is_enabled  INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS samples (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id          INTEGER NOT NULL REFERENCES test_items(id),
    sample_no        TEXT    NOT NULL,
    device_id        TEXT    NOT NULL DEFAULT '',
    value            REAL    NOT NULL,
    measured_at      TEXT,
    auto_conclusion  TEXT    NOT NULL,
    auto_basis       TEXT    NOT NULL,
    final_conclusion TEXT,
    review_reason    TEXT,
    reviewer         TEXT,
    reviewed_at      TEXT,
    review_status    TEXT    NOT NULL DEFAULT 'pending',
    created_at       TEXT    NOT NULL,
    UNIQUE(item_id, sample_no)
);

CREATE INDEX IF NOT EXISTS idx_samples_item ON samples(item_id);
CREATE INDEX IF NOT EXISTS idx_samples_auto_conclusion ON samples(auto_conclusion);

CREATE TABLE IF NOT EXISTS judgment_history (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    sample_id  INTEGER NOT NULL REFERENCES samples(id),
    event_type TEXT    NOT NULL,
    conclusion TEXT    NOT NULL,
    basis      TEXT    NOT NULL,
    operator   TEXT    NOT NULL,
    created_at TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_history_sample ON judgment_history(sample_id);
"""


def get_conn():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def db():
    conn = get_conn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with db() as conn:
        conn.executescript(SCHEMA)


def row_to_dict(row):
    return dict(row) if row is not None else None
