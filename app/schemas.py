import math
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, field_validator


CONCLUSION_NORMAL = "normal"
CONCLUSION_WARNING = "warning"
CONCLUSION_CRITICAL = "critical"
VALID_CONCLUSIONS = {CONCLUSION_NORMAL, CONCLUSION_WARNING, CONCLUSION_CRITICAL}


def validate_non_empty_str(v: str) -> str:
    stripped = v.strip()
    if not stripped:
        raise ValueError("内容不能为空或纯空格")
    return stripped


def validate_finite_float(v: float) -> float:
    if math.isnan(v) or math.isinf(v):
        raise ValueError("数值必须是有限数字，不能为 NaN 或 Infinity")
    return v


class ProjectBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="检测项目名称")
    unit: str = Field("", max_length=50, description="计量单位")
    normal_min: float = Field(..., description="正常范围下限")
    normal_max: float = Field(..., description="正常范围上限")
    warning_min: float = Field(..., description="警戒范围下限")
    warning_max: float = Field(..., description="警戒范围上限")
    is_enabled: bool = Field(True, description="是否启用")

    @field_validator("name")
    @classmethod
    def name_non_empty(cls, v):
        return validate_non_empty_str(v)

    @field_validator("unit")
    @classmethod
    def unit_strip(cls, v):
        return v.strip() if v else v

    @field_validator("normal_min", "normal_max", "warning_min", "warning_max")
    @classmethod
    def thresholds_finite(cls, v):
        return validate_finite_float(v)

    @field_validator("normal_max")
    @classmethod
    def normal_range_valid(cls, v, info):
        if "normal_min" in info.data and v < info.data["normal_min"]:
            raise ValueError("normal_max 必须大于等于 normal_min")
        return v

    @field_validator("warning_max")
    @classmethod
    def warning_range_valid(cls, v, info):
        if "warning_min" in info.data and v < info.data["warning_min"]:
            raise ValueError("warning_max 必须大于等于 warning_min")
        return v


class ProjectCreate(ProjectBase):
    pass


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    unit: Optional[str] = Field(None, max_length=50)
    normal_min: Optional[float] = None
    normal_max: Optional[float] = None
    warning_min: Optional[float] = None
    warning_max: Optional[float] = None
    is_enabled: Optional[bool] = None

    @field_validator("name")
    @classmethod
    def name_non_empty(cls, v):
        if v is None:
            return v
        return validate_non_empty_str(v)

    @field_validator("unit")
    @classmethod
    def unit_strip(cls, v):
        if v is None:
            return v
        return v.strip()

    @field_validator("normal_min", "normal_max", "warning_min", "warning_max")
    @classmethod
    def thresholds_finite(cls, v):
        if v is None:
            return v
        return validate_finite_float(v)


class ProjectResponse(ProjectBase):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class SampleCreate(BaseModel):
    project_id: int = Field(..., description="检测项目ID")
    sample_code: str = Field(..., min_length=1, max_length=100, description="样本编号")
    value: float = Field(..., description="检测值")

    @field_validator("sample_code")
    @classmethod
    def sample_code_non_empty(cls, v):
        return validate_non_empty_str(v)

    @field_validator("value")
    @classmethod
    def value_finite(cls, v):
        return validate_finite_float(v)


class ReviewRequest(BaseModel):
    final_conclusion: str = Field(..., description="最终结论: normal/warning/critical")
    final_reason: str = Field(..., min_length=1, description="复核原因（必填）")
    reviewer: str = Field(..., min_length=1, max_length=100, description="复核人")

    @field_validator("final_conclusion")
    @classmethod
    def conclusion_valid(cls, v):
        v = v.strip().lower()
        if v not in VALID_CONCLUSIONS:
            raise ValueError(f"结论必须是 {VALID_CONCLUSIONS} 之一")
        return v

    @field_validator("final_reason", "reviewer")
    @classmethod
    def non_empty(cls, v):
        return validate_non_empty_str(v)


class JudgmentHistoryResponse(BaseModel):
    id: int
    sample_id: int
    conclusion_type: str
    conclusion: str
    reason: str
    operator: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class SampleResponse(BaseModel):
    id: int
    project_id: int
    sample_code: str
    value: float
    auto_conclusion: str
    auto_reason: str
    final_conclusion: Optional[str]
    final_reason: Optional[str]
    reviewer: Optional[str]
    reviewed_at: Optional[datetime]
    created_at: datetime
    project: Optional[ProjectResponse] = None

    class Config:
        from_attributes = True


class SampleDetailResponse(SampleResponse):
    history: List[JudgmentHistoryResponse] = []

    class Config:
        from_attributes = True
