import math
from app.schemas import CONCLUSION_NORMAL, CONCLUSION_WARNING, CONCLUSION_CRITICAL


def judge_value(value: float, normal_min: float, normal_max: float,
                warning_min: float, warning_max: float, unit: str = "") -> tuple[str, str]:
    for name, val in [("value", value), ("normal_min", normal_min), ("normal_max", normal_max),
                      ("warning_min", warning_min), ("warning_max", warning_max)]:
        if not math.isfinite(val):
            raise ValueError(f"{name} 必须是有限数字")

    unit_str = f" {unit}" if unit else ""

    if warning_min <= value <= warning_max:
        if normal_min <= value <= normal_max:
            reason = (
                f"检测值 {value}{unit_str} 在正常范围 "
                f"[{normal_min}, {normal_max}]{unit_str} 内，判定为 normal"
            )
            return CONCLUSION_NORMAL, reason
        else:
            reason = (
                f"检测值 {value}{unit_str} 超出正常范围 [{normal_min}, {normal_max}]{unit_str}，"
                f"但在警戒范围 [{warning_min}, {warning_max}]{unit_str} 内，判定为 warning"
            )
            return CONCLUSION_WARNING, reason
    else:
        if value < warning_min:
            reason = (
                f"检测值 {value}{unit_str} 低于警戒下限 {warning_min}{unit_str}，"
                f"超出警戒范围 [{warning_min}, {warning_max}]{unit_str}，判定为 critical"
            )
        else:
            reason = (
                f"检测值 {value}{unit_str} 高于警戒上限 {warning_max}{unit_str}，"
                f"超出警戒范围 [{warning_min}, {warning_max}]{unit_str}，判定为 critical"
            )
        return CONCLUSION_CRITICAL, reason


def validate_thresholds(normal_min: float, normal_max: float,
                        warning_min: float, warning_max: float) -> tuple[bool, str]:
    if normal_min > normal_max:
        return False, "正常范围下限不能大于上限"
    if warning_min > warning_max:
        return False, "警戒范围下限不能大于上限"
    if warning_min > normal_min:
        return False, "警戒下限必须小于等于正常下限"
    if warning_max < normal_max:
        return False, "警戒上限必须大于等于正常上限"
    return True, ""
