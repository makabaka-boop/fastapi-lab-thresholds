"""SQLite 连接与建表逻辑。

数据库默认位于项目下的 data/lab.db，可通过环境变量 LAB_DB_PATH 覆盖。
"""
import os
import sqlite3
from contextlib import contextmanager

# 默认数据库路径：<project>/data/lab.db，可用 LAB_DB_PATH 覆盖
_DEFAULT_DB = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "lab.db"
)
DB_PATH = os.environ.get("LAB_DB_PATH", _DEFAULT_DB)


def _connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def get_conn():
    """提供一个自动提交/回滚并关闭的连接上下文。"""
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# 检测项目表：name 唯一；范围字段允许为空表示该侧不设边界
SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL UNIQUE,
    unit          TEXT    NOT NULL DEFAULT '',
    normal_low    REAL,
    normal_high   REAL,
    warning_low   REAL,
    warning_high  REAL,
    enabled       INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT    NOT NULL,
    updated_at    TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS samples (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id           INTEGER NOT NULL REFERENCES items(id),
    sample_no         TEXT,
    device            TEXT,
    value             REAL    NOT NULL,
    auto_conclusion   TEXT    NOT NULL,
    auto_basis        TEXT    NOT NULL,
    final_conclusion  TEXT    NOT NULL,
    reviewed          INTEGER NOT NULL DEFAULT 0,
    reviewer          TEXT,
    review_reason     TEXT,
    created_at        TEXT    NOT NULL,
    reviewed_at       TEXT
);

CREATE INDEX IF NOT EXISTS idx_samples_item ON samples(item_id);
CREATE INDEX IF NOT EXISTS idx_samples_final ON samples(final_conclusion);
"""


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)
