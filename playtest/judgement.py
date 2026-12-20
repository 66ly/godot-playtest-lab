"""Conservative, falsifiable labels for paired interventions. No enjoyment model."""


def direction(pair):
    if not pair:
        return "absent"
    est = pair["success"]
    ci = est.get("interval95")
    if est["estimate"] is None:
        return "absent"
    if not ci:
        return "descriptive"
    if ci[0] > 0:
        return "up"
    if ci[1] < 0:
        return "down"
    return "unresolved"


def infer(controls):
    slots = {}
    for suite in controls:
        for name, x in suite["contrasts"].items():
            if name not in slots or slots[name]["pairs"] < x["pairs"]:
                slots[name] = x

    def sign(k):
        if k in ("planning", "hold_plan") and not slots.get(k, {}).get("testable"):
            return "absent"
        return direction(slots.get(k))

    status = {
        k: sign(k)
        for k in (
            "transfer",
            "hold_transfer",
            "fixed",
            "old",
            "first",
            "planning",
            "hold_plan",
            "risk",
            "attention",
            "notice",
        )
    }
    if status["transfer"] == "up" and status["hold_transfer"] == "up" and status["fixed"] == "up":
        learn = "replicated"
        text = "两套陌生种子与固定初始进度的对照均支持模拟策略从经验获益。新地图仍使用相同规则，不能外推为真人学习率。"
    elif status["transfer"] == "up":
        learn = "limited"
        text = "主保留种子出现正差，但固定首局进度或另一批保留种子尚未支持同一结论。"
    elif status["transfer"] == "down" and status["hold_transfer"] == "down":
        learn = "harm"
        text = "在两套陌生种子上，保留当前行动经验都降低了模型达成率。优先核对策略的记忆与遗忘方式。"
    elif status["old"] == "up" or status["first"] == "up":
        learn = "seen_only"
        text = "只支持已见情境中的改善，未确认能够迁移到新种子。"
    elif status["transfer"] == "absent":
        learn = "unobserved"
        text = "未完成可用的陌生种子记忆对照。局序、解锁和跨阶段进度变化不能单独作为学习证据。"
    else:
        learn = "unresolved"
        text = "陌生种子的配对结果未稳定支持正向迁移。保留经验可能改变具体选择，不能从胜负或解锁曲线单独推断学习。"
    plan = "absent"
    if status["planning"] == "up" and status["hold_plan"] == "up":
        plan = "replicated"
        reason = "在两套保留种子上，固定注意上限后，增加当前前瞻预算均有正向达成差。"
    elif status["planning"] == "down" and status["hold_plan"] == "down":
        plan = "harm"
        reason = "两套保留种子的前瞻差都为负。需核对估值偏差和多步风险。"
    elif status["planning"] == "up":
        plan = "limited"
        reason = "这套保留种子支持前瞻收益。缺少另一套同方向、区间不跨零的复核。"
    elif status["planning"] == "absent":
        reason = "没有发生可检验的前瞻对照。"
    else:
        plan = "unresolved"
        reason = "当前前瞻预算没有稳定显示普遍获益。需分辨上限、下限与估值能力。"
    return dict(
        memory=learn,
        planning=plan,
        evidence=status,
        notes=[text, reason],
        scope="使用同一份进度和同一随机流做配对。未校准真人，未以本局选择偏好代替体验评价。",
    )
