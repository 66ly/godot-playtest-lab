"""Evidence only. Keep design targets out of the archived observation estimators."""

import math
import re
from collections import Counter, defaultdict
from random import Random
from urllib.parse import urlencode

from ..common import clean_id
from ..experience.estimate import DRAWS, MIN_FLIPS, PAIRED, SEED, bounds
from ..stats import percentile, ratio


def _metric(name, unit, basis, limitation, value, ci, n, people, blocks, proof=None, **extra):
    # Thresholds use the unrounded value in the displayed unit.
    scale = 100 if unit in ("%", "pp") else 1
    if value is None and not limitation:
        limitation = "没有符合条件的记录。"
    return {
        "name": name,
        "value": value * scale if value is not None else None,
        "unit": unit,
        "interval95": [x * scale for x in ci] if ci is not None and value is not None else None,
        "n": n,
        "people": people,
        "blocks": blocks,
        "basis": basis,
        "limitation": limitation,
        "proof": proof if value is not None else None,
        **extra,
    }


def _pool(name, basis, limit, terms, minimum, unit="%", **extra):
    """Ratio of totals, keeping each shared replica and its complete history together."""
    sums = defaultdict(lambda: [0, 0])
    ids = set()
    example = None
    for pid, block, num, den, proof in terms:
        if num is None or not den:
            continue
        sums[block][0] += num
        sums[block][1] += den
        ids.add(pid)
        example = example or proof
    parts = [sums[k] for k in sorted(sums)]
    total = sum(t[1] for t in parts)
    hits = math.fsum(t[0] for t in parts)
    if "details" not in extra:
        extra["details"] = dict(numerator=hits, denominator=total)
    if not total:
        limit = "没有符合条件的记录。" + limit
    return _metric(
        name,
        unit,
        basis,
        limit,
        ratio(hits, total),
        bounds(parts, minimum),
        total,
        len(ids),
        len(parts),
        example,
        **extra,
    )


def _at(row, step):
    return [row["player_id"], row["epoch"], step] if step else None


def _term(row, num, den=1, step=None):
    return row["player_id"], row["replica"], num, den, _at(row, step)


def _person(p, num, den=1, tag=None):
    loc = p["proof"].get(tag)
    return p["id"], p["block"], num, den, [p["id"], *loc] if loc else None


def _study_link(study, row):
    basis = study["basis"]
    if basis not in ("controls", "replicates"):
        raise ValueError("Unknown paired study type")
    path = f"../{basis}/{clean_id(study['name'])}/"
    example = next((row["examples"][k] for k in ("1", "-1", "0") if k in row["examples"]), None)
    if not study.get("has_page") or not example:
        return path + "paired.csv"
    params = urlencode(dict(contrast=study["contrast"], player=example[0], round=example[1]))
    return path + "pairs/index.html#" + params


def _observed(data, group, people, key, minimum):
    """Use the exact experience estimator, including the registered paired intervals."""
    x = group["scores"][key]
    item = group["behavior"][key]
    name = item["name"]
    if group["ability"]:
        name = group["label"] + "组的" + name
    basis = data["methods"][key] + "。"
    proof = group["proof"]
    extra = {}
    if key in PAIRED:
        n = x["n"]
        eligible = [p for p in people if p["pairs"][key]]
        interval = x["net_interval95"]
        gain, reverse, tied = x["numerator"], x["reverse"], x["tied"]
        details = dict(gain=gain, reverse=reverse, tied=tied)
        extra["details"] = details
        if n:
            basis += f"试验组独赢 {gain} 对，对照组独赢 {reverse} 对，另有 {tied} 对结果相同。"
            if key == "planning":
                details["tested"] = x["tested"]
                basis += f"其中 {x['tested']} 对的试验组实际推演过候选操作。"
        limit = "只测该模型在给定观察和推演预算下的表现。"
        if data["studies"][key]:
            selected = data["studies"][key][0]
            extra["link"] = _study_link(selected, x)
            future = _study_link(dict(selected, has_page=True), x)
            if future != extra["link"]:
                extra["pending_replay"] = future
            extra["low_information"] = gain + reverse < MIN_FLIPS
            extra["partial"] = bool(
                selected.get("missing")
                or selected.get("faults")
                or n < len(people) * selected["rounds"]
            )
            if extra["partial"]:
                limit += "本批对照有缺失，仅计成对且自然结束的胜负。"
        point = None
    else:
        n = x["denominator"]
        eligible = [p for p in people if p["rates"][key] is not None]
        interval = x["interval95"]
        extra["details"] = {"pooled_numerator": x["numerator"]}
        limit, labels = {
            "payoff": ("频率无法区分主动铺垫和碰巧触发。", ("payoff", "plain")),
            "agency": ("参考收益由适配器定义，未必代表长期价值。", ("agency",)),
            "discovery": ("只统计用出过的互动，受遭遇机会影响。", ("new", "known")),
            "challenge": ("区分难度、人群和观察期后再比较。", ("loss", "win")),
            "friction": ("重复失败可能来自同一错误，也可能来自反复遇到同一关。", ("friction",)),
        }[key]
        point = next((proof[k] for k in labels if proof.get(k)), None)
    blocks = len({p["block"] for p in eligible})
    return _metric(
        name,
        item["unit"],
        basis,
        (x["reason"] or "") + limit,
        item["estimate"],
        interval if blocks >= minimum else None,
        n,
        x["people"],
        blocks,
        point,
        **extra,
    )


def _gap(players, minimum):
    # Same taste, shared map stream and same replicate round. Keep ties
    # and assigned-but-unused lookahead as in the primary contrast.
    slots = defaultdict(dict)
    for p in players:
        level = p["ability"]
        if level not in ("expert", "usual"):
            continue
        for case in p["pairs"]["planning"]:
            slot = slots[p["block"], p["taste"], case["round"]]
            if level in slot:
                raise ValueError("Duplicate planning observation in the same matched slot")
            slot[level] = (p["id"], case["delta"], case["tested"])
    joint = [(k[0], s["expert"], s["usual"]) for k, s in slots.items() if len(s) == 2]
    terms = ((a[0], block, a[1] - b[1], 1, None) for block, a, b in joint)
    out = _pool(
        "前瞻收益差距",
        "高手组的前瞻胜率差减去普通组的前瞻胜率差。按相同地图编号、偏好、轮次配对，保留同胜和同败。",
        "两组的进度、记忆和观察能力可能不同。差距无法单独归因于游戏界面。",
        terms,
        minimum,
        "pp",
    )
    out["people"] = len({p[0] for _, a, b in joint for p in (a, b)})
    out["partial"] = len(joint) < len(slots)
    out["low_information"] = any(sum(item[i][1] != 0 for item in joint) < MIN_FLIPS for i in (1, 2))
    if not joint:
        out["limitation"] = "需要高手组和普通组在相同地图、偏好与轮次都有完整对照。"
    elif not all(any(item[i][2] for item in joint) for i in (1, 2)):
        out.update(value=None, interval95=None, limitation="至少一组在共同样本中从未实际推演。")
    elif out["low_information"]:
        out["limitation"] += f"至少一组改变胜负的配对少于 {MIN_FLIPS} 对。"
    return out


def _strict_value(p, key, rule):
    if key == "agency":
        return p["strict_agency"], p["strict_hits"]
    hits = p["adjacent"] if rule["mode"] == "streak" else p["multi"][4 if rule["event"] else 2]
    return ratio(hits, p["multi"][3]), hits


def _strict(data, players, minimum):
    results = {}
    group = data["groups"][0]
    for key, base in (
        ("agency", "合并等效选项后，先按局、再按人平均。"),
        ("payoff", "沿用原有达标率的分母，先按人计算再平均。"),
    ):
        sensitivity = group["sensitivity"].get(key)
        terms = []
        denominator = numerator = 0
        if sensitivity:
            for p in players:
                value, hits = _strict_value(p, key, data["rules"])
                if value is not None:
                    terms.append(_person(p, value))
                    numerator += hits
                    denominator += p["counts"][key][1]
        out = _pool(
            group["behavior"][key]["name"] + "（严格条件）",
            (sensitivity["name"] + "。" if sensitivity else "") + base,
            "用于核对结果是否依赖定义。两个比例的差值不能解释为偶然操作比例。",
            terms,
            minimum,
            details={"pooled_numerator": numerator},
        )
        out["n"] = denominator
        results[key + "_strict"] = out
    return results


def _window_label(row):
    a, b = row["start"], row["end"]
    return f"第 {a} 局" if a == b else f"第 {a}–{b} 局"


def _windows(data, players, rows, minimum):
    # Window 0 is the first encounter. Never silently move a late window
    # earlier because participants have dropped out or a batch is incomplete.
    windows = data["groups"][0]["extra"]["windows"]
    replay = windows[1:]
    early = replay[0] if replay else None
    late = replay[-1] if len(replay) >= 2 else None
    result = {}
    for key, label, index, w in (("early", "首段", 1, early), ("late", "末段", -1, late)):
        period = _window_label(w) + "，" if w else ""
        terms = (
            _person(p, t["new"], t["eligible"]) for p in players if w for t in [p["windows"][index]]
        )
        result["discovery_" + key] = _pool(
            label + "重玩的新互动占比",
            period + "首次使用方法、规则或组合的局数 ÷ 有既往记录和主动操作的重玩局数。",
            "按局统计。首局只建档，首段与末段须分开，后期退出会改变样本构成。",
            terms,
            minimum,
        )
    pairs = []
    if late:
        for p in players:
            a, b = p["windows"][1], p["windows"][-1]
            if a["eligible"] and b["eligible"]:
                pairs.append(_person(p, b["new"] / b["eligible"] - a["new"] / a["eligible"]))
    period = f"{_window_label(late)}减去{_window_label(early)}。" if late else ""
    result["discovery_change"] = _pool(
        "新互动占比的变化",
        period + "只计两个窗口都重玩过的身份，逐人相减后平均。",
        "规则有限时新发现自然减少，需结合已有规则的新用法判断。",
        pairs,
        minimum,
        "pp",
    )
    familiar, tail, seen = [], [], set()
    for r in sorted(rows, key=lambda x: x["epoch"]):
        if not r.get("pair_count") or r.get("familiar") is None:
            continue
        if r["player_id"] in seen:
            count = r["pair_count"]
            step = r.get("first_action")
            item = _term(r, round(r["familiar"] * count), count, step)
            familiar.append(item)
            if late and late["start"] <= r["epoch"] <= late["end"]:
                tail.append(item)
        seen.add(r["player_id"])
    for key, sample, prefix in (("familiar", familiar, ""), ("familiar_late", tail, "末段")):
        period = _window_label(late) + "，" if prefix and late else ""
        result[key] = _pool(
            prefix + "已见动作组合占比",
            period + "同一阶段相邻两手的组合在过去局里出现过的次数 ÷ 已积累组合记录后的相邻两手总数。",
            "组合按动作、风险和结算特征归类。重复可能来自熟练，也可能来自选择受限。",
            sample,
            minimum,
        )
    return result


def _plays(rows, good, minimum):
    flags = Counter(r["status"] for r in rows if not r["valid"])
    result = {
        "faults": _pool(
            "异常或截断的对局占比",
            "异常结束或超过预算的局数 ÷ 已记录局数。",
            "含适配器与策略错误、超时和疑似卡死。请先定位来源，未开局的计划不计。",
            (
                _term(r, int(not r["valid"]), step=r.get("last_step") if not r["valid"] else None)
                for r in rows
            ),
            minimum,
            details={"statuses": dict(flags)},
        )
    }
    result["no_decision"] = _pool(
        "完全缺少可评分决策的对局占比",
        "有操作但没有任何可评分时点的局数 ÷ 有操作的有效局数。",
        "检查适配器是否记录了不同后果和参考值。不能据此断言没有合法操作。",
        (
            _term(r, int(not r["n_dominant"]), step=r.get("last_step") if not r["n_dominant"] else None)
            for r in good
            if r.get("inputs") and "n_dominant" in r
        ),
        minimum,
    )
    result["no_choice"] = _pool(
        "整局没有近似备选的对局占比",
        "每个可评分时点都只有一个结果接近最佳参考收益的局数 ÷ 有可评分决策的局数。",
        "单步收益较低的路线仍可能有长期价值。",
        (
            _term(
                r,
                int(r["sum_dominant"] == r["n_dominant"]),
                step=r.get("first_action") if r["sum_dominant"] == r["n_dominant"] else None,
            )
            for r in good
            if r.get("n_dominant") and r.get("sum_dominant") is not None
        ),
        minimum,
    )
    for name, key, label, basis, limit, proof in (
        (
            "warning",
            "hazard",
            "攻击完整预告率",
            "预告量不低于实际攻击量的次数 ÷ 有攻击且有预告记录的次数。",
            "只核对记录的数值，无法说明画面是否清楚。",
            "hazard_step",
        ),
        (
            "forced",
            "wait",
            "被迫等待占比",
            "被标记为强制等待的次数 ÷ 能区分主动和强制的操作次数。",
            "依赖适配器如何标记强制等待，无法直接推断无牌可用。",
            None,
        ),
        (
            "self_cost",
            "self_cost",
            "有免费同类选项时的付费占比",
            "存在同类免费选项的付费次数 ÷ 有完整费用核对的付费次数。",
            "同类操作的收益可能不同。这项检查无法衡量商店购买力。",
            "fee_step",
        ),
    ):
        result[name] = _pool(
            label,
            basis,
            limit,
            (_term(r, r.get("sum_" + key), r.get("n_" + key), r.get(proof)) for r in good),
            minimum,
        )
    return result


def _turns(rows, minimum):
    samples = defaultdict(list, {"": []})
    for r in rows:
        for s in r["stages"]:
            if s.get("success") is None or not s.get("turns"):
                continue
            term = _term(r, s["turns"], 1, s["start"])
            samples[""].append(term)
            kind = s.get("kind")
            if isinstance(kind, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", kind):
                samples[kind].append(term)
    out = {}
    names = {"regular": "普通战", "normal": "普通战", "elite": "精英战", "boss": "首领战", "": "阶段"}
    for kind, terms in sorted(samples.items()):
        xs = sorted(v[2] for v in terms)
        out["turns" + ("_" + kind if kind else "")] = _pool(
            names.get(kind, kind) + "平均回合数",
            "已分胜负的阶段内去重玩家回合编号，再按阶段平均。胜负均计。",
            "只统计已到达且结算的阶段。实时游戏中回合可以是操作窗口。",
            terms,
            minimum,
            "回合",
            details={"quantiles": {"p" + str(k): percentile(xs, k / 100) for k in (10, 50, 90)}},
        )
    return out


def _diversity(counts):
    n = sum(counts.values())
    if not n:
        return None, None
    p = [v / n for v in counts.values() if v]
    if max(p) == min(p):
        return len(p), p[0]
    return math.exp(-math.fsum(x * math.log(x) for x in p)), max(p)


def _build_intervals(blocks, minimum):
    """The entropy of pooled counts cannot be averaged across seed blocks."""
    if len(blocks) < max(2, minimum):
        return [None, None]
    rng = Random(SEED)
    draws = []
    for _ in range(DRAWS):
        counts = Counter()
        for sample in rng.choices(blocks, k=len(blocks)):
            counts.update(sample)
        draws.append(_diversity(counts))
    return [
        [percentile(v, 0.025), percentile(v, 0.975)] if max(v) - min(v) > 1e-12 else None
        for v in zip(*draws)
    ]


def _categories(rows, minimum, identify=None):
    """Either one final archetype per run or one category per build command."""
    final = identify is not None
    draws = defaultdict(Counter)
    people = set()
    incomplete = False
    wins, finished = Counter(), Counter()
    total = eligible = 0
    proof = None
    for r in rows:
        if not r["valid"]:
            continue
        total += 1
        if final:
            label = identify(r)
            if label is None:
                continue
            if not isinstance(label, str) or not label.strip():
                raise ValueError("An archetype must be one nonempty string or None")
            labels = [label]
            if r.get("success") is not None:
                finished[label] += 1
                wins[label] += int(r["success"])
            step = r.get("last_step")
        else:
            labels = r.get("builds")
            if not labels:
                incomplete = incomplete or r.get("build") is not None
                continue
            step = r.get("trace", {}).get("examples", {}).get("offers")
        proof = proof or _at(r, step)
        eligible += 1
        people.add(r["player_id"])
        draws[r["replica"]].update(labels)
    blocks = [draws[k] for k in sorted(draws)]
    counts = Counter()
    for counter in blocks:
        counts.update(counter)
    n = sum(counts.values())
    valid = n and not incomplete
    diversity, share = _diversity(counts) if valid else (None, None)
    ci = _build_intervals(blocks, minimum) if valid else [None, None]
    # Near a tie for first place or with rare classes, uncentered percentile
    # draws can exclude the observed statistic itself. Suppress that estimate.
    unstable = [
        band is not None and not band[0] <= point <= band[1]
        for point, band in zip((diversity, share), ci)
    ]
    uncertain = "重抽分布偏斜，区间未包含本批观测值。仅保留描述。"
    distribution = []
    if valid:
        for k, v in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
            data = dict(method=k, count=v, share=100 * v / n)
            if final:
                data.update(wins=wins[k], finished=finished[k])
            distribution.append(data)
    summary = dict(
        categories=len(counts),
        eligible=eligible,
        total=total,
        coverage=100 * eligible / total if total else None,
    )
    if final:
        prefix = "archetype"
        titles = ("局末构筑的有效流派数", "最常见局末流派的占比")
        basis = f"共 {total} 局有效记录，其中 {eligible} 局可分类。每局只计一种流派。"
        rule = "最多的一种流派出现的局数 ÷ 能分类的局数。"
        limit = "未分类的局不进分母。进度和获取机会会影响流派与胜率，不代表流派本身的强度。"
        if not valid:
            limit = "没有符合分类条件的局末记录。" + limit
    else:
        prefix = "build"
        titles = ("构筑操作的有效类别数", "最常见构筑操作的占比")
        basis = f"{total} 局有效记录中有 {eligible} 局记录了构筑操作。按操作次数统计。"
        rule = "最多的一类构筑操作次数 ÷ 全部构筑操作次数。"
        limit = "未校正出现机会和胜率，不能等同于可行流派数量。"
        if not valid:
            limit = ("部分构筑记录缺少操作类别。" if incomplete else "没有记录到构筑操作。") + limit
    return {
        prefix + "_effective": _metric(
            titles[0],
            "种",
            basis + "取各类占比 p 的香农熵的指数 exp(−Σ p ln p)。",
            limit + (uncertain if unstable[0] else ""),
            diversity,
            None if unstable[0] else ci[0],
            n,
            len(people),
            len(blocks),
            proof,
            details=summary,
        ),
        prefix + "_top": _metric(
            titles[1],
            "%",
            basis + rule,
            limit + (uncertain if unstable[1] else ""),
            share,
            None if unstable[1] else ci[1],
            n,
            len(people),
            len(blocks),
            proof,
            details=dict(summary, distribution=distribution),
        ),
    }


def _builds(rows, minimum):
    return _categories(rows, minimum)


def archetypes(rows, minimum, identify):
    """A trusted local adapter may assign a mutually exclusive terminal label per valid run."""
    if not callable(identify):
        raise ValueError("Provide a terminal archetype classifier")
    return _categories(rows, minimum, identify)


def collect(m, z, rows, experience):
    """Read assembled episode data and the current experience report, never simulated logs."""
    minimum = max(2, m["config"]["thresholds"]["interval_clusters"])
    players = list(experience["players"].values())
    result = {}
    for group in experience["groups"]:
        if group["taste"]:
            continue
        level = group["ability"]
        eligible = [p for p in players if not level or p["ability"] == level]
        keys = [*PAIRED, "challenge"]
        if not level:
            keys += ["agency", "payoff", "discovery", "friction"]
        for key in keys:
            name = key + ("_" + level if level else "")
            result[name] = _observed(experience, group, eligible, key, minimum)
    gap = result["planning_gap"] = _gap(players, minimum)
    if experience["studies"]["planning"]:
        study = experience["studies"]["planning"][0]
        gap["link"] = f"../{study['basis']}/{clean_id(study['name'])}/paired.csv"
        gap["partial"] = gap["partial"] or result["planning"].get("partial", False)
    result.update(_strict(experience, players, minimum))
    good = [r for r in rows if r["valid"]]
    result.update(_windows(experience, players, good, minimum))
    result.update(_plays(rows, good, minimum))
    result.update(_turns(good, minimum))
    result.update(_builds(good, minimum))
    result["growth"] = _pool(
        "局内每手收益提升的对局占比",
        "同一局后期每手实际收益高于前期的局数 ÷ 到达两个指定区域且有可比记录的局数。",
        "只统计同时到达两处的对局。角色、关卡和玩家策略都可能影响结果。",
        (_person(p, g["higher"], g["runs"], "late") for p in players for g in [p["individual_growth"]]),
        minimum,
        details=experience["groups"][0]["extra"]["growth"],
    )
    # Canonical summary links when a metric spans many decisions (e.g. a
    # whole history), or the aggregate does not identify one exact witness.
    for key, item in result.items():
        if item["value"] is None or item.get("proof") or item.get("link"):
            continue
        if key.startswith("discovery"):
            source = "experience-windows.csv"
        elif key.endswith("_strict"):
            source = "experience-scores.csv"
        else:
            source = "episodes.csv"
        item["link"] = "../analysis/" + source
    return result
