from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from .judge import CONCLUSIONS, validate_ranges

Conclusion = Literal["normal", "warning", "critical"]


def _require_not_blank(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("不能为空或纯空格")
    return v


class ItemCreate(BaseModel):
    code: str = Field(..., min_length=1, description="项目编码，唯一")
    name: str = Field(..., min_length=1, description="项目名称，如：血清浓度")
    category: Optional[str] = Field(None, description="项目分类")
    unit: Optional[str] = Field(None, description="计量单位，如：mmol/L")
    normal_min: float = Field(..., description="正常范围下限")
    normal_max: float = Field(..., description="正常范围上限")
    warning_min: float = Field(..., description="警戒范围下限")
    warning_max: float = Field(..., description="警戒范围上限")
    enabled: bool = True

    @field_validator("code", "name")
    @classmethod
    def not_blank(cls, v: str) -> str:
        return _require_not_blank(v)

    @model_validator(mode="after")
    def check_ranges(self):
        try:
            validate_ranges(self.normal_min, self.normal_max,
                            self.warning_min, self.warning_max)
        except ValueError as e:
            raise ValueError(str(e))
        return self


class ItemUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1)
    category: Optional[str] = None
    unit: Optional[str] = None
    normal_min: Optional[float] = None
    normal_max: Optional[float] = None
    warning_min: Optional[float] = None
    warning_max: Optional[float] = None

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            return _require_not_blank(v)
        return v


class ItemStatusUpdate(BaseModel):
    enabled: bool


class SampleCreate(BaseModel):
    item_code: Optional[str] = Field(None, description="项目编码（与 item_id 二选一；同时传入时必须指向同一项目）")
    item_id: Optional[int] = Field(None, description="项目ID（与 item_code 二选一；同时传入时必须指向同一项目）")
    sample_no: str = Field(..., min_length=1, description="样本编号，同一项目下唯一")
    value: float = Field(..., description="测定值")

    @field_validator("item_code")
    @classmethod
    def item_code_strip(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v = v.strip() or None
        return v

    @field_validator("sample_no")
    @classmethod
    def sample_no_not_blank(cls, v: str) -> str:
        return _require_not_blank(v)

    @model_validator(mode="after")
    def check_item_ref(self):
        if not self.item_code and not self.item_id:
            raise ValueError("必须提供 item_id 或 item_code 之一")
        return self


class ReviewCreate(BaseModel):
    final_conclusion: Conclusion = Field(..., description="复核最终结论")
    reviewer: str = Field(..., min_length=1, description="复核人")
    reason: str = Field(..., min_length=1, description="复核原因，必填")

    @field_validator("reviewer", "reason")
    @classmethod
    def not_blank(cls, v: str) -> str:
        return _require_not_blank(v)
