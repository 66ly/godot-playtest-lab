"""Additional evidence from declared opportunities, control policies and branch tests."""

from collections import Counter, defaultdict

from ..common import clean_id
from ..controls import CONTRASTS
from ..experience.estimate import MIN_FLIPS, bounds
from ..stats import ratio


def rate(rows, name, basis, limitation, sample, minimum, *, unit="%", scale=100):
    """Pool per-exposure counts. Resample whole seed blocks, never individual actions.

    sample(row) returns numerator, opportunity count and a 1-based example step.
    A zero denominator is an unobserved opportunity.
    """
    blocks, people = defaultdict(lambda: [0, 0]), set()
    proof = fallback = None
    for r in rows:
        if not r["valid"]:
            continue
        hits, n, step = sample(r)
        if not n or hits is None:
            continue
        if n < 0 or (unit == "%" and not 0 <= hits <= n):
            raise ValueError("Check the denominator of " + name)
        blocks[r["replica"]][0] += hits
        blocks[r["replica"]][1] += n
        people.add(r["player_id"])
        if step:
            evidence = [r["player_id"], r["epoch"], step]
            fallback = fallback or evidence
            if hits:
                proof = proof or evidence
    parts = [blocks[k] for k in sorted(blocks)]
    numerator, total = (sum(pair[i] for pair in parts) for i in (0, 1))
    value = ratio(numerator, total)
    interval = bounds(parts, minimum)
    return dict(
        name=name,
        unit=unit,
        basis=basis,
        limitation=limitation,
        n=total,
        people=len(people),
        blocks=len(parts),
        proof=proof or fallback,
        value=scale * value if total else None,
        interval95=[scale * x for x in interval] if interval else None,
        details=dict(numerator=numerator, denominator=total),
    )


def options(rows, minimum):
    result = {}
    for key, den, point, title, basis in [
        (
            "no_play",
            "inputs",
            "input",
            "没有常规行动可选的比例",
            "可操作步骤中，合法列表只剩工具或跳过等选项的比例。",
        ),
        (
            "one_effect",
            "comparable",
            "comparable",
            "只有一种结果的比例",
            "所有候选都标注了结果的步骤中，合并等效动作后只剩一种的比例。",
        ),
        (
            "cosmetic",
            "multiple",
            "multiple",
            "多个按钮只有一种结果的比例",
            "有多个候选且结果标注完整的步骤中，所有候选结果相同的比例。",
        ),
    ]:

        def sample(r):
            t = r["trace"]
            return (
                t["counts"].get(key, 0),
                t["counts"].get(den, 0),
                t["examples"].get(key, t["examples"].get(point)),
            )

        result[key] = rate(
            rows,
            title,
            basis,
            "只覆盖适配器列出的候选。没有提交任何输入的卡死另见运行异常。",
            sample,
            minimum,
        )
    return result


def contrasts(z):
    result = {}
    for key, title, note in (
        (
            "fresh_planning",
            "首局进度与空白记忆下的前瞻胜率差",
            "只统计两边都从首局存档和空白记忆出发的对照。",
        ),
        (
            "search",
            "搜索相对贪心的胜率差",
            "搜索和贪心可能同时改变观察与选择方式。单独看前瞻请用同观察量对照。",
        ),
        ("greedy", "贪心相对随机的胜率差", "随机基线很弱。差值不能直接解释为规划深度。"),
        ("notice", "注意提示带来的胜率差", "这里只改变代理的注意率，真人能否看懂提示仍需观察。"),
        ("attention", "扩大候选范围带来的胜率差", "只测模拟搜索预算，不能判断真人界面是否直观。"),
        (
            "fixed",
            "固定初始存档的记忆收益",
            "同为首局进度。与自然进度的地图或胜利条件不同时，不能相减当作强化收益。",
        ),
    ):
        metric = dict(
            name=title,
            unit="pp",
            value=None,
            interval95=None,
            n=0,
            blocks=0,
            people=0,
            proof=None,
            basis="同种子、同开局的配对胜率差，平局保留。",
            limitation="缺少配对对照。请用 --controls all 复测。" + note,
        )
        result[key] = metric
        # The largest completed design wins. Selection never looks at effect size.
        groups = [s for s in z.get("controls", []) if key in s["contrasts"]]
        groups.sort(
            key=lambda s: (bool(s["counts"].get("pending")), -s["contrasts"][key]["pairs"], s["name"])
        )
        if not groups:
            if key == "fresh_planning":
                metric["limitation"] = "没有空白记忆前瞻对照。可用 intervention --fresh-planning 登记。"
            continue
        study = groups[0]
        r = study["contrasts"][key]
        fit = r["success"]
        n = fit["observations"]
        if not n or (key in ("fresh_planning", "search") and not r["testable"]):
            metric["limitation"] = "没有有效胜负或搜索未执行。" + note
            continue
        left, right = next((a, b) for code, a, b, _ in CONTRASTS if code == key)
        planned = max(study.get("arms", {}).get(side, {}).get("n", n) for side in (left, right))
        metric.update(
            low_information=(r["improved"] + r["worse"] < MIN_FLIPS),
            link="../controls/" + clean_id(study["name"]) + "/paired.csv",
            n=n,
            blocks=fit["blocks"],
            people=fit["people"],
            value=100 * fit["estimate"],
            interval95=[100 * x for x in fit["interval95"]] if fit["interval95"] else None,
            limitation=note,
            partial=bool(
                study["counts"].get("pending")
                or study["counts"].get("skipped")
                or n < r["pairs"]
                or n < planned
            ),
            basis=f"{r['label']}。按身份与能力偏好组等权。独赢 {r['improved']} 对，反向 {r['worse']} 对，结果相同 {r['same']} 对。",
            details=dict(
                gain=r["improved"],
                reverse=r["worse"],
                tied=r["same"],
                left=r["left"],
                right=r["right"],
                study=study["name"],
            ),
        )
    return result


def branch_summary(z):
    """Selected counterexamples are cases, never a population failure-avoidance rate."""
    examples = []
    for b in z.get("branches", []):
        if not b["valid"] or not b["visible_to_policy"]:
            continue
        won, lost = b["rescued"], b["reversed"]
        examples.append(
            dict(
                name=f"复盘 {b['player']} 第 {b['epoch']} 局，第 {b['decision']} 步",
                summary=f"把「{b['before']}」换成「{b['after']}」。{b['valid']} 对延续中，改后独赢 {won} 对，原操作独赢 {lost} 对。",
                limitation="固定同一局面，只改变后续策略随机流。挑出的反例不能代表全部失败。",
                action="换一批开局复核相同的决策，检查是否只在这一张地图奏效。",
                link=f"players/{clean_id(b['player'])}.html#e={b['epoch']}&d={b['decision']}",
                kind="branch",
                token=b["token"],
            )
        )
    return sorted(examples, key=lambda b: b["token"])[:3]


def offer_table(rows):
    """Keep appearances and choices separate. A menu command is not a complete build."""
    shown, chosen = Counter(), Counter()
    for row in rows:
        if row["valid"]:
            shown.update(row["trace"]["shown"])
            chosen.update(row["trace"]["chosen"])
    return [
        dict(method=k, shown=n, taken=chosen[k], rate=100 * chosen[k] / n)
        for k, n in sorted(shown.items(), key=lambda x: (-x[1], x[0]))
    ]


def collect(m, z, rows):
    minimum = m["config"]["thresholds"]["interval_clusters"]
    return {**options(rows, minimum), **contrasts(z), **economy(rows, minimum)}


def economy(rows, minimum):
    """One record per visit, before purchasing. Never infer currency from policy costs."""
    visits = []
    for row in rows:
        if not row["valid"]:
            continue
        for shelf in row.get("trace", {}).get("adapter", {}).get("shops", []):
            prices, cash, step = (shelf[k] for k in ("prices", "cash", "step"))
            if (
                not isinstance(prices, list)
                or not prices
                or type(step) is not int
                or step < 1
                or step > row["decisions"]
                or any(type(x) is not int or x < 0 for x in [cash, *prices])
                or not all(prices)
            ):
                raise ValueError("Expected nonnegative integer balance and positive prices per shop")
            visits.append(
                {
                    "valid": True,
                    "player_id": row["player_id"],
                    "replica": row["replica"],
                    "epoch": row["epoch"],
                    "step": step,
                    "all": cash >= sum(prices),
                    "none": cash < min(prices),
                    "count": len(prices),
                }
            )
    result = {}
    for key, label, basis in [
        ("all", "进店时能买下整组商品的比例", "初始余额不低于整组标价之和"),
        ("none", "进店时一件都买不起的比例", "初始余额低于最低标价"),
    ]:
        samples = [v for v in visits if key == "none" or v["count"] >= 2]
        item = rate(
            samples,
            label,
            basis
            + "的进店次数 ÷ 可核价进店次数。"
            + ("整组只计至少两件可同时购买的商品。" if key == "all" else ""),
            "只核对购买力，不代表实际交易。没有货架记录时需要适配器提供进店时的余额与可选商品价格。",
            lambda v: (int(v[key]), 1, v["step"]),
            minimum,
        )
        item["details"]["visits"] = len(visits)
        result["shelf_" + key] = item
    return result
