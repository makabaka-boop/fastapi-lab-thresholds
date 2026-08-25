"""FastAPI 应用：检测项目、阈值规则、样本判定与人工复核统一管理。

启动：python3 -m uvicorn app.main:app --host 0.0.0.0 --port 18121
文档：http://127.0.0.1:18121/docs
"""
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import RedirectResponse

from . import db
from .judge import CONCLUSIONS, judge
from .schemas import (
    ItemCreate,
    ItemOut,
    ItemUpdate,
    ReviewIn,
    SampleCreate,
    SampleOut,
)

app = FastAPI(
    title="实验指标阈值校验服务",
    description="配置检测项目与阈值规则，录入样本结果并自动判定 normal/warning/critical，支持人工复核与异常查询。",
    version="1.0.0",
)


@app.on_event("startup")
def _startup():
    db.init_db()


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _item_row_to_out(row) -> dict:
    d = dict(row)
    d["enabled"] = bool(d["enabled"])
    return d


def _sample_row_to_out(row) -> dict:
    d = dict(row)
    d["reviewed"] = bool(d["reviewed"])
    return d


def _get_item(conn, item_id: int):
    row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"检测项目 {item_id} 不存在")
    return row


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/docs")


@app.get("/health")
def health():
    return {"status": "ok", "db_path": db.DB_PATH}


# ---------------------------------------------------------------- 检测项目维护
@app.post("/items", response_model=ItemOut, status_code=201, summary="新建检测项目")
def create_item(payload: ItemCreate):
    now = _now()
    with db.get_conn() as conn:
        exists = conn.execute(
            "SELECT 1 FROM items WHERE name = ?", (payload.name,)
        ).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail=f"项目名称已存在：{payload.name}")
        cur = conn.execute(
            """INSERT INTO items
               (name, unit, normal_low, normal_high, warning_low, warning_high,
                enabled, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                payload.name,
                payload.unit,
                payload.normal_low,
                payload.normal_high,
                payload.warning_low,
                payload.warning_high,
                int(payload.enabled),
                now,
                now,
            ),
        )
        row = _get_item(conn, cur.lastrowid)
        return _item_row_to_out(row)


@app.get("/items", response_model=List[ItemOut], summary="查询检测项目列表")
def list_items(enabled: Optional[bool] = Query(None, description="按启用状态过滤")):
    with db.get_conn() as conn:
        if enabled is None:
            rows = conn.execute("SELECT * FROM items ORDER BY id").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM items WHERE enabled = ? ORDER BY id", (int(enabled),)
            ).fetchall()
        return [_item_row_to_out(r) for r in rows]


@app.get("/items/{item_id}", response_model=ItemOut, summary="查询单个检测项目")
def get_item(item_id: int):
    with db.get_conn() as conn:
        return _item_row_to_out(_get_item(conn, item_id))


@app.patch("/items/{item_id}", response_model=ItemOut, summary="调整规则/启用状态")
def update_item(item_id: int, payload: ItemUpdate):
    fields = payload.model_dump(exclude_unset=True)
    with db.get_conn() as conn:
        current = dict(_get_item(conn, item_id))
        merged = {**current, **fields}
        # 校验合并后的范围一致性
        for lo, hi, label in (
            (merged["normal_low"], merged["normal_high"], "正常"),
            (merged["warning_low"], merged["warning_high"], "警戒"),
        ):
            if lo is not None and hi is not None and lo > hi:
                raise HTTPException(status_code=422, detail=f"{label}范围下界不能大于上界")
        # 警戒带须包含正常带（与新建时保持同一约束）
        if merged["warning_low"] is not None and merged["normal_low"] is not None:
            if merged["warning_low"] > merged["normal_low"]:
                raise HTTPException(status_code=422, detail="警戒范围下界应不高于正常范围下界")
        if merged["warning_high"] is not None and merged["normal_high"] is not None:
            if merged["warning_high"] < merged["normal_high"]:
                raise HTTPException(status_code=422, detail="警戒范围上界应不低于正常范围上界")
        if not fields:
            return _item_row_to_out(_get_item(conn, item_id))
        if "enabled" in fields:
            fields["enabled"] = int(bool(fields["enabled"]))
        fields["updated_at"] = _now()
        sets = ", ".join(f"{k} = ?" for k in fields)
        conn.execute(
            f"UPDATE items SET {sets} WHERE id = ?", (*fields.values(), item_id)
        )
        return _item_row_to_out(_get_item(conn, item_id))


# ---------------------------------------------------------------- 样本录入与判定
@app.post("/samples", response_model=SampleOut, status_code=201, summary="录入样本结果并自动判定")
def create_sample(payload: SampleCreate):
    now = _now()
    with db.get_conn() as conn:
        item = _get_item(conn, payload.item_id)
        if not item["enabled"]:
            raise HTTPException(
                status_code=400, detail=f"检测项目「{item['name']}」已停用，无法录入"
            )
        conclusion, basis = judge(payload.value, dict(item))
        cur = conn.execute(
            """INSERT INTO samples
               (item_id, sample_no, device, value, auto_conclusion, auto_basis,
                final_conclusion, reviewed, created_at)
               VALUES (?,?,?,?,?,?,?,0,?)""",
            (
                payload.item_id,
                payload.sample_no,
                payload.device,
                payload.value,
                conclusion,
                basis,
                conclusion,  # 初始最终结论 = 自动结论
                now,
            ),
        )
        return _fetch_sample(conn, cur.lastrowid)


def _fetch_sample(conn, sample_id: int) -> dict:
    row = conn.execute(
        """SELECT s.*, i.name AS item_name
           FROM samples s JOIN items i ON i.id = s.item_id
           WHERE s.id = ?""",
        (sample_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"样本 {sample_id} 不存在")
    return _sample_row_to_out(row)


@app.get("/samples/{sample_id}", response_model=SampleOut, summary="查看单个样本判定历史")
def get_sample(sample_id: int):
    with db.get_conn() as conn:
        return _fetch_sample(conn, sample_id)


@app.post("/samples/{sample_id}/review", response_model=SampleOut, summary="人工复核")
def review_sample(sample_id: int, payload: ReviewIn):
    if payload.final_conclusion not in CONCLUSIONS:
        raise HTTPException(
            status_code=422,
            detail=f"最终结论必须是 {CONCLUSIONS} 之一",
        )
    with db.get_conn() as conn:
        current = conn.execute(
            "SELECT * FROM samples WHERE id = ?", (sample_id,)
        ).fetchone()
        if current is None:
            raise HTTPException(status_code=404, detail=f"样本 {sample_id} 不存在")
        # 改动结论必须有原因（schema 已强制 reason 非空，这里再兜底提示）
        conn.execute(
            """UPDATE samples
               SET final_conclusion = ?, reviewed = 1, reviewer = ?,
                   review_reason = ?, reviewed_at = ?
               WHERE id = ?""",
            (
                payload.final_conclusion,
                payload.reviewer,
                payload.reason,
                _now(),
                sample_id,
            ),
        )
        return _fetch_sample(conn, sample_id)


# ---------------------------------------------------------------- 查询
@app.get("/items/{item_id}/samples", response_model=List[SampleOut], summary="按项目查询样本/异常结果")
def list_item_samples(
    item_id: int,
    conclusion: Optional[str] = Query(
        None, description="按最终结论过滤：normal/warning/critical"
    ),
    abnormal_only: bool = Query(False, description="仅看异常（warning+critical）"),
):
    with db.get_conn() as conn:
        _get_item(conn, item_id)  # 校验存在
        sql = (
            "SELECT s.*, i.name AS item_name FROM samples s "
            "JOIN items i ON i.id = s.item_id WHERE s.item_id = ?"
        )
        args = [item_id]
        if conclusion:
            if conclusion not in CONCLUSIONS:
                raise HTTPException(status_code=422, detail="结论取值非法")
            sql += " AND s.final_conclusion = ?"
            args.append(conclusion)
        elif abnormal_only:
            sql += " AND s.final_conclusion IN ('warning','critical')"
        sql += " ORDER BY s.id DESC"
        rows = conn.execute(sql, args).fetchall()
        return [_sample_row_to_out(r) for r in rows]
