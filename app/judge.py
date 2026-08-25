from typing import Any, Dict, Tuple

CONCLUSIONS = ("normal", "warning", "critical")


def validate_ranges(normal_min: float, normal_max: float,
                    warning_min: float, warning_max: float) -> None:
    """校验阈值规则：正常范围必须落在警戒范围之内。"""
    if normal_min > normal_max:
        raise ValueError("正常范围下限不能大于上限")
    if warning_min > warning_max:
        raise ValueError("警戒范围下限不能大于上限")
    if warning_min > normal_min or warning_max < normal_max:
        raise ValueError("警戒范围必须完全包含正常范围")


def judge(value: float, rule: Dict[str, Any]) -> Tuple[str, str]:
    """根据项目阈值规则判定样本结果，返回 (结论, 判定依据)。"""
    nmin, nmax = rule["normal_min"], rule["normal_max"]
    wmin, wmax = rule["warning_min"], rule["warning_max"]
    unit = rule.get("unit") or ""
    text = f"{value}{unit}".strip()

    if nmin <= value <= nmax:
        return "normal", f"测定值 {text} 处于正常范围 [{nmin}, {nmax}] 内"
    if wmin <= value <= wmax:
        side = "低于正常下限" if value < nmin else "高于正常上限"
        return "warning", (
            f"测定值 {text} 超出正常范围 [{nmin}, {nmax}]（{side}），"
            f"但处于警戒范围 [{wmin}, {wmax}] 内"
        )
    side = "低于警戒下限" if value < wmin else "高于警戒上限"
    return "critical", (
        f"测定值 {text} 超出警戒范围 [{wmin}, {wmax}]（{side}）"
    )
