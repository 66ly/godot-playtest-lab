"""Percent-scale measurements. A missing observation never counts as a failure."""

from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from random import Random

from ..common import seed
from ..stats import estimate, mean, percentile, ratio
from .observe import supplemental

DIMS = {
    "mastery": "成长感",
    "payoff": "爽感",
    "agency": "自主感",
    "planning": "策略深度",
    "discovery": "发现感",
    "challenge": "挑战感",
    "friction": "挫败风险",
    "return": "重玩意愿",
}
PAIRED = ("mastery", "planning")
NO_DATA = {
    "payoff": "缺少可核对的爆发事件或连续目标。",
    "agency": "没有可比较后果和参考值的决策。",
    "discovery": "至少需要同一人两局有主动操作的有效记录。",
    "challenge": "没有自然胜负。超时、中断和演示结束都不计失败。",
    "friction": "没有同一人至少两次可识别关卡和败因的失败。",
    "return": "尚无已校准的真人重玩意愿数据。",
}
MIN_FLIPS = 10
DRAWS = 4000
SEED = 48317


def rounded(n, precision=1):
    if n is None:
        return None
    return float(
        Decimal(str(round(n, 10))).quantize(Decimal(1).scaleb(-precision), rounding=ROUND_HALF_UP)
    )


def points(value):
    return rounded(100 * value) if value is not None else None


@lru_cache(maxsize=12)
def _resampling(n):
    rng = Random(SEED)
    return [rng.choices(range(n), k=n) for _ in range(DRAWS)]


def bounds(blocks, min_blocks):
    """Draw whole map blocks. Repeated attempts and the arms of a pair stay together."""
    if sum(y > 0 for _, y in blocks) < max(2, min_blocks):
        return None
    if len({a / b for a, b in blocks if b}) < 2:
        return None
    a, b = zip(*blocks)
    samples = _resampling(len(blocks))
    if len(set(b)) == 1:
        den = sum(b)
        values = [sum(map(a.__getitem__, draw)) / den for draw in samples]
    else:
        values = []
        for draw in samples:
            den = sum(map(b.__getitem__, draw))
            if den:
                values.append(sum(map(a.__getitem__, draw)) / den)
    if len(values) < DRAWS * 0.975 or max(values) - min(values) < 1e-12:
        return None
    return [percentile(values, q) for q in (0.025, 0.975)]


def base(value, numerator, denominator, people, reason=None, interval=None):
    return {
        "score": points(value),
        "raw": value,
        "numerator": numerator,
        "denominator": denominator,
        "people": people,
        "interval95": interval,
        "reason": reason,
    }


def matched(players, key, min_blocks, available):
    blocks = defaultdict(lambda: [0, 0, 0])
    left = right = tested = n = 0
    rounds = defaultdict(list)
    examples = {}
    eligible = 0
    for p in players:
        cases = p["pairs"][key]
        eligible += bool(cases)
        bucket = blocks[p["block"]]
        for case in cases:
            delta = case["delta"]
            bucket[0] += delta > 0
            bucket[1] += delta < 0
            bucket[2] += 1
            n += 1
            left += case["left"]
            right += case["right"]
            tested += case["tested"]
            rounds[case["round"]].append(delta)
            examples.setdefault(str(delta), [p["id"], case["round"]])
    rows = [blocks[b] for b in sorted(blocks)]
    gain = sum(v[0] for v in rows)
    loss = sum(v[1] for v in rows)
    changed = gain + loss
    reason = None
    if not available:
        reason = "缺少同起点的陌生地图对照。" if key == "mastery" else "缺少同起点的前瞻对照。"
    elif n == 0:
        reason = "该样本没有成对的自然胜负。"
    elif key == "planning" and not tested:
        reason = "有前瞻的一侧没有实际推演过候选动作。"
    elif changed < MIN_FLIPS:
        reason = f"{n:,} 对中只有 {changed:,} 对胜负不同，少于 {MIN_FLIPS} 对。"
    score = None if reason else ratio(gain, changed)
    ci = None if reason else bounds([(a, a + b) for a, b, _ in rows], min_blocks)
    net = ratio(left - right, n)
    net_ci = bounds([(a - b, total) for a, b, total in rows], min_blocks)
    return dict(
        base(score, gain, changed, eligible, reason, ci),
        reverse=loss,
        tied=n - changed,
        n=n,
        left=left,
        right=right,
        tested=tested,
        net=net,
        net_interval95=net_ci,
        examples=examples,
        rounds=[mean(rounds[k]) for k in sorted(rounds)],
    )


def single_measure(players, key, min_blocks):
    if key == "return":
        return base(None, None, None, 0, NO_DATA[key])
    buckets = defaultdict(list)
    pooled = [0, 0]
    for p in players:
        row = buckets[p["block"]]
        rate = p["rates"][key]
        if rate is not None:
            row.append(rate)
            for i in (0, 1):
                pooled[i] += p["counts"][key][i]
    blocks = [(sum(buckets[b]), len(buckets[b])) for b in sorted(buckets)]
    count = sum(n for _, n in blocks)
    value = ratio(sum(a for a, _ in blocks), count)
    return base(
        value, *pooled, count, NO_DATA[key] if value is None else None, bounds(blocks, min_blocks)
    )


def study_interval(result, players, key, study, ability, taste):
    """Reproduce the registered win-rate contrast when it estimates the same quantity.

    A complete, balanced design gives each pair equal weight. For partial cells
    retain the complete-pair estimator and its matched block interval instead.
    """
    if (
        not result["n"]
        or study["missing"]
        or any(len(p["pairs"][key]) != study["rounds"] for p in players)
    ):
        return
    design = study["net_design"]
    stream = design["seed"]
    if ability or taste:
        level = "cell" if ability and taste else ("ability" if ability else "taste")
        label = "-".join(x for x in (ability, taste) if x)
        stream = seed("exploratory", stream, level, label)
    rows = []
    cells = defaultdict(list)
    for p in players:
        cells[p["ability"], p["taste"]].append(p["block"])
        rows.extend(
            {
                "ability": p["ability"],
                "taste": p["taste"],
                "replica": p["block"],
                "player_id": p["id"],
                "success": case["delta"],
            }
            for case in p["pairs"][key]
        )
    if len({tuple(sorted(blocks)) for blocks in cells.values()}) > 1:
        return
    fit = estimate(rows, "success", stream, design["min_blocks"], design["draws"])
    if abs(fit["estimate"] - result["net"]) > 1e-10:
        return
    result["net_interval95"] = fit["interval95"]
    result["net_design"] = {
        **design,
        "seed": stream,
        "scope": "group" if (ability or taste) else "study",
    }


def measures(players, min_blocks, studies):
    scores = {}
    for key in DIMS:
        if key in PAIRED:
            scores[key] = matched(players, key, min_blocks, studies[key])
        else:
            scores[key] = single_measure(players, key, min_blocks)
    return scores


def populations(players, config, windows, studies):
    """One profile, one vote for observed rates. For paired effects use complete pairs."""
    groups = []
    skills = config["abilities"]
    tastes = config["tastes"]
    minimum = config["thresholds"]["interval_clusters"]

    def collect(a, t):
        members = [
            p for p in players if (a is None or p["ability"] == a) and (t is None or p["taste"] == t)
        ]
        if not members:
            return
        idx = len(groups)
        if a and t:
            for person in members:
                person["cell"] = idx
        label = " · ".join(
            item for item in [skills[a]["label"] if a else "", tastes[t]["label"] if t else ""] if item
        )
        proofs = {}
        for p in members:
            for key, item in p["proof"].items():
                if item:
                    proofs.setdefault(key, [p["id"], *item])
        values = measures(members, minimum, studies)
        for key in PAIRED:
            if studies[key]:
                study_interval(values[key], members, key, studies[key][0], a, t)
        groups.append(
            {
                "index": idx,
                "label": label or "全部玩家",
                "ability": a,
                "taste": t,
                "n": len(members),
                "episodes": sum(p["episodes"] for p in members),
                "scores": values,
                "extra": supplemental(members, windows),
                "proof": proofs,
            }
        )

    collect(None, None)
    for a in skills:
        collect(a, None)
    for t in tastes:
        collect(None, t)
    for a in skills:
        for t in tastes:
            collect(a, t)
    return groups
