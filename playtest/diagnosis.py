"""Four conservative conjunctions. Never an enjoyment score."""

from collections import Counter

from .common import finite
from .stats import gain, group, mean, ratio, share

RISKS = {
    "boredom": {
        "label": "熟悉后选择变少，存在无聊风险",
        "signal": "同档进度停滞，新机会衰减，竞争后果过少，且被迫等待增多。",
        "against": "休闲偏好可能主动寻求稳定节奏。先确认控制器没有漏掉可用操作。",
        "test": "只给重复阶段增加一种可反复使用的环境互动，检查后段有效选择和被迫等待。",
        "trade": "休闲组可能因此承担更多信息。保留直观的原路线。",
    },
    "repetition": {
        "label": "换场景仍复用一套解法",
        "signal": "不同场景出现相同的高频行动与后果组合，竞争后果长期受限。",
        "against": "比较当时资源、威胁和结算。表面都在点击同一个按钮并不足以成立。",
        "test": "只调整一个场景的已有条件，让另一种操作也得到相近收益，复测二元序列集中度。",
        "trade": "依赖固定组合的构筑组可能受损。同时追踪原组合能否继续取胜。",
    },
    "easy": {
        "label": "基础策略已接近目标上限",
        "signal": "低预算也能稳定完成，执行偏差代价小，同时配对规划没有明显增益。",
        "against": "排除教程、自动结算、奖励阶段、任务上限及模拟器自身策略偏差。低成功率的地板效应不支持过易。",
        "test": "在一个普通场景中再提供一个需要安排先后的短目标，保持原有场景数与时间预算。复测低预算和规划差。",
        "trade": "想轻松游玩的群体可能失去节奏。额外目标应可选。",
    },
    "frustration": {
        "label": "反复在后段受挫的风险",
        "signal": "相近进度下反复失败，损失显著且恢复困难，提示或预期与实损不符。",
        "against": "玩家可能偏爱高挑战。若替代解法明确并能再现，或输入故障不能排除，应降低优先级。",
        "test": "只改变一个损失来源的预警，比较下一次同类错误、重返成本和决策时长。",
        "trade": "额外提示可能拖慢熟悉规则的玩家，先测按需显示。",
    },
}


def at_least(a, b):
    return finite(a) and a >= b


def at_most(a, b):
    return finite(a) and a <= b


def evaluate(z, t):
    """Each decision has both evidence of exposure and a falsifying condition."""
    low = z.get("progress_gain")
    enough = at_least(z.get("episodes"), t["min_episodes"]) and at_least(z.get("plays"), t["min_steps"])
    common = enough and not z.get("protected") and not z.get("fault")
    result = {}

    def check(key, conditions, required, caveat):
        seen = common and all(finite(z.get(k)) for k in required)
        result[key] = dict(
            eligible=seen,
            trigger=bool(seen and all(conditions.values())),
            criteria={k: bool(v) for k, v in conditions.items()},
            counter=caveat,
            missing=[k for k in required if not finite(z.get(k))],
        )

    check(
        "boredom",
        dict(
            plateau=finite(low) and abs(low) <= t["flat_gain"],
            novelty=at_least(z.get("novelty_drop"), t["novelty_drop"]),
            few=at_most(z.get("late_choices"), t["low_choices"]),
            wait=at_least(z.get("late_wait"), t["wait"])
            and (z.get("late_wait") or 0) > (z.get("early_wait") or 0),
            voluntary=not z.get("likes_routine", False),
        ),
        ["progress_gain", "novelty_drop", "late_choices", "early_wait", "late_wait"],
        "主动重复没有计入强制等待。寻求熟悉节奏的偏好单列。",
    )
    check(
        "repetition",
        dict(
            pair=at_least(z.get("repeat"), t["repeat"]),
            leaders=at_least(z.get("pattern_share"), t["pattern_share"]),
            contexts=at_least(z.get("scenes"), 2),
            limited=at_most(z.get("late_choices"), t["low_choices"]),
            same=at_least(z.get("same_effect"), 2),
        ),
        ["repeat", "pattern_share", "scenes", "late_choices", "same_effect"],
        "相同操作若受到不同威胁、损失或触发不同机制，不合并。",
    )
    check(
        "easy",
        dict(
            low_budget=at_least(z.get("simple"), t["easy_rate"]),
            slip=at_most(z.get("cost"), t["easy_cost"]),
            gain=finite(z.get("plan")) and abs(z["plan"]) <= t["plan_ceiling"],
            measured=at_least(z.get("paired"), t["min_people"])
            and at_least(z.get("errors_seen"), t["min_people"]),
            active=not z.get("automatic", False) and at_least(z.get("success"), t["easy_rate"]),
        ),
        ["simple", "cost", "plan", "paired", "errors_seen", "success"],
        "缺乏真实失误、可用前瞻或低预算基线时不作过易判断。",
    )
    check(
        "frustration",
        dict(
            loss=at_least(z.get("loss_rate"), t["loss_rate"]),
            same=at_least(z.get("cause_share"), t["repeat_cause"]),
            costly=at_least(z.get("failed_progress"), t["late_failure"]),
            warnings=at_least(z.get("unexpected"), t["unexpected"])
            or at_least(z.get("no_cue"), t["unexpected"]),
            recovery=at_most(z.get("avoid"), t["avoid"]) and not z.get("known_fix", False),
            repeated=at_least(z.get("losses"), 2),
        ),
        ["loss_rate", "cause_share", "failed_progress", "avoid", "losses", "warning_evidence"],
        "当时有更安全的公开选项时，优先检查注意力与代价取舍。",
    )
    return result


def signals(rows, p, easy):
    results = [x for x in rows if x["success"] is not None]
    failures = [x for x in results if not x["success"]]
    patterns = Counter()
    leaders = []
    contexts = {}
    for x in rows:
        for k, v in x["pattern_counts"].items():
            patterns[k] += v
            contexts.setdefault(k, set()).update(x.get("pattern_scenes", {}).get(k, []))
        if x["top_method"]:
            leaders.append(x["top_method"])
    top = patterns.most_common(1)
    windows = min(3, len(rows) // 2)
    first = rows[:windows]
    last = rows[-windows:] if windows else []

    def avg(s, k):
        return mean(x.get(k) for x in s)

    drop = None
    if avg(first, "novelty") is not None and avg(last, "novelty") is not None:
        drop = avg(first, "novelty") - avg(last, "novelty")
    prev = avg(rows, "hazard")
    return dict(
        episodes=len(rows),
        plays=sum(x["plays"] for x in rows),
        success=avg(rows, "success"),
        automatic=not any(x["plays"] for x in rows),
        progress_gain=gain(x["progress"] for x in rows),
        novelty_drop=drop,
        late_choices=avg(last, "choices"),
        late_wait=avg(last, "wait"),
        early_wait=avg(first, "wait"),
        likes_routine=p["taste"] == "casual",
        repeat=ratio(top[0][1], sum(patterns.values())) if top else None,
        same_effect=len(contexts[top[0][0]]) if top else None,
        pattern_share=share(leaders),
        scenes=len({st["scene"] for x in rows for st in x["stages"]}),
        simple=easy.get("simple"),
        cost=avg(rows, "slip_cost"),
        errors_seen=sum(x["n_slip_cost"] for x in rows),
        plan=easy.get("plan"),
        paired=easy.get("paired"),
        loss_rate=ratio(len(failures), len(results)),
        losses=len(failures),
        cause_share=share(x["cause"] or None for x in failures),
        failed_progress=avg(failures, "progress"),
        no_cue=1 - prev if prev is not None else None,
        unexpected=avg(rows, "unexpected"),
        warning_evidence=mean([prev, avg(rows, "unexpected")]),
        avoid=avg(rows, "avoid"),
    )


def diagnose(rows, p, controls, t, protect=False):
    trials = group([x for x in rows if x["valid"]], lambda x: (x["tier"], x["limit"]))
    result = {}
    for (tier, limit), xs in trials.items():
        if len(xs) < t["min_episodes"]:
            continue
        z = signals(xs, p, controls.get(str(tier), {}))
        z["protected"] = protect
        checks = evaluate(z, t)
        for key, item in checks.items():
            if not item["eligible"]:
                continue
            if key in result and (result[key]["trigger"] or not item["trigger"]):
                continue
            affected = xs
            if key == "frustration":
                affected = [r for r in xs if r["success"] == 0]

            def location(r):
                if key == "frustration":
                    return r["warn_point"] or r["end_point"]
                if key == "repetition":
                    return r["repeat_point"] or r["first_point"]
                return r["first_point"]

            result[key] = dict(
                **item,
                player=p["id"],
                tier=tier,
                limit=limit,
                measure=z,
                epochs=[x["epoch"] for x in affected] if item["trigger"] else [],
                location=location(affected[0]) if affected else None,
            )
    return result


def grouped(players, t, primary):
    result = []
    for code, spec in RISKS.items():
        exposed = [p for p in players if code in p["checks"]]
        affected = [p for p in exposed if p["checks"][code]["trigger"]]
        if len(affected) < t["min_people"]:
            continue
        core = [p for p in affected if p["taste"] in primary]
        example = min(
            affected,
            key=lambda p: (
                p["checks"][code]["location"]["epoch"] if p["checks"][code]["location"] else 1e9
            ),
        )
        feature = example["checks"][code]
        result.append(
            dict(
                spec,
                code=code,
                affected=len(affected),
                exposed=len(exposed),
                core=len(core),
                core_exposed=sum(p["taste"] in primary for p in exposed),
                severity="复核" if core else "受众匹配",
                evidence=feature["location"],
                sample=feature["measure"],
                source="pre-1",
                qualification="代理信号，限定同目标长度",
                ids=[p["id"] for p in affected],
                runs={p["id"]: p["checks"][code]["epochs"] for p in affected},
            )
        )
    return result
