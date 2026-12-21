"""Player differences shown as observations, never subjective ratings or a ranking."""

from . import metrics
from .goals import GROUPS

COLUMNS = {
    "challenge": "失败率",
    "planning": "前瞻收益",
    "mastery": "记忆收益",
    "agency": "近似选择",
    "payoff": "连续或多目标达成",
    "discovery": "新互动",
    "friction": "同因再败",
}


def collect(config, experience, measured, minimum):
    """Reuse the experience estimators and link to the same matched observations."""
    players = list(experience["players"].values())
    groups = {(g["ability"], g["taste"]): g for g in experience["groups"]}
    result = []
    for kind in ("ability", "taste"):
        field = "abilities" if kind == "ability" else "tastes"
        order = (
            ("learn", "usual", "tactic", "expert")
            if kind == "ability"
            else ("strategy", "draft", "arcade", "casual", "adventure", "economy")
        )
        for code in sorted(config[field], key=lambda k: order.index(k) if k in order else len(order)):
            pair = (code, None) if kind == "ability" else (None, code)
            if pair not in groups:
                continue
            g = groups[pair]
            selected = [p for p in players if p[kind] == code]
            suffix = code if kind == "ability" else "taste_" + code
            row = dict(kind=kind, code=code, name=g["label"], people=len(selected), metrics={})
            for key in GROUPS:
                id_ = key + "_" + suffix
                if id_ not in measured:
                    measured[id_] = metrics._observed(experience, g, selected, key, minimum)
                    if kind == "taste":
                        measured[id_]["name"] = g["label"] + "组的" + measured[id_]["name"]
                entry = measured[id_]
                entry["audience"] = g["label"] + "组"
                entry["cohort"] = True
                row["metrics"][key] = id_
            result.append(row)
    return result


def brief(data):
    result = []
    for row in data.get("cohorts", []):
        out = {k: v for k, v in row.items() if k != "metrics"}
        out["metrics"] = {}
        for k, id_ in row["metrics"].items():
            metric = data["measurements"][id_]
            out["metrics"][k] = dict(
                id=id_,
                **{f: metric[f] for f in ("value", "unit", "n", "blocks", "interval95")},
                descriptive_only=limited(metric),
            )
        result.append(out)
    return result


def limited(metric):
    return not metric.get("interval95") or any(
        metric.get(k) for k in ("low_information", "partial", "correlated")
    )
