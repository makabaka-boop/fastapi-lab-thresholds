"""自动判定逻辑。

判定规则（基于项目配置的正常带与警戒带）：
    - 值落在正常带内            -> normal
    - 值超出正常带但仍在警戒带内 -> warning
    - 值超出警戒带              -> critical

任一边界为 None 表示该侧不设限。判定同时返回可读的“判定依据”。
"""
from typing import Optional, Tuple

CONCLUSIONS = ("normal", "warning", "critical")


def _within(value: float, low: Optional[float], high: Optional[float]) -> bool:
    if low is not None and value < low:
        return False
    if high is not None and value > high:
        return False
    return True


def _fmt_range(low: Optional[float], high: Optional[float]) -> str:
    lo = "-∞" if low is None else _num(low)
    hi = "+∞" if high is None else _num(high)
    return f"[{lo}, {hi}]"


def _num(x: float) -> str:
    # 去掉整数值多余的小数点
    return str(int(x)) if float(x).is_integer() else str(x)


def judge(value: float, item: dict) -> Tuple[str, str]:
    """返回 (结论, 判定依据)。item 为 items 表的一行字典。"""
    n_low, n_high = item.get("normal_low"), item.get("normal_high")
    w_low, w_high = item.get("warning_low"), item.get("warning_high")
    unit = item.get("unit") or ""
    v = _num(value)

    normal_r = _fmt_range(n_low, n_high)
    warning_r = _fmt_range(w_low, w_high)

    if _within(value, n_low, n_high):
        return "normal", f"值 {v}{unit} 落在正常范围 {normal_r} 内 -> normal"
    if _within(value, w_low, w_high):
        return (
            "warning",
            f"值 {v}{unit} 超出正常范围 {normal_r}，但仍在警戒范围 {warning_r} 内 -> warning",
        )
    return (
        "critical",
        f"值 {v}{unit} 超出警戒范围 {warning_r} -> critical",
    )
