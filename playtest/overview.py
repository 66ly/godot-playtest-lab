"""Only displays measured data. Extensions provide game-specific views."""

from .compart import cards
from .present import (
    anchor,
    clip,
    cmd,
    ct,
    details,
    e,
    frame,
    head,
    interval,
    link,
    note,
    num,
    pair,
    panel,
    pct,
    pp,
    pts,
    raw,
    stats,
    table,
    tag,
    text,
)


def primary(z):
    for code in ("transfer", "planning", "search"):
        valid = [
            c["contrasts"][code]
            for c in z["controls"]
            if code in c["contrasts"] and c["contrasts"][code]["pairs"]
        ]
        if valid:
            return code, max(valid, key=lambda x: x["pairs"])
    return None, None


def spotlight(z):
    q = z["summary"]
    k, c = primary(z)
    if c:
        ef = c["success"]
        status = (
            "区间跨过零，方向还不确定。"
            if ef["interval95"] and ef["interval95"][0] <= 0 <= ef["interval95"][1]
            else "只有模拟样本的不确定性。"
            if ef["interval95"]
            else "独立块不足或方差不可估，不作显著判断。"
        )
        if k == "planning" and not c["testable"]:
            status = "没有发生可计的前瞻，不能检验规划效果。"
        return (
            e(c["label"]) + " · 达成率差",
            pp(ef["estimate"]) + " 个百分点",
            f"{ct(c['pairs'])} 对，{ef['blocks']} 个配对块。{status}",
        )
    return (
        "身份与群体等权的目标达成率",
        pct(z["metrics"]["success"]["estimate"]),
        f"{ct(q['wins'])} 胜 / {ct(q['finished'])} 个正常终局。未完成可用的配对检验。",
    )


def overview(z, m):
    q = z["summary"]
    mode = "固定重开" if z["mandatory"] else "模拟自愿重试"
    scope = {"smoke": "闭环检查", "pilot": "探索样本", "full": "批量实验"}.get(z["preset"], "专门实验")
    prompt = z["question"]
    line, metric, detail = spotlight(z)
    hero = f"""<section class="hero"><div><div class="eyebrow">{e(z["id"])}　/　{scope}　·　{mode}</div>
    <h1>{e(z["project"])}</h1><p>{e(z["description"])}</p>
    <p>{e(prompt)}</p><p>{tag("模拟代理")}　{tag("Godot " + str(z["version"]).split(".")[0] + "." + str(z["version"]).split(".")[1] if "." in str(z["version"]) else z["version"])}　{tag("部分问卷预测通过验证" if z.get("human_calibration") else "真人体验未校准")}</p></div>
    <div class="focal"><small>{line}</small><strong>{metric}</strong><p>{detail}</p><small><a href="#controls">查看对照与区间 ↓</a></small></div></section>"""
    hero += stats(
        [
            (
                "持久身份",
                ct(q["identities"]),
                f"{len(z['curves']['cells'])} 个有记录的交叉组 · 计划 {ct(q['people_scheduled'])} 人",
            ),
            (
                "已跑 / 计划",
                ct(q["episodes"]) + " / " + ct(q["plan"]),
                f"未跑 {ct(q['pending'])} · 主动停后略过 {ct(q['skipped'])}",
            ),
            (
                "正常胜负",
                ct(q["wins"]) + " / " + ct(q["losses"]),
                f"其余正常边界 {ct(q['complete'] - q['finished'])} · 截断或异常 {ct(q['exceptions'])}",
            ),
            ("决策数", ct(q["steps"]), f"{ct(q['events'])} 条事件 · {ct(q['scenes'])} 个操作场景"),
        ]
    )
    if q["pending"] or q["exceptions"]:
        hero += (
            '<div style="margin-top:12px">'
            + note(
                f"还有 {ct(q['pending'])} 局待跑。异常、预算截断等 {ct(q['exceptions'])} 局单列，不能记作失败。",
                "warm",
            )
            + "</div>"
        )
    if z["preset"] == "smoke":
        hero += (
            '<div style="margin-top:12px">'
            + note("冒烟测试仅检查接入和记录。它不满足统计推断的样本要求。", "warm")
            + "</div>"
        )
    return hero


def filters(index):
    c = len(index["groups"]["taste"])
    return (
        """<div class="panel" id="filters">
    <label>能力<select id="ability"></select></label><label>偏好<select id="taste"></select></label>
    <label>玩家 ID<input type="search" id="player" list="names" placeholder="全部或输入片段" autocomplete="off"></label><datalist id="names"></datalist>
    <label>局序<select id="epoch"></select></label><label>场景<select id="scene"></select></label>
    <label>问题<select id="issue"></select></label><button id="reset">清除筛选</button></div>
    <div class="filter-result" id="match" aria-live="polite"></div>
    <section class="section split"><div class="panel stack">
    <div class="row"><h3>能力 × 品类偏好</h3><select id="measure" aria-label="热力图指标" class="control">
    <option value="success">目标达成率</option><option value="progress">完成进度</option><option value="choices">有效选择数</option>
    <option value="unexpected">超预期损失率</option><option value="familiar">已见组合占比</option></select></div>
    <div class="scroll"><div class="heat" id="heat" style="--cols:"""
        + str(c)
        + """"></div></div>
    <div class="legend">低 <span class="scale"></span> 高　·　格内为有该指标的身份数，点击筛选</div>
    </div><div class="panel stack"><h3>进度、新交互与重复</h3><div id="curve" class="figure"></div><div id="curve-legend"></div><p id="trend-text" class="small"></p></div></section>
    <section class="section panel stack" id="visits"><div class="row"><h3>分场景达成</h3><div id="scene-nav" class="pager"></div></div>
    <div id="scene-table"></div><p class="small">此表按实际进入场景的访问次数计算，点场景可查看第一条实例。上面的主图按整局筛选，再按个人、群体等权。筛选特定场景时，上方只保留到过该处的局。</p></section>
    <section class="section panel stack" id="players"><div class="row"><h3>模拟玩家档案</h3><div id="roster-nav" class="pager"></div></div>
    <div id="roster"></div><p class="small">点击身份查看连续经历，点局序定位一次操作。图表与档案受筛选影响。下方各节始终使用全样本。</p></section>"""
    )


def opportunities(z):
    q = z["summary"]
    j = z["metrics"]
    peak = z["peak"]
    start = z["start"]
    out = head(
        "insights",
        "哪些互动值得保留",
        "全样本 · 这里记录可能产生满足感的行为证据。是否真有吸引力还需试玩者评价。",
    )
    focus = "<h3>首次可验证的主动操作</h3>"
    if start:
        focus += f"<p>{anchor(start)}，执行「{e(start['title'])}」。本手推进 {num(start['impact'], 0)}，净损失 {num(start['loss'], 0)}。</p>"
        focus += '<p class="small">这是按身份顺序找到的首个记录。身份通过指令接口操作，未测真人学习所需时间。</p>'
    else:
        focus += "<p>未观测到主动核心动作。无法推断掌握程度。</p>"
    payoff = "<h3>单次影响与后续兑现</h3>"
    if peak:
        payoff += f"<p>最高单手推进 {num(peak['impact'], 0)}，发生在 {anchor(peak)}。各局最高值等权均数为 {num(j['burst']['estimate'], 2)}。</p>"
        payoff += (
            '<p class="small">峰值用来检索实例。自动演出、环境影响或偶然连带仍可能贡献这一手。</p>'
        )
    else:
        payoff += "<p>未观测到可归属的主动推进量。</p>"
    if j["setup"]["people"]:
        payoff += f"<p>明确记录后手且仍有同场下一次动作时，有 {pct(j['setup']['estimate'])} 按原计划选用同类操作。分母涉及 {ct(j['setup']['people'])} 位身份。</p>"
    out += pair(panel(focus), panel(payoff))
    out += (
        '<div style="margin-top:14px">'
        + note(
            f"{ct(q['memory_cases'])} 个身份在跨局行动经验清除测试中至少有一步改变了选择。该测试仅改变习惯值，其他可见线索和随机流保持不变。是否有迁移收益请看配对对照。",
            "ok",
        )
        + "</div>"
    )
    return out + "</section>"


def group_table(rows, dimension, names):
    return table(
        [
            "分组",
            "人数",
            "局数",
            "有胜负",
            "等权达成",
            "95% 模拟区间",
            "进度",
            "有效选择",
            "已见组合",
            "超预期损失",
        ],
        (
            [
                e(names.get(r[dimension], r[dimension])),
                ct(r["people"]),
                ct(r["episodes"]),
                ct(r["finished"]),
                pct(r["success"]),
                interval(r["estimate"]),
                pct(r["progress"]),
                num(r["choices"], 2),
                pct(r["familiar"]),
                pct(r["unexpected"]),
            ]
            for r in rows
        ),
        True,
    )


def challenge(z, names):
    x = z["curves"]
    body = head(
        "progression",
        "难度与持续变化",
        "全样本 · 目标档表示开局时的任务范围。到达后段的群体已经经过筛选，不能据此比较未经筛选的难度。",
    )
    g = "<h3>按开局目标</h3>" + group_table(x["tiers"], "tier", {})
    g += details("能力分组", group_table(x["abilities"], "ability", names["ability"]))
    g += details("品类偏好分组", group_table(x["tastes"], "taste", names["taste"]))
    g += details("逐局序的样本量与模拟区间", group_table(x["epochs"], "epoch", {}))
    body += panel(g)

    def stage(rows, key):
        return table(
            [
                "阶段",
                "到达身份",
                "身份到达率",
                "到达局数",
                "有结算访问",
                "条件达成",
                "95% 模拟区间",
                "回合或窗口 P10 / 50 / 90",
                "平均损失",
            ],
            (
                [
                    e(r[key]),
                    ct(r["people"]),
                    pct(r["reach"]),
                    ct(r["reached_runs"]),
                    ct(r["finished"]),
                    pct(r["success"]),
                    interval(r["estimate"]),
                    " / ".join(num(r["turns"][q], 1) for q in ("p10", "p50", "p90")),
                    num(r["damage"], 2),
                ]
                for r in rows
            ),
            True,
        )

    g = "<h3>经过各阶段的身份</h3>"
    if z["areas"]:
        g += stage(z["areas"], "district")
    g += details("逐段条件达成与时长", stage(z["stages"], "stage"))
    g += '<p class="small">身份到达率分母为至少有一局有效记录的身份。场景成功率按已到达且完成结算的身份与组等权。回合取每段观测到的不同回合编号，不重复计算同一回合内的多次输入。</p>'
    return body + '<div style="margin-top:14px">' + panel(g) + "</div></section>"


def contrasts(z, names):
    out = head(
        "controls",
        "配对对照",
        "全样本 · 同一身份和种子各自从相同起点克隆。差值取左侧减右侧，单位为百分点。分支局数另计。",
    )
    out += (
        '<div style="margin-bottom:14px">'
        + note("".join("<p>" + e(t) + "</p>" for t in z["judgement"]["notes"]))
        + "</div>"
    )
    for suite in z["controls"]:
        h = suite["counts"]
        title = f"""<div class="row"><h3>{e(suite["name"])}　·　第 {suite["epoch"]} 局后的对照</h3>
        {link("../controls/" + suite["name"] + "/summary.json", "全量对照 JSON ↗")}</div>
        <p class="small">已跑 {ct(h["done"])} / {ct(h["planned"])} 个分支，暂缺 {ct(h["pending"])}，跳过 {ct(h["skipped"])}。{text([str(k) + " " + ct(v) for k, v in h["status"].items()])}。</p>"""
        cs = suite["contrasts"]
        lines = []
        for code, c in cs.items():
            ef = c["success"]
            mark = code in ("planning", "hold_plan") and not c["testable"]
            delta = pp(ef["estimate"]) if not mark else "N/A"
            lines.append(
                [
                    e(c["label"]),
                    ct(c["pairs"]),
                    ct(ef["blocks"]),
                    pct(c["left"]),
                    pct(c["right"]),
                    "<b>" + delta + "</b>",
                    interval(ef, pp) if not mark else "未发生计划",
                    " / ".join(ct(c[k]) for k in ("improved", "worse", "same")),
                    pp(c["progress"]["estimate"]),
                ]
            )
        title += table(
            ["干预", "配对", "块", "左", "右", "差值", "95% 模拟区间", "改善 / 反向 / 持平", "进度差"],
            lines,
            True,
        )
        title += '<p class="small">主检验使用陌生种子。复核使用另一批保留种子，身份不变。独立区间只针对单个对照，未作多重检验校正。区间包含零时方向尚不稳定。基线仅诊断能力边界。</p>'
        title += details(
            "各分支的终点与预算使用",
            table(
                ["分支", "局数", "正常达成", "平均进度", "发生前瞻", "终点"],
                (
                    [
                        e(k),
                        ct(v["n"]),
                        pct(v["success"]["estimate"]),
                        pct(v["progress"]["estimate"]),
                        ct(v["planning_used"]),
                        text([i + " " + ct(j) for i, j in v["status"].items()]),
                    ]
                    for k, v in suite["arms"].items()
                ),
                True,
            ),
        )
        title += cards(suite)
        out += '<div style="margin-bottom:14px">' + panel(title) + "</div>"
    body = "<h3>同一因素对群体的相反影响</h3>"
    if not z["crossover"]:
        body += "<p>在既定样本量和最小效应要求下，未找到可报告的方向反转。单组差异不能证明偏好。</p>"
    for entry in z["crossover"]:
        body += (
            '<div class="sep"></div><h4>'
            + e(entry["name"])
            + "　"
            + tag("两组区间均未跨零" if entry["confirmed"] else "探索 · 方向不稳", "neutral")
            + "</h4>"
        )
        for s in entry["groups"]:
            a = s["evidence"]
            nm = names.get(entry["dimension"], {}).get(s["group"], s["group"])
            body += f"""<p>{e(nm)}　{pp(s["value"])} 个百分点，{s["n"]} 对，模拟区间 {interval(s["interval"], pp)}。{e(a["player_id"])} 在种子 {a["game_seed"]} 的动作数变化为 {pts(a["actions"], 0)}，损失变化为 {pts(a["loss"], 0)}。{link("../" + a["left"], "左日志")}　{link("../" + a["right"], "右日志")}</p>"""
        body += '<p class="small">仅展示一对局面作复盘，相关行为变化可能由任务时长产生，尚不足以解释偏好或推断因果。</p>'
    out += panel(body)
    return out + "</section>"


def retention(z):
    r = z["retention"]
    if not r:
        return ""
    body = head(
        "retry", "重开与退出", "只用于模拟重试敏感性。每次继续与停止取决于模型假设，无法估计真人留存。"
    )
    body += panel(
        table(
            ["耐心参数变化", "到达的选择点", "模拟继续", "条件占比"],
            (
                [pts(x["patience_delta"]), ct(x["opportunities"]), ct(x["continued"]), pct(x["retake"])]
                for x in r["scenarios"]
            ),
        )
        + f"<p>{e(r['caveat'])}</p>"
        + raw("实际记录", r["observed"])
    )
    return body + "</section>"


def branch_panel(z):
    if not z["branches"]:
        return ""
    b = "<h3>同一决策的替代验证</h3><p>回放原前缀，强制选择原动作或另一项已知动作，再用相同的策略随机流成对延续。只改变后续策略抽样。环境随机性仍受同一初始种子约束。</p>"
    rows = []
    for case in z["branches"]:
        a = dict(run=case["run"], epoch=case["epoch"], n=case["decision"])
        p = case["delta"]
        ref = link("../branches/" + case["token"] + "/result.json", case["criterion"])
        rows.append(
            [
                ref,
                anchor(
                    a, case["player"] + " · " + str(case["epoch"]) + " 局 D" + str(case["decision"])
                ),
                e(case["scene"]),
                e(case["before"]),
                e(case["after"]),
                pts(p["impact"], 1),
                pts(p["loss"], 1),
                pts(p["fee"], 1),
                ct(case["valid"]),
                ct(case["rescued"]) + " / " + ct(case["reversed"]),
            ]
        )
    b += table(
        [
            "证据",
            "局面",
            "场景",
            "原选择",
            "换成",
            "本手推进差",
            "净损差",
            "自付差",
            "有效对",
            "救回 / 反转",
        ],
        rows,
        True,
    )
    b += '<p class="small">差值为替代减原选择。救回指原败变胜，反转指原胜变败。每行是一个局面，多次延续并非多个独立玩家。自付差为零时，不能称作省下了费用。</p>'
    return panel(b)


def risks(z, opts, names):
    body = head(
        "issues",
        "优先验证的问题",
        "全样本 · 用组合信号寻找可复核的局面。所有建议均未改动项目。主要受众先验为"
        + ("、".join(names["taste"].get(k, k) for k in z["primary"]) or "未指定")
        + "。",
    )
    views = []
    if not z["risks"]:
        views.append(
            note("未达到优先筛选条件，或当前预设只做接入检查。样本不足、缺少可比条件也会造成空白。")
        )
    for i, r in enumerate(z["risks"], 1):
        a = r["evidence"]
        piece = f"""<div class="issue panel" id="case-{e(r["code"])}"><div>
        <span class="kicker">0{i}　/　</span>{tag(r["severity"], "warn")}　{tag(r["qualification"], "neutral")}
        <h3>{e(r["label"])}</h3><p>{e(r["signal"])}</p>
        <div class="nums">{ct(r["affected"])} / {ct(r["exposed"])} 个已曝光身份</div>
        <p class="small">主要受众内 {ct(r["core"])} / {ct(r["core_exposed"])}。筛选规则 {e(r["source"])}。</p>"""
        if a:
            piece += f"""<p>首个记录 {anchor(a)} · {e(a["run"].split("__")[1])}。当时选择「{e(a["title"])}」，推进 {num(a["impact"], 1)}，净损 {num(a["loss"], 1)}。</p>
            <p class="small mono">{e(a["origin"])}</p>""" + clip(cmd(a, opts))
        piece += (
            '<div style="margin-top:12px"><button data-issue="'
            + e(r["code"])
            + '">筛出对应的人和局 ↑</button></div></div>'
        )
        piece += (
            '<aside class="aside"><h4>其他解释</h4><p>'
            + e(r["against"])
            + "</p><h4>最小验证与回归指标</h4><p>"
            + e(r["test"])
            + "</p><h4>代价</h4><p>"
            + e(r["trade"])
            + "</p>"
        )
        trials = [
            b
            for b in z["branches"]
            if b["token"] in r.get("branches", []) and b["criterion"] == r["code"]
        ]
        if trials:
            piece += f'<p class="small">下表有 {ct(len(trials))} 个对应反事实局面，共 {ct(sum(b["valid"] for b in trials))} 对延续。</p>'
        else:
            piece += '<p class="small">当前预算内未找到已验证的对应分支，无法断言无解。</p>'
        piece += raw(
            "曝光、筛选与对照", {k: r[k] for k in ("sample", "discovery", "replication") if k in r}
        )
        piece += "</aside></div>"
        views.append(piece)
    if z["branches"]:
        views.append(branch_panel(z))
    views.append(
        details(
            "四类基础风险筛选的可判定分母",
            table(
                ["组合信号", "满足组合", "可判定身份"],
                (
                    [e(q["label"]), ct(q["affected"]), ct(q["exposed"])]
                    for q in z["audit_risks"].values()
                ),
                True,
            )
            + "".join(
                '<p class="small">' + e(q["signal"]) + " " + e(q["counter"]) + "</p>"
                for q in z["audit_risks"].values()
            )
            + '<p class="small">可判定为 0 表示缺少必要的对照、同难度重复或观测，结论为 N/A。</p>',
        )
    )
    return body + '<div class="stack">' + "".join(views) + "</div></section>"


DIMENSIONS = [
    ("达成本局目标", "success", pct, "仅统计正常胜负"),
    ("完成目标进度", "progress", pct, "含可判定的内容终点"),
    ("进度早晚差", "gain", pts, "首尾最多三局，百分点"),
    ("局序斜率", "slope", pts, "百分点 / 局，至少三局"),
    ("前十局早晚差", "gain10", pts, "要求前十次均有主动操作"),
    ("有效选择", "choices", lambda v: num(v, 2), "按可见后果去重，单位为种"),
    ("次佳即时差", "margin", lambda v: num(v, 2), "与次佳可比较结果的差额"),
    ("一项明显占优", "dominant", pct, "只有一项后果进入竞争带"),
    ("每手首次交互", "novelty", lambda v: num(v, 3), "按规则和语义去重"),
    ("已见组合", "familiar", pct, "同场相邻动作组合在过往局出现"),
    ("局内重复集中度", "repeat", pct, "最高频相邻组合的占比"),
    ("构筑集中度", "build", pct, "个人最常用的构筑动作占比"),
    ("超预期损失", "unexpected", pct, "实损超过模型预期"),
    ("推进预测偏差", "surprise", lambda v: pts(v, 2), "实际减预期，保留正负号"),
    ("有过成功的动作再奏效", "reproduce", pct, "限已重复使用的动作"),
    ("单手峰值", "burst", lambda v: num(v, 2), "每局最大实际推进量"),
    ("后手命中", "setup", pct, "有同场下一步的可比计划"),
    ("有更安全的可见选项", "avoid", pct, "限有净损失的可比步"),
    ("有损失后的阶段达成", "recovery", pct, "仅计有终点的阶段"),
    ("受击匹配预警", "hazard", pct, "限有可追溯外部威胁的受击动作"),
    ("被迫空转", "wait", pct, "对比仍可操作时的主动跳过"),
    ("同因失败复发", "recurrence", pct, "限此前已有失败原因的局"),
    ("下局重回原点的决策成本", "retry_cost", lambda v: num(v, 1), "限定下一局又回到同一段同一场景"),
]


def evidence(z, m, status, registry):
    body = head(
        "method",
        "覆盖、指标和复现",
        "全样本 · 先对每位身份求平均，再对交叉组等权。重复局随身份一起抽样。同种子号跨组共同重采样，95% 区间只描述模拟不确定性。",
    )
    fields = []
    for label, k, fmt, detail in DIMENSIONS:
        r = z["metrics"][k]
        fields.append(
            [
                e(label),
                fmt(r["estimate"]),
                interval(r, fmt),
                ct(r["people"]),
                ct(r["observations"]),
                ct(r["blocks"]),
                e(detail),
            ]
        )
    thresholds = m["config"]["thresholds"]
    metrics = details(
        "全部维度、条件分母与模拟区间",
        table(["指标", "等权估计", "95% 区间", "身份", "有效人局或人数", "块", "条件"], fields, True)
        + f'<p class="small">N/A 表示不适用、缺观测、少于 {thresholds["interval_clusters"]} 个独立种子块、支持不足或无法估计方差。身份级量每人只有一条观测。有效选择并不保证有策略深度，熟悉也不代表无聊。</p>',
    )
    c = z["coverage"]
    limits = note(
        "<p><b>已支持</b>　"
        + text(z["support"])
        + "</p><p><b>未验证或有边界</b>　"
        + text(z["limits"])
        + "</p>"
    )
    counts = details(
        "阶段、未到达内容与状态转移",
        table(
            ["流程状态", "到达身份", "到达局数"],
            ([e(k), ct(r["people"]), ct(r["episodes"])] for k, r in c.items()),
        )
        + "<p>未观测到的登记流程为 "
        + text(k for k in c if not c[k]["episodes"])
        + "。入口受任务范围、早败、路径或策略影响。结算可能只作为终点出现，未必还有交互。</p>"
        + table(["状态转移", "次数"], ([e(k), ct(v)] for k, v in z["transitions"].items()), True),
    )
    facts = [
        "registered",
        "version_tag",
        "protocol",
        "code_hash",
        "plan_hash",
        "config_hash",
        "metrics_hash",
        "scenario",
    ]
    provenance = raw(
        "引擎、源码、工作区摘要与实验版本",
        {
            **{k: m.get(k) for k in facts},
            **{
                k: m["source"].get(k)
                for k in (
                    "main",
                    "git",
                    "dirty",
                    "engine_version",
                    "source_hash",
                    "adapter",
                    "language",
                )
            },
            "measurement_hash": z["measurement_hash"],
            "status": {
                k: status.get(k)
                for k in ("elapsed_s", "workers", "python_mib", "largest_child_mib", "bytes")
            },
        },
    )
    budget = raw(
        "能力预算、风险阈值与探索性筛选",
        {
            k: m["config"][k]
            for k in (
                "abilities",
                "tastes",
                "thresholds",
                "wall_seconds",
                "step_cap",
                "softlock",
                "freeze",
                "forced",
                "master",
                "stats_seed",
            )
        }
        | dict(exploration=registry),
    )
    ends = " · ".join(f"{e(k)} {ct(v)}" for k, v in z["summary"]["stops"].items())
    body += (
        '<div class="stack">'
        + limits
        + panel(
            "<h3>终点与测量条件</h3><p>"
            + e(z["scope"])
            + "</p><p>"
            + ends
            + "</p>"
            + counts
            + metrics
            + budget
            + provenance
        )
    )
    body += panel("""<h3>下一轮真人试玩要核实什么</h3><ol>
    <li>第一次需要独立操作前，请指出本局目标和下一步可选项。记录能否在没有引导时完成，分开记下看不懂和按不动。</li>
    <li>面对报告中的同一局面，先说预期和下一步，再操作。观察损失后能否找到来源、是否会主动复现一次高收益操作。</li>
    <li>先独立玩，再交换两套条件的顺序。允许平局和没有偏好。分别问挑战、挫败、乐趣和重试理由，保留中止样本。</li></ol>
    <p class="small">前两层给出可观察行为及其结构，第三层是待检验的体验风险。第四层真人偏好预测尚未校准。本报告没有真人留存、乐趣分或心理诊断。</p>""")
    files = [
        ("SUMMARY.md", "Markdown 摘要"),
        ("../manifest.json", "冻结计划"),
        ("../analysis/overview.json", "聚合 JSON"),
        ("../analysis/issues.json", "问题证据"),
        ("../analysis/players.csv", "身份表"),
        ("../analysis/episodes.csv", "逐局表"),
        ("../analysis/cohorts.csv", "群体表"),
        ("../analysis/curves.csv", "时间序列"),
        ("../analysis/scenes.csv", "场景表"),
        ("../analysis/stage-visits.csv", "每次访问"),
        ("../analysis/metrics.tsv", "指标定义"),
    ]
    body += panel(
        '<h3>本地数据与复现</h3><div class="inline">'
        + "".join(f'<a class="button" href="{e(a)}">{e(b)}</a>' for a, b in files)
        + '</div><p class="small">在安装目录执行档案中的命令。原始轨迹和规则快照仅供本地复核，含未发布内容，请勿对外共享。</p>'
    )
    return body + "</div></section>"


def render(z, m, status, registry, index, opts, extension="", scores=""):
    names = index["labels"]
    main = overview(z, m) + scores + filters(index) + opportunities(z) + extension + challenge(z, names)
    main += (
        contrasts(z, names) + retention(z) + risks(z, opts, names) + evidence(z, m, status, registry)
    )
    scripts = '<script src="assets/viewer.js"></script><script src="data/index.js"></script><script src="assets/index.js"></script>'
    return frame(
        z["project"] + " / " + z["id"],
        [
            ("#design-metrics", "设计指标"),
            ("#experience", "体验"),
            ("#filters", "筛选"),
            ("#players", "档案"),
            ("#insights", "玩法"),
            ("#controls", "对照"),
            ("#issues", "问题"),
            ("#method", "证据"),
        ],
        main,
        scripts,
    )
