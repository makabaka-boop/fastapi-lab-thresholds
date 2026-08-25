"""Pydantic 数据模型（请求/响应）。"""
from typing import Optional

from pydantic import BaseModel, Field, model_validator

Conclusion = str  # normal / warning / critical


class ItemCreate(BaseModel):
    """新建检测项目。

    范围语义：normal 区间为正常带，warning 区间为警戒带（应比正常带更宽，
    即 warning 完全包含 normal）。任一边界为空表示该侧不设限。
    """

    name: str = Field(..., min_length=1, description="项目名称，唯一，如“血清浓度”")
    unit: str = Field("", description="单位，如 mg/L")
    normal_low: Optional[float] = Field(None, description="正常范围下界")
    normal_high: Optional[float] = Field(None, description="正常范围上界")
    warning_low: Optional[float] = Field(None, description="警戒范围下界")
    warning_high: Optional[float] = Field(None, description="警戒范围上界")
    enabled: bool = True

    @model_validator(mode="after")
    def _check_ranges(self):
        for lo, hi, label in (
            (self.normal_low, self.normal_high, "正常"),
            (self.warning_low, self.warning_high, "警戒"),
        ):
            if lo is not None and hi is not None and lo > hi:
                raise ValueError(f"{label}范围下界不能大于上界")
        # 警戒带需包含正常带
        if self.warning_low is not None and self.normal_low is not None:
            if self.warning_low > self.normal_low:
                raise ValueError("警戒范围下界应不高于正常范围下界")
        if self.warning_high is not None and self.normal_high is not None:
            if self.warning_high < self.normal_high:
                raise ValueError("警戒范围上界应不低于正常范围上界")
        return self


class ItemUpdate(BaseModel):
    """更新检测项目/规则，字段均为可选（部分更新）。"""

    unit: Optional[str] = None
    normal_low: Optional[float] = None
    normal_high: Optional[float] = None
    warning_low: Optional[float] = None
    warning_high: Optional[float] = None
    enabled: Optional[bool] = None


class ItemOut(BaseModel):
    id: int
    name: str
    unit: str
    normal_low: Optional[float]
    normal_high: Optional[float]
    warning_low: Optional[float]
    warning_high: Optional[float]
    enabled: bool
    created_at: str
    updated_at: str


class SampleCreate(BaseModel):
    """录入样本结果。"""

    item_id: int
    value: float
    sample_no: Optional[str] = Field(None, description="样本编号")
    device: Optional[str] = Field(None, description="检测设备标识")


class ReviewIn(BaseModel):
    """人工复核：修改最终结论必须填写原因。"""

    reviewer: str = Field(..., min_length=1, description="复核人")
    final_conclusion: Conclusion = Field(..., description="最终结论 normal/warning/critical")
    reason: str = Field(..., min_length=1, description="复核原因，必填")


class SampleOut(BaseModel):
    id: int
    item_id: int
    item_name: Optional[str] = None
    sample_no: Optional[str]
    device: Optional[str]
    value: float
    auto_conclusion: str
    auto_basis: str
    final_conclusion: str
    reviewed: bool
    reviewer: Optional[str]
    review_reason: Optional[str]
    created_at: str
    reviewed_at: Optional[str]
