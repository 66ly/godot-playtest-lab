"""Behavior has a physical unit. It is never a questionnaire rating."""

from .estimate import DIMS, PAIRED, points, rounded
from .findings import pct, pp


def names(rules):
    return {
        "mastery": "记忆带来的胜率差",
        "payoff": {
            "streak": rules["streak_goal"] or "相邻阶段达标率",
            "multi": "单手多目标发生率",
            "multi_rule": "多目标反应发生率",
            "off": "目标达成事件",
        }[rules["mode"]],
        "agency": "多种近似选择占比",
        "planning": "前瞻带来的胜率差",
        "discovery": "出现新互动的重玩占比",
        "challenge": "单局失败率",
        "friction": "同场景同因再败率",
        "return": "模型主动继续率",
    }


def measure(key, name, row, voluntary=None):
    paired = key in PAIRED
    unit = "pp" if paired else "%"
    valid = not paired or (row["n"] and (key != "planning" or row["tested"]))
    raw = (row["net"] if paired else row["raw"]) if valid else None
    interval = row["net_interval95" if paired else "interval95"] if valid else None
    top, total = row["numerator"], row["denominator"]
    if paired:
        top, total = row["left"] - row["right"], row["n"]
    elif key == "return" and voluntary:
        raw, top, total = (voluntary[k] for k in ("rate", "yes", "n"))
    if raw is None:
        display = "未观察" if key == "return" else "—"
    else:
        display = pp(raw) + " 个百分点" if paired else pct(raw)
    return {
        "name": name,
        "unit": unit,
        "value": rounded(raw * 100, 2 if paired else 1) if raw is not None else None,
        "display": display,
        "estimate": raw,
        "pooled_numerator": top,
        "pooled_denominator": total,
        "interval95": [rounded(x * 100, 2) if paired else points(x) for x in interval]
        if interval
        else None,
        "reason": row.get("reason") if raw is None else None,
        "caution": row.get("reason") if raw is not None and paired else None,
    }


def present(rows, labels, voluntary=None):
    # Retain the counts for v1 readers and adapter proofs. A missing grade
    # cannot be mistaken for a 0–100 judgment by an older client.
    result = {}
    for key in DIMS:
        v = rows[key]
        result[key] = measure(key, labels[key], v, voluntary)
        if "diagnosis" in v:
            result[key]["diagnosis"] = v["diagnosis"]
        v["score"] = None
    return result


def sensitivity(group, rules, tolerance):
    extra, rows = group["extra"], group["scores"]
    result = {}
    if extra["strict_agency"] is not None:
        result["agency"] = dict(
            name=f"参考收益容差从 {tolerance:g} 减半至 {tolerance / 2:g}",
            base=rows["agency"]["raw"],
            alternative=extra["strict_agency"],
            pooled_numerator=extra["strict_hits"],
            pooled_denominator=rows["agency"]["denominator"],
        )
    if rows["payoff"]["raw"] is not None:
        if rules["mode"] == "streak":
            name, alt = "要求连续两步达标", extra["adjacent"]
        elif rules["event"]:
            name, alt = "同时要求接续事件", extra["payoff_rates"][3]
        else:
            name, alt = "要求至少三个目标", extra["payoff_rates"][2]
        result["payoff"] = dict(name=name, base=rows["payoff"]["raw"], alternative=alt)
    return result
