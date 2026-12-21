"""Write evidence, qualifications and small tests from measured contrasts."""

from ..stats import ratio
from .estimate import PAIRED, points, rounded


def pct(x):
    return "无样本" if x is None else f"{points(x):.1f}%"


def pp(x):
    if x is None:
        return "无样本"
    value = rounded(100 * x, 2)
    return f"{value:+.2f}".replace("-", "−") if value else "0.00"


def sign(ci):
    if ci and ci[0] > 0:
        return 1
    if ci and ci[1] < 0:
        return -1
    return 0


def definitions(rules, competitive):
    if rules["mode"] == "streak":
        goal = rules["streak_goal"] or f"相邻两个{rules['stage']}都达标"
        payoff = f"{goal}的局数 ÷ 至少有两个可判定阶段的局数。允许中间隔多步"
    elif rules["mode"] == "off":
        payoff = "未定义本游戏可观察的爆发事件"
    else:
        condition = "触发规则且" if rules["mode"] == "multi_rule" else ""
        payoff = f"至少一次主动操作{condition}有正向结算、影响至少两个目标的{rules['stage']}数 ÷ 可核对的{rules['stage']}数"
    return {
        "mastery": "同一模拟玩家在同一张陌生地图上，保留经验与清空记忆的通关率之差。分母包含同胜同败的配对",
        "payoff": payoff + ("。先按人计算，再取平均" if rules["mode"] != "off" else ""),
        "agency": f"合并相同后果后，次优和最优参考值相差不超过 {competitive:g} 的决策数 ÷ 可评分决策数。先按局，再按人平均",
        "planning": "同人、同开局、同记忆和观察预算。开启额外前瞻与关闭前瞻的通关率之差，包含所有可比配对",
        "discovery": "首次用出新方法、新规则或新组合的重玩局数 ÷ 有主动操作及既往记录的重玩局数。先按人平均",
        "challenge": "失败局数 ÷ 自然结束且有胜负的局数。先按人平均",
        "friction": "同一场景、同一败因再次出现的失败数 ÷ 首次可归因失败以后的可归因失败数。先按人平均",
        "return": "允许停止时，模型选择继续的次数 ÷ 继续或停止的选择次数。固定局数没有这个观测值",
    }


def _contrast(k, row):
    name = "保留经验" if k == "mastery" else "多做一步推演"
    if row["n"] == 0 or (k == "planning" and not row["tested"]):
        return row["reason"]
    text = (
        f"共 {row['n']:,} 对，{name}独赢 {row['numerator']:,} 对，对照独赢 {row['reverse']:,} 对，"
        f"同胜或同败 {row['tied']:,} 对。"
    )
    if row["reason"]:
        return text + "改变胜负的样本少，方向未定。"
    if not sign(row["net_interval95"]):
        return text + "差异方向还不确定。"
    if len(row["rounds"]) > 1:
        positive = sum(x > 0 for x in row["rounds"])
        return text + f"共 {len(row['rounds'])} 轮，有 {positive} 轮胜率提高。"
    return text


def describe(group, rules, choices, tolerance):
    what = group["extra"]
    rows = group["scores"]
    for k, r in rows.items():
        if k in PAIRED:
            text = _contrast(k, r)
        elif k == "return":
            if choices and group["index"] == 0:
                text = f"可自主停止时，模拟玩家在 {choices['n']:,} 次选择中继续了 {choices['yes']:,} 次（{pct(choices['rate'])}）。真人意愿未知。"
            else:
                text = (
                    "没有可核对的自主继续记录。安排好的重玩次数不能说明玩家还想玩。"
                    if not choices
                    else NO_SUBJECTIVE
                )
        elif r["raw"] is None:
            text = r["reason"]
        elif k == "payoff":
            rates = what["payoff_rates"]
            if rules["mode"] == "streak":
                text = (
                    f"合计 {r['numerator']:,} / {r['denominator']:,} 局，允许中间隔多步。"
                    f"要求连续两步达标时剩 {what['adjacent_hits']:,} 局，按人平均为 {pct(what['adjacent'])}。"
                )
            else:
                text = (
                    "同一手有规则触发并影响多个目标。"
                    if rules["mode"] == "multi_rule"
                    else "一手至少影响两个目标。"
                )
                text += (
                    f"如果还要接上前一手，比例为 {pct(rates[3])}。"
                    if rules["event"]
                    else f"要求至少三个目标时为 {pct(rates[2])}。"
                )
        elif k == "agency":
            text = f"至少两种不同结果的参考收益相差不超过 {tolerance:g}。"
            if what["strict_agency"] is not None:
                text += f"把容差收紧到 {tolerance / 2:g}，比例为 {pct(what['strict_agency'])}。"
        elif k == "discovery":
            windows = [v for v in what["windows"] if v["eligible"]]
            if len(windows) >= 2:
                text = (
                    "有新互动的局数占比，"
                    + window_text(windows[0])
                    + "，"
                    + window_text(windows[-1])
                    + "。"
                )
            else:
                text = (
                    "有过主动操作后，重开仍能用出新方法、规则或组合的比例。观察期太短，暂不判断趋势。"
                )
        elif k == "challenge":
            start = what["windows"][0]
            text = (
                f"首次尝试的失败率为 {pct(ratio(start['loss'], start['finished']))}。"
                if start["finished"]
                else ""
            )
            if rules["last_scene"]:
                text += f"观察期中有 {what['milestone']:,} / {group['n']:,} 人至少一次赢下最终战。"
            else:
                text += f"共 {r['numerator']:,} / {r['denominator']:,} 局失败。"
        else:
            label, n = what["hotspot"] or ("", 0)
            label = rules["cause_labels"].get(label, label)
            text = (
                f"最常重复的败因是「{label}」（{n:,} 次）。"
                if n
                else "有过多次失败，尚未重复相同场景和败因。"
            )
            if what["returning"]:
                text += (
                    f"再遇到最终战之前，中间的{rules['stage']}数中位数为 {what['return_median']:g}。"
                )
        r["diagnosis"] = text


NO_SUBJECTIVE = "自主继续次数只在全体样本中统计。"


def window_text(w):
    title = f"第 {w['start']} 局" if w["start"] == w["end"] else f"第 {w['start']}–{w['end']} 局"
    return title + "为 " + pct(ratio(w["new"], w["eligible"]))


def _finding(k, title, fact, caveat, test, tags):
    return {
        "dimension": k,
        "title": title,
        "observation": fact,
        "limit": caveat,
        "test": test,
        "tags": tags,
    }


def findings(groups, rules, limits):
    """Expose the denominators and an alternative interpretation beside each suggested test."""
    full = groups[0]
    rows = full["scores"]
    ex = full["extra"]
    answer = []
    growth = ex["growth"]
    learn = rows["mastery"]
    r = rules
    if growth["runs"]:
        fact = (
            f"比较 {growth['people']:,} 人的 {growth['runs']:,} 局，只看同一局内第 {r['first']} 和第 {r['last']} {r['region']}的同类{r['stage']}。"
            f"其中 {growth['higher']:,} 局（{pct(growth['higher'] / growth['runs'])}）的后期单手收益更高。"
            f"前后期每手平均{r['activity']}分别为 {growth['early']:.2f} 和 {growth['late']:.2f}。"
        )
        if learn["n"]:
            fact += "换到陌生地图后，" + _contrast("mastery", learn)
        answer.append(
            _finding(
                "mastery",
                "局内变强和跨局学会了什么",
                fact,
                "只包含走到后期的局。对手与目标也会变化，不能把全部差异归给升级。",
                "固定角色进度与初始资源，换一张地图，让玩家再次用出上一局学会的办法。记录成功率与首次尝试次数。",
                ["early", "late"],
            )
        )
    elif learn["n"]:
        answer.append(
            _finding(
                "mastery",
                "换一张地图，经验还有用吗？",
                _contrast("mastery", learn),
                "只改变模型记忆，不衡量玩家熟练度的所有来源。",
                "给同一规则换一种布局，复测保留和清空经验两组。",
                ["first"],
            )
        )

    windows = [w for w in ex["windows"] if w["eligible"]]
    if len(windows) >= 2:
        a, b = windows[0], windows[-1]
        x, y = [v["new"] / v["eligible"] for v in (a, b)]
        title = "重开后还能发现多少新东西？"
        if y < x:
            title = "后期出现新互动的比例下降"
        answer.append(
            _finding(
                "discovery",
                title,
                f"出现新方法、规则或组合的比例，{window_text(a)}（{a['new']:,}/{a['eligible']:,}），"
                f"{window_text(b)}（{b['new']:,}/{b['eligible']:,}）。每局首次用出的互动数分别为 "
                f"{a['distinct'] / a['eligible']:.2f} 和 {b['distinct'] / b['eligible']:.2f}。",
                "首次见到的内容自然会减少。反复使用有效打法也可能是主动选择。不同观察窗的参与人数可能变化。",
                "只给重玩的玩家提供一条利用旧规则的新解法。比较新打法采用率、后续复用率和失败率，避免打断熟练路线。"
                if y < x
                else "换一批地图，核对新增互动是否会被再次主动使用。",
                ["new", "known"],
            )
        )

    plan = rows["planning"]
    if plan["n"] and plan["tested"]:
        skills = [
            o for o in groups if o["ability"] and not o["taste"] and o["scores"]["planning"]["tested"]
        ]
        parts = []
        for g in skills:
            pair = g["scores"]["planning"]
            qualifier = "，方向未定" if not sign(pair["net_interval95"]) else ""
            parts.append(f"{g['label']} {pp(pair['net'])}（{pair['n']:,} 对{qualifier}）")
        answer.append(
            _finding(
                "planning",
                "多想一步，哪类玩家更容易受益？",
                f"有前瞻赢 {plan['left']:,} 局，无前瞻赢 {plan['right']:,} 局，共 {plan['n']:,} 对。"
                + (
                    ("各组的胜率差按百分点计算。" + "，".join(parts) + "。")
                    if parts
                    else _contrast("planning", plan)
                ),
                "胜率接近上限时，额外规划很难再提高胜率。分组只用于找线索，不能把差异直接归因于玩家水平。",
                "只在行动预览中突出一个能在下一手利用的结果。复测入门组、普通组和高手组的规划收益，并检查熟练玩家是否被额外提示拖慢。",
                ["agency"],
            )
        )

    if (
        rows["payoff"]["raw"] is not None
        and rules["mode"] in ("multi", "multi_rule")
        and rules["event"]
    ):
        a, b = rows["payoff"]["raw"], ex["payoff_rates"][3]
        answer.append(
            _finding(
                "payoff",
                "一手爆发和提前铺垫的差距",
                f"{pct(a)} 的{r['stage']}有多目标爆发，要求同一手还触发接力时为 {pct(b)}。两者相差 {rounded((a - b) * 100):.1f} 个百分点。",
                "一个接力事件也可能偶然发生，无法直接判断玩家是否有意安排。",
                "只强化下一手可接上的提示，暂时保持伤害不变。看接力占比是否上升，同时确认轻松游玩的组别仍能正常过关。",
                ["payoff", "plain"],
            )
        )

    if ex["returning"]:
        answer.append(
            _finding(
                "friction",
                "再试一次要走多远？",
                f"只看首次挑战最终战失败、后来又返回的 {ex['returning']:,} 人。两次挑战之间的{r['stage']}数中位数为 {ex['return_median']:g}。",
                "这个数字只覆盖实际返回的人。观察结束时还没回来的人不能直接算放弃。",
                "给首次到达过最终战的人开放一次独立练习，保持正式流程的奖励不变。看重试成本和下一次正式胜率是否改善。",
                ["last_loss", "return_visit"],
            )
        )
    elif ex["hotspot"]:
        answer.append(
            _finding(
                "friction",
                "相同的失败能不能纠正？",
                rows["friction"]["diagnosis"],
                "出现频率高也可能只是这个环节经常被经过。",
                "只改这个场景中一个危险的预警，比较再次遭遇时的复败率和通关率。",
                ["friction"],
            )
        )

    if rows["agency"]["raw"] is not None and rows["agency"]["raw"] < 0.5:
        answer.append(
            _finding(
                "agency",
                "有多少选择改变了结果？",
                rows["agency"]["diagnosis"],
                "后果按适配器标记和当前参考值合并，长期收益可能被低估。",
                "在一个选择偏少的局面增加一条成本不同的路线。比较实际选用率和下一步达标率。",
                ["agency"],
            )
        )
    if rows["challenge"]["raw"] is not None:
        rate = rows["challenge"]["raw"]
        option = (
            "给第一处高损失决策增加一次可撤回的预览。"
            if rate >= limits["loss_rate"]
            else "保持初始难度，加入一个可以放弃的额外目标。"
            if rate <= 1 - limits["easy_rate"]
            else "固定目标长度，按熟练度和玩法偏好分别复测。"
        )
        answer.append(
            _finding(
                "challenge",
                "一局失败和多次尝试后的达成",
                rows["challenge"]["diagnosis"],
                "胜负由当局目标定义。通关条件、开放内容和进度变化都会影响结果。",
                option + "同时看首局失败率和重开后是否走得更远。",
                ["win", "loss"],
            )
        )
    if not answer:
        answer.append(
            _finding(
                "discovery",
                "当前样本还不足以判断趋势",
                f"已观察 {full['n']} 个模拟身份，{full['episodes']} 局有效记录。",
                "短期试跑或非胜负模式不能回答所有体验问题。",
                "先核对可操作的里程碑和实际回放，再给同一批身份增加重复尝试。",
                ["first"],
            )
        )
    return answer


def player_advice(person):
    """Choose one check grounded in this player's counts, not a simulated quote."""
    if not person["episodes"]:
        return "缺少正常结束的记录，请先检查中断或超时。"
    a, b = person["counts"]["friction"]
    if a:
        return f"首败之后有 {a} / {b} 次重复了场景和败因。先回看这次失败之前能否看见危险。"
    if person["rates"]["agency"] is not None and person["rates"]["agency"] < 0.5:
        return "多数决策只有一种结果达到竞争门槛。先找一个能给出不同后果的低风险选项。"
    windows = [w for w in person["windows"] if w["eligible"]]
    if len(windows) > 1 and not windows[-1]["new"]:
        return "最后一个观察窗没用出新互动。可以测试一条能用熟悉规则完成的新路线。"
    if person["rates"]["challenge"] == 0:
        return "这份记录中所有有胜负的局都成功了。可测试一个可选目标，保留原有难度。"
    if person["rates"]["payoff"] is not None:
        return "对照有爆发与没爆发的局面，确认玩家能否主动重复这个结果。"
    return "查看最早的可操作局面，先核对提示和实际后果是否一致。"


def missing_comparisons(groups):
    """Always account for the three longitudinal questions, including short pilots."""
    first = groups[0]
    scores = first["scores"]
    extra = first["extra"]
    gaps = {}
    if sum(w["eligible"] > 0 for w in extra["windows"]) < 2:
        gaps["重玩后的新发现"] = "还没有两段可比较的重玩记录。请保留同一批玩家的经历，增加游玩次数。"
    if not extra["growth"]["runs"]:
        gaps["局内成长"] = "缺少同一局内可比较的前后期记录。先指定同类目标和每次操作的实际收益。"
    if scores["mastery"]["reason"]:
        gaps["跨局学习"] = scores["mastery"]["reason"]
    planning = scores["planning"]
    if planning["reason"]:
        gaps["额外规划的收益"] = planning["reason"]
    elif (
        sum(1 for g in groups if g["ability"] and not g["taste"] and g["scores"]["planning"]["tested"])
        < 2
    ):
        gaps["不同水平的规划收益"] = "至少需要两组不同水平的玩家实际使用前瞻，再做同起点的配对。"
    return gaps
