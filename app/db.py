import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "lab_thresholds.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT,
    unit TEXT,
    normal_min REAL NOT NULL,
    normal_max REAL NOT NULL,
    warning_min REAL NOT NULL,
    warning_max REAL NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL REFERENCES items(id),
    sample_no TEXT NOT NULL,
    value REAL NOT NULL,
    auto_conclusion TEXT NOT NULL,
    auto_basis TEXT NOT NULL,
    rule_snapshot TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    final_conclusion TEXT,
    reviewer TEXT,
    review_reason TEXT,
    reviewed_at TEXT,
    created_at TEXT NOT NULL,
    UNIQUE (item_id, sample_no)
);

CREATE TABLE IF NOT EXISTS judgment_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sample_id INTEGER NOT NULL REFERENCES samples(id),
    action TEXT NOT NULL,
    from_conclusion TEXT,
    to_conclusion TEXT NOT NULL,
    basis TEXT NOT NULL,
    operator TEXT,
    reason TEXT,
    created_at TEXT NOT NULL
);
"""


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)


# ---------- items ----------

def create_item(data: Dict[str, Any]) -> Dict[str, Any]:
    ts = now()
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT INTO items
               (code, name, category, unit, normal_min, normal_max,
                warning_min, warning_max, enabled, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                data["code"], data["name"], data.get("category"), data.get("unit"),
                data["normal_min"], data["normal_max"],
                data["warning_min"], data["warning_max"],
                1 if data.get("enabled", True) else 0, ts, ts,
            ),
        )
        return get_item(cur.lastrowid, conn)


def get_item(item_id: int, conn: Optional[sqlite3.Connection] = None) -> Optional[Dict[str, Any]]:
    own = conn is None
    conn = conn or get_conn()
    try:
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        return dict(row) if row else None
    finally:
        if own:
            conn.close()


def get_item_by_code(code: str) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM items WHERE code = ?", (code,)).fetchone()
        return dict(row) if row else None


def list_items(enabled: Optional[bool] = None) -> List[Dict[str, Any]]:
    sql = "SELECT * FROM items"
    params: List[Any] = []
    if enabled is not None:
        sql += " WHERE enabled = ?"
        params.append(1 if enabled else 0)
    sql += " ORDER BY id"
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def update_item(item_id: int, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not data:
        return get_item(item_id)
    fields = ", ".join(f"{k} = ?" for k in data)
    params = list(data.values())
    fields += ", updated_at = ?"
    params.append(now())
    params.append(item_id)
    with get_conn() as conn:
        cur = conn.execute(f"UPDATE items SET {fields} WHERE id = ?", params)
        if cur.rowcount == 0:
            return None
        return get_item(item_id, conn)


# ---------- samples ----------

def create_sample(data: Dict[str, Any]) -> Dict[str, Any]:
    ts = now()
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT INTO samples
               (item_id, sample_no, value, auto_conclusion, auto_basis,
                rule_snapshot, status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)""",
            (
                data["item_id"], data["sample_no"], data["value"],
                data["auto_conclusion"], data["auto_basis"],
                json.dumps(data["rule_snapshot"], ensure_ascii=False), ts,
            ),
        )
        sample_id = cur.lastrowid
        conn.execute(
            """INSERT INTO judgment_history
               (sample_id, action, from_conclusion, to_conclusion, basis, operator, created_at)
               VALUES (?, 'auto_judge', NULL, ?, ?, 'system', ?)""",
            (sample_id, data["auto_conclusion"], data["auto_basis"], ts),
        )
        return get_sample(sample_id, conn)


def get_sample(sample_id: int, conn: Optional[sqlite3.Connection] = None) -> Optional[Dict[str, Any]]:
    own = conn is None
    conn = conn or get_conn()
    try:
        row = conn.execute("SELECT * FROM samples WHERE id = ?", (sample_id,)).fetchone()
        if not row:
            return None
        sample = dict(row)
        sample["rule_snapshot"] = json.loads(sample["rule_snapshot"])
        return sample
    finally:
        if own:
            conn.close()


def list_samples(item_id: Optional[int] = None,
                 conclusion: Optional[str] = None,
                 status: Optional[str] = None) -> List[Dict[str, Any]]:
    sql = "SELECT * FROM samples WHERE 1 = 1"
    params: List[Any] = []
    if item_id is not None:
        sql += " AND item_id = ?"
        params.append(item_id)
    if conclusion is not None:
        sql += " AND COALESCE(final_conclusion, auto_conclusion) = ?"
        params.append(conclusion)
    if status is not None:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY id DESC"
    with get_conn() as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    for r in rows:
        r["rule_snapshot"] = json.loads(r["rule_snapshot"])
    return rows


def review_sample(sample_id: int, final_conclusion: str,
                  reviewer: str, reason: str) -> Optional[Dict[str, Any]]:
    ts = now()
    with get_conn() as conn:
        sample = get_sample(sample_id, conn)
        if not sample:
            return None
        current = sample["final_conclusion"] or sample["auto_conclusion"]
        conn.execute(
            """UPDATE samples
               SET status = 'reviewed', final_conclusion = ?,
                   reviewer = ?, review_reason = ?, reviewed_at = ?
               WHERE id = ?""",
            (final_conclusion, reviewer, reason, ts, sample_id),
        )
        conn.execute(
            """INSERT INTO judgment_history
               (sample_id, action, from_conclusion, to_conclusion, basis, operator, reason, created_at)
               VALUES (?, 'manual_review', ?, ?, ?, ?, ?, ?)""",
            (sample_id, current, final_conclusion,
             f"人工复核：{reviewer} 将 {current} 判定为 {final_conclusion}",
             reviewer, reason, ts),
        )
        return get_sample(sample_id, conn)


def get_history(sample_id: int) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM judgment_history WHERE sample_id = ? ORDER BY id",
            (sample_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def list_abnormal_by_item(item_id: int) -> List[Dict[str, Any]]:
    sql = """SELECT * FROM samples
             WHERE item_id = ?
               AND COALESCE(final_conclusion, auto_conclusion) IN ('warning', 'critical')
             ORDER BY CASE COALESCE(final_conclusion, auto_conclusion)
                          WHEN 'critical' THEN 0 ELSE 1 END, id DESC"""
    with get_conn() as conn:
        rows = [dict(r) for r in conn.execute(sql, (item_id,)).fetchall()]
    for r in rows:
        r["rule_snapshot"] = json.loads(r["rule_snapshot"])
    return rows
