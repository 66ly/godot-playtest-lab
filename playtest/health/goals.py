"""Explicit design hypotheses. Keep their measurement, decision and wording separate."""

import math
import re
from collections import Counter

from ..common import clean_id

SCHEMA = "design-targets-1"
# A check can compare either this exact batch or a block-based uncertainty interval.
# The latter is always the default. A sample-only result must say so in every output.
FIELDS = {
    "metric",
    "unit",
    "min",
    "max",
    "scope",
    "critical",
    "min_samples",
    "min_blocks",
    "name",
    "dimension",
    "audience",
    "action",
    "alternative",
    "verify",
    "rationale",
}
UNITS = {"%", "pp", "回合", "种", "次", "步", "局", "点", "金", "秒", "张", "倍"}


# Validate ID and units before any native runs. Each adapter may *extend* this
# catalogue. Missing eligible visits are a separate question at report time.
STANDARD = {
    **dict.fromkeys(
        (
            "agency",
            "agency_strict",
            "archetype_top",
            "build_top",
            "challenge",
            "cosmetic",
            "discovery",
            "discovery_early",
            "discovery_late",
            "familiar",
            "familiar_late",
            "faults",
            "forced",
            "friction",
            "growth",
            "no_choice",
            "no_decision",
            "no_play",
            "one_effect",
            "payoff",
            "payoff_strict",
            "self_cost",
            "shelf_all",
            "shelf_none",
            "warning",
        ),
        "%",
    ),
    **dict.fromkeys(
        (
            "attention",
            "discovery_change",
            "fixed",
            "fresh_planning",
            "greedy",
            "mastery",
            "notice",
            "planning",
            "planning_gap",
            "search",
        ),
        "pp",
    ),
    "archetype_effective": "种",
    "build_effective": "种",
    "turns": "回合",
}


GROUPS = ("challenge", "planning", "mastery", "agency", "payoff", "discovery", "friction")


def validate_for(profile, config, adapter=None):
    validate(profile)
    units = dict(STANDARD)
    for source, prefix in (("abilities", ""), ("tastes", "taste_")):
        for k in config[source]:
            for base in GROUPS:
                name = base + "_" + prefix + clean_id(k)
                if name in units:
                    raise ValueError("Ambiguous population identifier for " + name)
                units[name] = STANDARD[base]
    extra = getattr(adapter, "UNITS", {})
    if not isinstance(extra, dict) or set(extra) & set(units):
        raise ValueError("An adapter must declare distinct UNITS")
    for key, unit in extra.items():
        if unit not in UNITS or key.startswith("turns_"):
            raise ValueError("Bad adapter measurement unit in " + key)
        units[clean_id(key)] = unit
    for rule in profile["checks"]:
        key = rule["metric"]
        expected = "回合" if re.fullmatch(r"turns_[a-zA-Z0-9_-]{1,64}", key) else units.get(key)
        if not expected:
            raise ValueError(
                "Unknown health metric: " + key + ". Check health --catalog or adapter UNITS"
            )
        if expected != rule["unit"]:
            raise ValueError("Wrong unit for " + key + ". Expected " + expected)
    return profile


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def check_text(value, field):
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > 600
        or any(ord(x) < 32 for x in value)
    ):
        raise ValueError("Expected a short line of text in " + field)


def validate(profile):
    if not isinstance(profile, dict) or set(profile) - {"version", "name", "description", "checks"}:
        raise ValueError("Expected version/name/description/checks in targets")
    if profile.get("version") != SCHEMA:
        raise ValueError("Expected " + SCHEMA)
    for field in ("name", "description"):
        check_text(profile.get(field), field)
    checks = profile.get("checks")
    if not isinstance(checks, list) or not 1 <= len(checks) <= 100:
        raise ValueError("Provide between 1 and 100 design targets")
    seen = set()
    for rule in checks:
        if not isinstance(rule, dict) or set(rule) - FIELDS:
            raise ValueError("Unexpected design target field")
        key = clean_id(rule.get("metric"))
        if key in seen:
            raise ValueError("Duplicate health goal: " + key)
        seen.add(key)
        if not isinstance(rule.get("unit"), str) or rule.get("unit") not in UNITS:
            raise ValueError("Unknown or missing display unit for " + key)
        if rule.get("scope", "interval") not in ("interval", "observed"):
            raise ValueError("Expected observed or interval in " + key)
        if type(rule.get("critical", False)) is not bool:
            raise ValueError("critical must be boolean")
        for k in ("min_samples", "min_blocks"):
            if k in rule and (type(rule[k]) is not int or rule[k] < 1):
                raise ValueError("Expected positive integer " + k)
        lo, hi = rule.get("min"), rule.get("max")
        if (lo is None and hi is None) or any(x is not None and not number(x) for x in (lo, hi)):
            raise ValueError("Set a finite min or max for " + key)
        if lo is not None and hi is not None and lo > hi:
            raise ValueError("Reversed target bounds in " + key)
        if rule["unit"] == "%" and any(x is not None and not 0 <= x <= 100 for x in (lo, hi)):
            raise ValueError("Use 0–100 for percentage goals")
        if rule["unit"] == "pp" and any(x is not None and abs(x) > 200 for x in (lo, hi)):
            raise ValueError("Use percentage points for contrasts")
        for field in ("name", "dimension", "audience", "action", "alternative", "verify", "rationale"):
            if field in rule:
                check_text(rule[field], field)
    return profile


def goal(metric, unit="%", minimum=None, maximum=None, **options):
    row = dict(metric=metric, unit=unit, **options)
    if minimum is not None:
        row["min"] = minimum
    if maximum is not None:
        row["max"] = maximum
    return row


def starter(m):
    # Keep the general preset small. No campaign length, currency or build targets
    # unless a designer (or a trusted game adapter) supplied their definitions.
    checks = [
        goal("faults", maximum=0, scope="observed", critical=True, min_samples=1),
        goal("cosmetic", maximum=10, scope="observed", min_samples=30),
        goal("agency_strict", minimum=25),
        goal("challenge", minimum=15, maximum=85),
        goal("friction", maximum=40),
    ]
    if m["source"]["adapter"] == "snake":
        checks += [
            goal("planning", "pp", minimum=3),
            goal("payoff_strict", minimum=10),
            goal("challenge_learn", maximum=85),
        ]
    elif m["source"]["adapter"] == "relay":
        checks += [goal("warning", minimum=95, scope="observed"), goal("challenge_learn", maximum=85)]
    else:
        checks += [goal("planning", "pp", minimum=3), goal("mastery", "pp", minimum=2)]
    return dict(
        version=SCHEMA,
        name="初步排查",
        description="用宽松的示例范围筛查操作、难度和重复失败。请按玩法和受众调整目标。",
        checks=checks,
    )


def label(rule):
    lo, hi = rule.get("min"), rule.get("max")
    unit = " 个百分点" if rule["unit"] == "pp" else rule["unit"]
    if lo is not None and hi is not None:
        bound = f"{lo:g} 至 {hi:g}"
    elif lo is not None:
        bound = f"至少 {lo:g}"
    else:
        bound = f"最多 {hi:g}"
    return bound + unit + ("（仅本批）" if rule.get("scope") == "observed" else "")


def inside(x, rule):
    lo, hi = rule.get("min"), rule.get("max")
    return (lo is None or x >= lo) and (hi is None or x <= hi)


def assess(rule, metric, *, min_blocks=6, pending=False):
    if metric["unit"] != rule["unit"]:
        raise ValueError("Wrong unit for " + rule["metric"] + ". Expected " + metric["unit"])
    if any(type(metric[k]) is not int or metric[k] < 0 for k in ("n", "people", "blocks")):
        raise ValueError("Invalid observation counts for " + rule["metric"])
    value, ci = metric["value"], metric.get("interval95")
    if value is None or not metric["n"]:
        return "unknown", metric.get("limitation") or "没有符合条件的观测。"
    if not number(value) or (
        ci is not None and (len(ci) != 2 or not all(map(number, ci)) or ci[1] < ci[0])
    ):
        raise ValueError("Invalid measurement for " + rule["metric"])
    if (
        pending
        and rule.get("critical")
        and rule.get("scope") == "observed"
        and rule.get("max") == 0
        and value > 0
    ):
        return "fail", "本批已经出现硬性目标禁止的情况。计划尚未完成，发生率仍会变化。"
    if pending or metric.get("partial"):
        return "unknown", "计划中的对局或对照尚未完整，暂不判断。"
    sample_only = rule.get("scope") == "observed"
    if metric.get("correlated") and not sample_only:
        return "unknown", "多个种子块复用了同一张地图，不能当成独立样本。"
    nmin = rule.get("min_samples", 1 if sample_only else 30)
    blocks = max(1 if sample_only else max(2, min_blocks), rule.get("min_blocks", 1))
    if metric["n"] < nmin or metric["blocks"] < blocks:
        return (
            "unknown",
            f"至少需要 {nmin} 条观测和 {blocks} 个独立种子块。目前有 {metric['n']} 条和 {metric['blocks']} 个块。",
        )
    if sample_only:
        return ("pass", "本批观测达到目标。") if inside(value, rule) else ("fail", "本批观测偏离目标。")
    if metric.get("low_information"):
        return "unknown", "改变胜负的配对太少，结果仅供查看。"
    if ci is None:
        return "unknown", "缺少可估计的区间。请检查样本、独立种子块及块间差异。"
    lo, hi = ci
    if inside(lo, rule) and inside(hi, rule) and inside(value, rule):
        return "pass", "估计值和 95% 模拟区间均落在目标内。"
    if rule.get("min") is not None and max(value, hi) < rule["min"]:
        return "fail", "估计值和整个区间都低于目标下限。"
    if rule.get("max") is not None and min(value, lo) > rule["max"]:
        return "fail", "估计值和整个区间都高于目标上限。"
    return "watch", "区间与目标边界相交。现有样本还不能确认达标或偏离。"


def classify(profile, measurements, *, min_blocks=6, pending=False):
    from .language import prompt

    validate(profile)
    rows = []
    for rule in profile["checks"]:
        key = rule["metric"]
        if key not in measurements:
            # Dynamic game-specific metrics may be absent for an entire run.
            if key not in ("archetype_top", "archetype_effective") and not re.fullmatch(
                r"(?:turns|challenge|planning|mastery|agency|payoff|discovery|friction)_[a-zA-Z0-9_.-]+",
                key,
            ):
                raise ValueError("Unknown health metric: " + key)
            metric = dict(
                name=key,
                unit=rule["unit"],
                value=None,
                interval95=None,
                n=0,
                people=0,
                blocks=0,
                basis="只统计符合条件的记录。",
                limitation="需适配器提供局末分类规则。"
                if key.startswith("archetype_")
                else "本批没有对应的可用分组或场景。",
                proof=None,
            )
        else:
            metric = measurements[key]
        status, reason = assess(rule, metric, min_blocks=min_blocks, pending=pending)
        if rule.get("rationale"):
            reason += " " + rule["rationale"]
        text = prompt(rule, metric, status)
        if metric.get("audience"):
            text["audience"] = metric["audience"]
        critical = rule.get("critical", False)
        priority = {"pass": "", "unknown": "", "watch": "P2", "fail": "P0" if critical else "P1"}[
            status
        ]
        rows.append(
            dict(
                id=key,
                status=status,
                metric=metric,
                min=rule.get("min"),
                max=rule.get("max"),
                target=label(rule),
                scope=rule.get("scope", "interval"),
                reason=reason,
                critical=critical,
                priority=priority,
                **text,
            )
        )
    return rows


def summarize(rows):
    if not rows:
        raise ValueError("Empty health target list")
    counts = Counter(c["status"] for c in rows)
    blocked = any(c["critical"] and c["status"] == "fail" for c in rows)
    total = len(rows)
    measured = total - counts["unknown"]
    status = (
        "fail"
        if counts["fail"]
        else "unknown"
        if not measured
        else "pass"
        if counts["pass"] == total
        else "watch"
    )
    return dict(
        status=status,
        blocked=blocked,
        total=total,
        measured=measured,
        passed=counts["pass"],
        failed=counts["fail"],
        watch=counts["watch"],
        unknown=counts["unknown"],
        coverage=round(100 * measured / total, 1),
        attainment=round(100 * counts["pass"] / total, 1) if counts["pass"] + counts["fail"] else None,
    )


def rank(rows):
    """Critical misses, confirmed misses, then uncertainty. Preserve author order for ties."""
    candidates = sorted((r for r in rows if r["priority"]), key=lambda r: r["priority"])
    return [c["id"] for c in candidates[:5]]
