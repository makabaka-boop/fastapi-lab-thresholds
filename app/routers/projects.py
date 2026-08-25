from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional

from app.database import get_db
from app.models import TestProject
from app.schemas import ProjectCreate, ProjectUpdate, ProjectResponse
from app.judge import validate_thresholds

router = APIRouter(prefix="/projects", tags=["检测项目管理"])


@router.post("", response_model=ProjectResponse, status_code=201, summary="创建检测项目")
def create_project(project: ProjectCreate, db: Session = Depends(get_db)):
    valid, msg = validate_thresholds(
        project.normal_min, project.normal_max,
        project.warning_min, project.warning_max
    )
    if not valid:
        raise HTTPException(status_code=400, detail=msg)

    existing = db.query(TestProject).filter(TestProject.name == project.name).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"项目名称 '{project.name}' 已存在")

    db_project = TestProject(**project.model_dump())
    db.add(db_project)
    db.commit()
    db.refresh(db_project)
    return db_project


@router.get("", response_model=List[ProjectResponse], summary="查询检测项目列表")
def list_projects(
    is_enabled: Optional[bool] = Query(None, description="按启用状态筛选"),
    keyword: Optional[str] = Query(None, description="按名称关键词搜索"),
    db: Session = Depends(get_db)
):
    query = db.query(TestProject)
    if is_enabled is not None:
        query = query.filter(TestProject.is_enabled == is_enabled)
    if keyword and keyword.strip():
        query = query.filter(TestProject.name.contains(keyword.strip()))
    return query.order_by(TestProject.id.desc()).all()


@router.get("/{project_id}", response_model=ProjectResponse, summary="获取单个检测项目")
def get_project(project_id: int, db: Session = Depends(get_db)):
    project = db.query(TestProject).filter(TestProject.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="检测项目不存在")
    return project


@router.put("/{project_id}", response_model=ProjectResponse, summary="更新检测项目（规则调整）")
def update_project(project_id: int, project: ProjectUpdate, db: Session = Depends(get_db)):
    db_project = db.query(TestProject).filter(TestProject.id == project_id).first()
    if not db_project:
        raise HTTPException(status_code=404, detail="检测项目不存在")

    update_data = project.model_dump(exclude_unset=True, exclude_none=True)

    if not update_data:
        raise HTTPException(status_code=400, detail="未提供任何需要更新的字段")

    if "name" in update_data:
        existing = db.query(TestProject).filter(
            TestProject.name == update_data["name"],
            TestProject.id != project_id
        ).first()
        if existing:
            raise HTTPException(status_code=409, detail=f"项目名称 '{update_data['name']}' 已存在")

    normal_min = update_data.get("normal_min", db_project.normal_min)
    normal_max = update_data.get("normal_max", db_project.normal_max)
    warning_min = update_data.get("warning_min", db_project.warning_min)
    warning_max = update_data.get("warning_max", db_project.warning_max)

    valid, msg = validate_thresholds(normal_min, normal_max, warning_min, warning_max)
    if not valid:
        raise HTTPException(status_code=400, detail=msg)

    for key, value in update_data.items():
        setattr(db_project, key, value)

    db.commit()
    db.refresh(db_project)
    return db_project


@router.delete("/{project_id}", status_code=204, summary="删除检测项目")
def delete_project(project_id: int, db: Session = Depends(get_db)):
    db_project = db.query(TestProject).filter(TestProject.id == project_id).first()
    if not db_project:
        raise HTTPException(status_code=404, detail="检测项目不存在")

    if db_project.samples:
        raise HTTPException(status_code=400, detail="该项目下已有样本数据，无法删除")

    db.delete(db_project)
    db.commit()
