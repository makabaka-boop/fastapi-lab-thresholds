CONCLUSIONS = ("normal", "warning", "critical")


def _fmt(v):
    if v is None:
        return "∞"
    return ("%g" % v)


def validate_rules(normal_min, normal_max, warning_min, warning_max):
    """校验阈值配置：正常范围必须落在警戒范围之内。返回错误信息列表。"""
    errors = []
    if normal_min is not None and normal_max is not None and normal_min > normal_max:
        errors.append("正常范围下限不能大于上限")
    if warning_min is not None and warning_max is not None and warning_min > warning_max:
        errors.append("警戒范围下限不能大于上限")
    if warning_min is not None and normal_min is not None and warning_min > normal_min:
        errors.append("警戒下限必须小于等于正常下限")
    if warning_max is not None and normal_max is not None and warning_max < normal_max:
        errors.append("警戒上限必须大于等于正常上限")
    if all(v is None for v in (normal_min, normal_max, warning_min, warning_max)):
        errors.append("至少需要配置一个阈值边界")
    return errors


def judge(value, normal_min, normal_max, warning_min, warning_max):
    """根据当前项目阈值规则判定样本结果。

    返回 (conclusion, basis_dict)：
    - normal:   值落在正常范围 [normal_min, normal_max] 内
    - warning:  值超出正常范围，但仍在警戒范围 [warning_min, warning_max] 内
    - critical: 值超出警戒范围
    边界为 None 表示该侧不设限（开放区间）。
    """
    above_normal_max = normal_max is not None and value > normal_max
    below_normal_min = normal_min is not None and value < normal_min
    above_warning_max = warning_max is not None and value > warning_max
    below_warning_min = warning_min is not None and value < warning_min

    rules_snapshot = {
        "normal_range": [normal_min, normal_max],
        "warning_range": [warning_min, warning_max],
    }

    if not (above_normal_max or below_normal_min):
        conclusion = "normal"
        direction = "within"
        description = (
            "测量值 %s 处于正常范围 [%s, %s] 内，判定 normal"
            % (_fmt(value), _fmt(normal_min), _fmt(normal_max))
        )
    elif not (above_warning_max or below_warning_min):
        conclusion = "warning"
        if above_normal_max:
            direction = "high"
            description = (
                "测量值 %s 高于正常上限 %s，但未超过警戒上限 %s，判定 warning"
                % (_fmt(value), _fmt(normal_max), _fmt(warning_max))
            )
        else:
            direction = "low"
            description = (
                "测量值 %s 低于正常下限 %s，但未低于警戒下限 %s，判定 warning"
                % (_fmt(value), _fmt(normal_min), _fmt(warning_min))
            )
    else:
        conclusion = "critical"
        if above_warning_max:
            direction = "high"
            description = (
                "测量值 %s 超过警戒上限 %s，判定 critical"
                % (_fmt(value), _fmt(warning_max))
            )
        else:
            direction = "low"
            description = (
                "测量值 %s 低于警戒下限 %s，判定 critical"
                % (_fmt(value), _fmt(warning_min))
            )

    basis = {
        "conclusion": conclusion,
        "direction": direction,
        "value": value,
        "description": description,
        "rules_snapshot": rules_snapshot,
    }
    return conclusion, basis
