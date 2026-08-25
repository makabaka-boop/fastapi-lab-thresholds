from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_
from typing import List, Optional

from app.database import get_db
from app.models import TestProject, Sample, JudgmentHistory
from app.schemas import (
    SampleCreate, SampleResponse, SampleDetailResponse,
    ReviewRequest, JudgmentHistoryResponse,
    CONCLUSION_WARNING, CONCLUSION_CRITICAL, VALID_CONCLUSIONS
)
from app.judge import judge_value

router = APIRouter(prefix="/samples", tags=["样本结果管理"])


@router.post("", response_model=SampleDetailResponse, status_code=201, summary="录入样本结果（自动判定）")
def create_sample(sample: SampleCreate, db: Session = Depends(get_db)):
    project = db.query(TestProject).filter(TestProject.id == sample.project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="检测项目不存在")
    if not project.is_enabled:
        raise HTTPException(status_code=400, detail="该检测项目已停用，无法录入样本")

    conclusion, reason = judge_value(
        sample.value,
        project.normal_min, project.normal_max,
        project.warning_min, project.warning_max,
        project.unit
    )

    db_sample = Sample(
        project_id=sample.project_id,
        sample_code=sample.sample_code,
        value=sample.value,
        auto_conclusion=conclusion,
        auto_reason=reason
    )
    db.add(db_sample)
    db.flush()

    history = JudgmentHistory(
        sample_id=db_sample.id,
        conclusion_type="auto",
        conclusion=conclusion,
        reason=reason,
        operator="system"
    )
    db.add(history)
    db.commit()
    db.refresh(db_sample)
    return db_sample


@router.get("", response_model=List[SampleResponse], summary="查询样本结果列表")
def list_samples(
    project_id: Optional[int] = Query(None, ge=1, description="按检测项目筛选"),
    sample_code: Optional[str] = Query(None, description="按样本编号搜索"),
    conclusion: Optional[str] = Query(None, description="按结论筛选: normal/warning/critical"),
    only_abnormal: bool = Query(False, description="仅显示异常结果（warning/critical）"),
    only_reviewed: Optional[bool] = Query(None, description="按是否已复核筛选"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页数量"),
    db: Session = Depends(get_db)
):
    query = db.query(Sample)

    if project_id is not None:
        query = query.filter(Sample.project_id == project_id)
    if sample_code and sample_code.strip():
        query = query.filter(Sample.sample_code.contains(sample_code.strip()))
    if conclusion:
        conclusion = conclusion.strip().lower()
        if conclusion not in VALID_CONCLUSIONS:
            raise HTTPException(status_code=400, detail=f"conclusion 必须是 {VALID_CONCLUSIONS} 之一")
        query = query.filter(
            or_(Sample.final_conclusion == conclusion,
                (Sample.final_conclusion.is_(None)) & (Sample.auto_conclusion == conclusion))
        )
    if only_abnormal:
        query = query.filter(
            or_(
                (Sample.final_conclusion.isnot(None)) & (Sample.final_conclusion.in_([CONCLUSION_WARNING, CONCLUSION_CRITICAL])),
                (Sample.final_conclusion.is_(None)) & (Sample.auto_conclusion.in_([CONCLUSION_WARNING, CONCLUSION_CRITICAL]))
            )
        )
    if only_reviewed is True:
        query = query.filter(Sample.final_conclusion.isnot(None))
    elif only_reviewed is False:
        query = query.filter(Sample.final_conclusion.is_(None))

    total = query.count()
    items = query.order_by(Sample.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return items


@router.get("/abnormal", response_model=List[SampleResponse], summary="按项目查询异常结果")
def list_abnormal_samples(
    project_id: Optional[int] = Query(None, ge=1, description="检测项目ID（不传则查所有项目）"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db)
):
    query = db.query(Sample).filter(
        or_(
            (Sample.final_conclusion.isnot(None)) & (Sample.final_conclusion.in_([CONCLUSION_WARNING, CONCLUSION_CRITICAL])),
            (Sample.final_conclusion.is_(None)) & (Sample.auto_conclusion.in_([CONCLUSION_WARNING, CONCLUSION_CRITICAL]))
        )
    )
    if project_id is not None:
        query = query.filter(Sample.project_id == project_id)

    items = query.order_by(Sample.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return items


@router.get("/{sample_id}", response_model=SampleDetailResponse, summary="获取单个样本详情（含判定历史）")
def get_sample(sample_id: int, db: Session = Depends(get_db)):
    sample = db.query(Sample).filter(Sample.id == sample_id).first()
    if not sample:
        raise HTTPException(status_code=404, detail="样本不存在")
    return sample


@router.get("/{sample_id}/history", response_model=List[JudgmentHistoryResponse], summary="查看样本判定历史")
def get_sample_history(sample_id: int, db: Session = Depends(get_db)):
    sample = db.query(Sample).filter(Sample.id == sample_id).first()
    if not sample:
        raise HTTPException(status_code=404, detail="样本不存在")
    return sample.history


@router.post("/{sample_id}/review", response_model=SampleDetailResponse, summary="人工复核样本结果")
def review_sample(sample_id: int, review: ReviewRequest, db: Session = Depends(get_db)):
    sample = db.query(Sample).filter(Sample.id == sample_id).first()
    if not sample:
        raise HTTPException(status_code=404, detail="样本不存在")

    sample.final_conclusion = review.final_conclusion
    sample.final_reason = review.final_reason
    sample.reviewer = review.reviewer
    sample.reviewed_at = datetime.utcnow()

    history = JudgmentHistory(
        sample_id=sample.id,
        conclusion_type="manual",
        conclusion=review.final_conclusion,
        reason=review.final_reason,
        operator=review.reviewer
    )
    db.add(history)
    db.commit()
    db.refresh(sample)
    return sample
