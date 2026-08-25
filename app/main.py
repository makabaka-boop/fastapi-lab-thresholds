from typing import Optional

from fastapi import FastAPI, HTTPException, Query

from . import db
from .judge import CONCLUSIONS, judge, validate_ranges
from .schemas import (ItemCreate, ItemStatusUpdate, ItemUpdate, ReviewCreate,
                      SampleCreate)

app = FastAPI(title="实验指标阈值校验服务", version="1.0.0")


@app.on_event("startup")
def startup() -> None:
    db.init_db()


def _must_get_item(item_id: int) -> dict:
    item = db.get_item(item_id)
    if not item:
        raise HTTPException(status_code=404, detail=f"检测项目 {item_id} 不存在")
    return item


# ---------- 检测项目维护 ----------

@app.post("/api/items", status_code=201, summary="新建检测项目")
def create_item(payload: ItemCreate):
    if db.get_item_by_code(payload.code):
        raise HTTPException(status_code=409, detail=f"项目编码 {payload.code} 已存在")
    return db.create_item(payload.model_dump())


@app.get("/api/items", summary="检测项目列表")
def list_items(enabled: Optional[bool] = Query(None, description="按启用状态过滤")):
    return db.list_items(enabled)


@app.get("/api/items/{item_id}", summary="检测项目详情")
def get_item(item_id: int):
    return _must_get_item(item_id)


# 显式传 null 的字段：name 和阈值范围不允许为 null，category/unit 允许置空
NON_NULLABLE_UPDATE_FIELDS = ("name", "normal_min", "normal_max", "warning_min", "warning_max")


@app.put("/api/items/{item_id}", summary="调整项目信息或阈值规则")
def update_item(item_id: int, payload: ItemUpdate):
    item = _must_get_item(item_id)
    data = payload.model_dump(exclude_unset=True)
    for field in NON_NULLABLE_UPDATE_FIELDS:
        if field in data and data[field] is None:
            raise HTTPException(status_code=422, detail=f"字段 {field} 不能为 null，不传表示不修改")
    merged = {**item, **data}
    try:
        validate_ranges(merged["normal_min"], merged["normal_max"],
                        merged["warning_min"], merged["warning_max"])
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return db.update_item(item_id, data)


@app.patch("/api/items/{item_id}/status", summary="启用/停用检测项目")
def update_item_status(item_id: int, payload: ItemStatusUpdate):
    _must_get_item(item_id)
    return db.update_item(item_id, {"enabled": 1 if payload.enabled else 0})


# ---------- 样本结果录入与自动判定 ----------

@app.post("/api/samples", status_code=201, summary="录入样本结果并自动判定")
def create_sample(payload: SampleCreate):
    item = None
    if payload.item_id:
        item = db.get_item(payload.item_id)
        if not item:
            raise HTTPException(status_code=404, detail=f"检测项目 id={payload.item_id} 不存在")
    if payload.item_code:
        item_by_code = db.get_item_by_code(payload.item_code)
        if not item_by_code:
            raise HTTPException(status_code=404, detail=f"检测项目 code={payload.item_code} 不存在")
        if item and item["id"] != item_by_code["id"]:
            raise HTTPException(
                status_code=422,
                detail=f"item_id={payload.item_id} 与 item_code={payload.item_code} 指向不同的检测项目",
            )
        item = item_by_code
    if not item["enabled"]:
        raise HTTPException(status_code=400, detail=f"检测项目 {item['code']} 已停用，无法录入结果")

    conclusion, basis = judge(payload.value, item)
    rule_snapshot = {
        "normal_min": item["normal_min"], "normal_max": item["normal_max"],
        "warning_min": item["warning_min"], "warning_max": item["warning_max"],
        "unit": item["unit"],
    }
    try:
        return db.create_sample({
            "item_id": item["id"],
            "sample_no": payload.sample_no,
            "value": payload.value,
            "auto_conclusion": conclusion,
            "auto_basis": basis,
            "rule_snapshot": rule_snapshot,
        })
    except Exception as e:
        if "UNIQUE" in str(e):
            raise HTTPException(status_code=409,
                                detail=f"项目 {item['code']} 下样本编号 {payload.sample_no} 已存在")
        raise


@app.get("/api/samples", summary="样本结果列表")
def list_samples(item_id: Optional[int] = None,
                 conclusion: Optional[str] = Query(None, description="按有效结论过滤（复核结论优先）"),
                 status: Optional[str] = Query(None, description="pending / reviewed")):
    if conclusion and conclusion not in CONCLUSIONS:
        raise HTTPException(status_code=422, detail=f"conclusion 必须是 {CONCLUSIONS} 之一")
    return db.list_samples(item_id, conclusion, status)


@app.get("/api/samples/{sample_id}", summary="单个样本详情及判定历史")
def get_sample(sample_id: int):
    sample = db.get_sample(sample_id)
    if not sample:
        raise HTTPException(status_code=404, detail=f"样本 {sample_id} 不存在")
    sample["item"] = db.get_item(sample["item_id"])
    sample["history"] = db.get_history(sample_id)
    return sample


@app.post("/api/samples/{sample_id}/review", summary="人工复核（必须填写原因）")
def review_sample(sample_id: int, payload: ReviewCreate):
    sample = db.review_sample(sample_id, payload.final_conclusion,
                              payload.reviewer, payload.reason)
    if not sample:
        raise HTTPException(status_code=404, detail=f"样本 {sample_id} 不存在")
    return sample


# ---------- 异常结果查询 ----------

@app.get("/api/items/{item_id}/abnormal-samples", summary="按项目查询异常结果（warning/critical）")
def list_abnormal(item_id: int):
    item = _must_get_item(item_id)
    return {"item": item, "samples": db.list_abnormal_by_item(item_id)}


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok"}
