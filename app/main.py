import json
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, HTTPException, Query

from .db import DB_PATH, db, init_db, row_to_dict
from .judge import CONCLUSIONS, judge, validate_rules
from .schemas import (
    HistoryOut,
    ItemCreate,
    ItemOut,
    ItemUpdate,
    ReviewCreate,
    RuleUpdate,
    SampleCreate,
    SampleOut,
)


def now():
    return datetime.now().isoformat(timespec="seconds")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="实验室指标阈值校验服务",
    description="统一管理检测项目、阈值规则、样本结果自动判定与人工复核。",
    version="1.0.0",
    lifespan=lifespan,
)


# ---------------------------------------------------------------------------
# 辅助函数
# ---------------------------------------------------------------------------

def get_item_or_404(conn, item_id):
    row = conn.execute(
        "SELECT * FROM test_items WHERE id = ?", (item_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="检测项目不存在")
    return row


def get_sample_or_404(conn, sample_id):
    row = conn.execute(
        """
        SELECT s.*, i.code AS item_code, i.name AS item_name,
               COALESCE(s.final_conclusion, s.auto_conclusion) AS effective_conclusion
        FROM samples s JOIN test_items i ON i.id = s.item_id
        WHERE s.id = ?
        """,
        (sample_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="样本不存在")
    return row


def apply_item_fields(data, existing=None):
    """校验并整理项目字段，返回写库用的 dict。"""
    normal_min = data.get("normal_min")
    normal_max = data.get("normal_max")
    warning_min = data.get("warning_min")
    warning_max = data.get("warning_max")

    if existing:
        # PATCH 场景：未传的字段沿用原值
        for key in ("normal_min", "normal_max", "warning_min", "warning_max"):
            if data.get(key) is None and key not in data.get("_explicit", set()):
                data[key] = existing[key]
        normal_min = data["normal_min"]
        normal_max = data["normal_max"]
        warning_min = data["warning_min"]
        warning_max = data["warning_max"]

    errors = validate_rules(normal_min, normal_max, warning_min, warning_max)
    if errors:
        raise HTTPException(status_code=400, detail="; ".join(errors))
    return data


# ---------------------------------------------------------------------------
# 健康检查
# ---------------------------------------------------------------------------

@app.get("/health")
def health():
    return {"status": "ok", "db": DB_PATH, "time": now()}


# ---------------------------------------------------------------------------
# 检测项目维护
# ---------------------------------------------------------------------------

@app.post("/api/items", response_model=ItemOut, status_code=201, tags=["检测项目"])
def create_item(payload: ItemCreate):
    data = payload.model_dump()
    apply_item_fields(data)
    ts = now()
    with db() as conn:
        exists = conn.execute(
            "SELECT 1 FROM test_items WHERE code = ?", (data["code"],)
        ).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail="项目编码已存在")
        cur = conn.execute(
            """
            INSERT INTO test_items
                (code, name, unit, normal_min, normal_max, warning_min, warning_max,
                 is_enabled, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["code"], data["name"], data["unit"],
                data["normal_min"], data["normal_max"],
                data["warning_min"], data["warning_max"],
                1 if data["is_enabled"] else 0, ts, ts,
            ),
        )
        row = get_item_or_404(conn, cur.lastrowid)
        return row_to_dict(row)


@app.get("/api/items", response_model=list[ItemOut], tags=["检测项目"])
def list_items(enabled: Optional[bool] = Query(None, description="按启用状态过滤")):
    sql = "SELECT * FROM test_items"
    params = []
    if enabled is not None:
        sql += " WHERE is_enabled = ?"
        params.append(1 if enabled else 0)
    sql += " ORDER BY id"
    with db() as conn:
        rows = conn.execute(sql, params).fetchall()
        return [row_to_dict(r) for r in rows]


@app.get("/api/items/{item_id}", response_model=ItemOut, tags=["检测项目"])
def get_item(item_id: int):
    with db() as conn:
        return row_to_dict(get_item_or_404(conn, item_id))


@app.put("/api/items/{item_id}", response_model=ItemOut, tags=["检测项目"])
def update_item(item_id: int, payload: ItemUpdate):
    data = payload.model_dump()
    with db() as conn:
        existing = get_item_or_404(conn, item_id)
        apply_item_fields(data)
        conn.execute(
            """
            UPDATE test_items SET name = ?, unit = ?, normal_min = ?, normal_max = ?,
                warning_min = ?, warning_max = ?, is_enabled = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                data["name"], data["unit"],
                data["normal_min"], data["normal_max"],
                data["warning_min"], data["warning_max"],
                1 if data["is_enabled"] else 0, now(), item_id,
            ),
        )
        return row_to_dict(get_item_or_404(conn, item_id))


@app.patch("/api/items/{item_id}/rules", response_model=ItemOut, tags=["检测项目"])
def adjust_rules(item_id: int, payload: RuleUpdate):
    """仅调整阈值规则（正常范围 / 警戒范围），不改动名称、单位与启用状态。"""
    explicit = set(payload.model_dump(exclude_unset=True).keys())
    data = payload.model_dump()
    data["_explicit"] = explicit
    with db() as conn:
        existing = get_item_or_404(conn, item_id)
        merged = apply_item_fields(data, existing=existing)
        conn.execute(
            """
            UPDATE test_items SET normal_min = ?, normal_max = ?,
                warning_min = ?, warning_max = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                merged["normal_min"], merged["normal_max"],
                merged["warning_min"], merged["warning_max"],
                now(), item_id,
            ),
        )
        return row_to_dict(get_item_or_404(conn, item_id))


# ---------------------------------------------------------------------------
# 样本结果录入与自动判定
# ---------------------------------------------------------------------------

@app.post("/api/samples", response_model=SampleOut, status_code=201, tags=["样本结果"])
def create_sample(payload: SampleCreate):
    if not payload.item_id and not payload.item_code:
        raise HTTPException(status_code=400, detail="item_id 与 item_code 必须提供其中一个")

    measured_at = payload.measured_at or now()
    with db() as conn:
        if payload.item_id is not None:
            item = conn.execute(
                "SELECT * FROM test_items WHERE id = ?", (payload.item_id,)
            ).fetchone()
            if item is None:
                raise HTTPException(status_code=404, detail="检测项目不存在")
            # item_id 与 item_code 同时传入时，必须指向同一个项目，防止录错
            if payload.item_code and item["code"] != payload.item_code:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "item_id=%d 对应项目编码为 %s，与传入的 item_code=%s 不一致，"
                        "请核对后只传其中一个或保持两者一致"
                        % (payload.item_id, item["code"], payload.item_code)
                    ),
                )
        else:
            item = conn.execute(
                "SELECT * FROM test_items WHERE code = ?", (payload.item_code,)
            ).fetchone()
            if item is None:
                raise HTTPException(status_code=404, detail="检测项目不存在")
        if not item["is_enabled"]:
            raise HTTPException(status_code=400, detail="该检测项目已停用，不能录入样本")

        dup = conn.execute(
            "SELECT 1 FROM samples WHERE item_id = ? AND sample_no = ?",
            (item["id"], payload.sample_no),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=409, detail="该项目下样本编号已存在")

        conclusion, basis = judge(
            payload.value,
            item["normal_min"], item["normal_max"],
            item["warning_min"], item["warning_max"],
        )
        basis["item_code"] = item["code"]
        basis["judged_at"] = now()
        basis_json = json.dumps(basis, ensure_ascii=False)

        cur = conn.execute(
            """
            INSERT INTO samples
                (item_id, sample_no, device_id, value, measured_at,
                 auto_conclusion, auto_basis, review_status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?)
            """,
            (
                item["id"], payload.sample_no, payload.device_id,
                payload.value, measured_at, conclusion, basis_json, now(),
            ),
        )
        sample_id = cur.lastrowid
        conn.execute(
            """
            INSERT INTO judgment_history
                (sample_id, event_type, conclusion, basis, operator, created_at)
            VALUES (?, 'auto', ?, ?, 'system', ?)
            """,
            (sample_id, conclusion, basis_json, now()),
        )
        return row_to_dict(get_sample_or_404(conn, sample_id))


@app.get("/api/samples", response_model=list[SampleOut], tags=["样本结果"])
def list_samples(
    item_id: Optional[int] = None,
    item_code: Optional[str] = None,
    auto_conclusion: Optional[str] = Query(None, description="按自动结论过滤：normal/warning/critical"),
    final_conclusion: Optional[str] = Query(None, description="按最终结论过滤：normal/warning/critical"),
    review_status: Optional[str] = Query(None, description="pending / reviewed"),
):
    sql = """
        SELECT s.*, i.code AS item_code, i.name AS item_name,
               COALESCE(s.final_conclusion, s.auto_conclusion) AS effective_conclusion
        FROM samples s JOIN test_items i ON i.id = s.item_id
        WHERE 1 = 1
    """
    params = []
    if item_id is not None:
        sql += " AND s.item_id = ?"
        params.append(item_id)
    if item_code is not None:
        sql += " AND i.code = ?"
        params.append(item_code)
    if auto_conclusion is not None:
        if auto_conclusion not in CONCLUSIONS:
            raise HTTPException(status_code=400, detail="auto_conclusion 取值非法")
        sql += " AND s.auto_conclusion = ?"
        params.append(auto_conclusion)
    if final_conclusion is not None:
        if final_conclusion not in CONCLUSIONS:
            raise HTTPException(status_code=400, detail="final_conclusion 取值非法")
        sql += " AND s.final_conclusion = ?"
        params.append(final_conclusion)
    if review_status is not None:
        if review_status not in ("pending", "reviewed"):
            raise HTTPException(status_code=400, detail="review_status 取值非法")
        sql += " AND s.review_status = ?"
        params.append(review_status)
    sql += " ORDER BY s.id DESC"
    with db() as conn:
        rows = conn.execute(sql, params).fetchall()
        return [row_to_dict(r) for r in rows]


@app.get("/api/samples/{sample_id}", response_model=SampleOut, tags=["样本结果"])
def get_sample(sample_id: int):
    with db() as conn:
        return row_to_dict(get_sample_or_404(conn, sample_id))


# ---------------------------------------------------------------------------
# 人工复核
# ---------------------------------------------------------------------------

@app.post("/api/samples/{sample_id}/review", response_model=SampleOut, tags=["复核"])
def review_sample(sample_id: int, payload: ReviewCreate):
    if payload.final_conclusion not in CONCLUSIONS:
        raise HTTPException(
            status_code=400,
            detail="final_conclusion 必须是 normal / warning / critical 之一",
        )
    with db() as conn:
        sample = get_sample_or_404(conn, sample_id)
        prev = sample["final_conclusion"] or sample["auto_conclusion"]
        ts = now()
        reason = payload.reason.strip()
        review_basis = json.dumps(
            {
                "type": "review",
                "previous_conclusion": prev,
                "final_conclusion": payload.final_conclusion,
                "reason": reason,
                "reviewer": payload.reviewer,
                "reviewed_at": ts,
            },
            ensure_ascii=False,
        )
        conn.execute(
            """
            UPDATE samples SET final_conclusion = ?, review_reason = ?,
                reviewer = ?, reviewed_at = ?, review_status = 'reviewed'
            WHERE id = ?
            """,
            (payload.final_conclusion, reason, payload.reviewer, ts, sample_id),
        )
        conn.execute(
            """
            INSERT INTO judgment_history
                (sample_id, event_type, conclusion, basis, operator, created_at)
            VALUES (?, 'review', ?, ?, ?, ?)
            """,
            (sample_id, payload.final_conclusion, review_basis, payload.reviewer, ts),
        )
        return row_to_dict(get_sample_or_404(conn, sample_id))


# ---------------------------------------------------------------------------
# 异常结果查询 / 判定历史
# ---------------------------------------------------------------------------

@app.get("/api/items/{item_id}/abnormal", response_model=list[SampleOut], tags=["查询"])
def list_abnormal(
    item_id: int,
    conclusion: str = Query("all", description="all / warning / critical"),
    review_status: str = Query("all", description="all / pending / reviewed"),
):
    """按项目查询异常结果（生效结论为 warning 或 critical 的样本）。

    生效结论取 COALESCE(final_conclusion, auto_conclusion)：已复核的样本以
    最终复核结论为准，未复核的样本以自动判定为准。
    """
    with db() as conn:
        get_item_or_404(conn, item_id)

    sql = """
        SELECT s.*, i.code AS item_code, i.name AS item_name,
               COALESCE(s.final_conclusion, s.auto_conclusion) AS effective_conclusion
        FROM samples s JOIN test_items i ON i.id = s.item_id
        WHERE s.item_id = ?
          AND COALESCE(s.final_conclusion, s.auto_conclusion) IN ('warning', 'critical')
    """
    params = [item_id]
    if conclusion in ("warning", "critical"):
        sql += " AND COALESCE(s.final_conclusion, s.auto_conclusion) = ?"
        params.append(conclusion)
    elif conclusion != "all":
        raise HTTPException(status_code=400, detail="conclusion 取值非法")
    if review_status in ("pending", "reviewed"):
        sql += " AND s.review_status = ?"
        params.append(review_status)
    elif review_status != "all":
        raise HTTPException(status_code=400, detail="review_status 取值非法")
    sql += " ORDER BY s.id DESC"
    with db() as conn:
        rows = conn.execute(sql, params).fetchall()
        return [row_to_dict(r) for r in rows]


@app.get("/api/samples/{sample_id}/history", response_model=list[HistoryOut], tags=["查询"])
def sample_history(sample_id: int):
    """查看单个样本的判定历史（自动判定 + 历次复核）。"""
    with db() as conn:
        get_sample_or_404(conn, sample_id)
        rows = conn.execute(
            """
            SELECT id, sample_id, event_type, conclusion, basis, operator, created_at
            FROM judgment_history
            WHERE sample_id = ?
            ORDER BY id
            """,
            (sample_id,),
        ).fetchall()
        return [row_to_dict(r) for r in rows]
