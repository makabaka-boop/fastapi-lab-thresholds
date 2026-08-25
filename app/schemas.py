from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ItemCreate(BaseModel):
    code: str = Field(..., min_length=1, description="项目唯一编码，如 SERUM_GLUCOSE")
    name: str = Field(..., min_length=1, description="项目名称，如 血清葡萄糖浓度")
    unit: str = Field("", description="单位，如 mmol/L、CFU/cm2、MPa")
    normal_min: Optional[float] = Field(None, description="正常范围下限，空表示不设限")
    normal_max: Optional[float] = Field(None, description="正常范围上限，空表示不设限")
    warning_min: Optional[float] = Field(None, description="警戒范围下限，空表示不设限")
    warning_max: Optional[float] = Field(None, description="警戒范围上限，空表示不设限")
    is_enabled: bool = Field(True, description="是否启用")


class ItemUpdate(BaseModel):
    name: str = Field(..., min_length=1)
    unit: str = ""
    normal_min: Optional[float] = None
    normal_max: Optional[float] = None
    warning_min: Optional[float] = None
    warning_max: Optional[float] = None
    is_enabled: bool = True


class RuleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    normal_min: Optional[float] = None
    normal_max: Optional[float] = None
    warning_min: Optional[float] = None
    warning_max: Optional[float] = None


class ItemOut(BaseModel):
    id: int
    code: str
    name: str
    unit: str
    normal_min: Optional[float]
    normal_max: Optional[float]
    warning_min: Optional[float]
    warning_max: Optional[float]
    is_enabled: bool
    created_at: str
    updated_at: str


class SampleCreate(BaseModel):
    item_id: Optional[int] = Field(None, description="项目ID，与 item_code 二选一；同时传入时两者必须指向同一项目")
    item_code: Optional[str] = Field(None, description="项目编码，与 item_id 二选一；同时传入时两者必须指向同一项目")
    sample_no: str = Field(..., min_length=1, description="样本编号")
    device_id: str = Field("", description="检测设备编号")
    value: float = Field(..., description="样本测量值")
    measured_at: Optional[str] = Field(None, description="测量时间 ISO8601，缺省取当前时间")


class SampleOut(BaseModel):
    id: int
    item_id: int
    item_code: Optional[str] = None
    item_name: Optional[str] = None
    sample_no: str
    device_id: str
    value: float
    measured_at: Optional[str]
    auto_conclusion: str
    auto_basis: str
    final_conclusion: Optional[str]
    effective_conclusion: Optional[str] = Field(
        None, description="生效结论：复核后取最终结论，未复核取自动结论"
    )
    review_reason: Optional[str]
    reviewer: Optional[str]
    reviewed_at: Optional[str]
    review_status: str
    created_at: str


class ReviewCreate(BaseModel):
    reviewer: str = Field(..., min_length=1, description="复核人，必填")
    final_conclusion: str = Field(..., description="最终结论：normal / warning / critical")
    reason: str = Field(..., min_length=1, description="复核原因，必填")

    @field_validator("reviewer", "reason")
    @classmethod
    def strip_and_required(cls, v: str, info) -> str:
        v = v.strip()
        if not v:
            raise ValueError(f"{info.field_name} 不能为空白字符")
        return v


class HistoryOut(BaseModel):
    id: int
    sample_id: int
    event_type: str
    conclusion: str
    basis: str
    operator: str
    created_at: str
