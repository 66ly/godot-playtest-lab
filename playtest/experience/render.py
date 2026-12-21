"""The dashboard, standalone page, Markdown, CSV and brief share one measurement tree."""

from html import escape
from pathlib import Path

from ..common import atomic, dump
from ..present import frame, json_script
from ..stats import ratio, write_csv
from . import FILES
from .estimate import DIMS, PAIRED, points
from .findings import pct, pp

HERE = Path(__file__).parent
NOTE = (
    "行为比例先按每名玩家计算再取平均，主动继续率按选择次数计算。胜率差包含结果相同的配对。"
    "这些数字回答不同的问题，不能相加或当成玩家的满意度。"
)


def text(value):
    return escape(str(value), quote=True)


def mdtext(value):
    return (
        text(value)
        .replace("|", "&#124;")
        .replace("[", "&#91;")
        .replace("]", "&#93;")
        .replace("\n", " ")
    )


def interval(metric):
    bounds = metric["interval95"]
    if not bounds:
        return ""
    if metric["unit"] == "pp":
        return " 至 ".join(f"{v:+.2f}" for v in bounds) + " 个百分点"
    return " 至 ".join(f"{v:.1f}%" for v in bounds)


def column(data, k):
    return data["metric_names"][k] + ("（百分点）" if k in PAIRED else "（%）")


def links(report):
    return "".join(f'　<a href="{text(x["file"])}">{text(x["label"])} ↗</a>' for x in report["related"])


def export(folder, data):
    records = []
    for k, name in DIMS.items():
        v = data["groups"][0]["scores"][k]
        b = data["behavior"][k]
        strict = data["sensitivity"].get(k, {})
        peer = data["benchmark"]["metrics"].get(k, {})
        records.append(
            {
                "体验问题": name,
                "模拟行为": b["name"],
                "数值": b["value"],
                "单位": b["unit"],
                "诊断": v["diagnosis"],
                "95% 模拟区间": interval(b),
                "计算方法": data["methods"][k],
                "有效人数": v["people"],
                "合并分子": b["pooled_numerator"],
                "合并分母": b["pooled_denominator"],
                "全部配对数": v.get("n"),
                "独赢": v["numerator"] if k in PAIRED else None,
                "对照独赢": v.get("reverse"),
                "同胜同败": v.get("tied"),
                "胜率差（百分点）": b["value"] if k in PAIRED else None,
                "缺失说明": b["reason"],
                "样本提示": b["caution"],
                "更严格的定义": strict.get("name"),
                "更严格的比例（%）": points(strict.get("alternative")),
                "同类样本数": peer.get("n"),
                "同类分位": peer.get("percentile"),
                "基准说明": peer.get("reason") or data["benchmark"]["reason"],
            }
        )
    write_csv(folder / FILES["scores"], records)
    forecasts = []
    for row in data["predictions"]["questions"].values():
        mae = row.get("mae", {})
        forecasts.append(
            {
                "真人问卷": row["label"],
                "验证状态": row["status"],
                "平均回答预测（1–7）": row["estimate"],
                "原因": row["reason"],
                "训练内容数": row.get("train", {}).get("contents"),
                "验证内容数": row.get("test", {}).get("contents"),
                "训练人数": row.get("train", {}).get("people"),
                "验证人数": row.get("test", {}).get("people"),
                "模型平均绝对误差": mae.get("model"),
                "均值基准误差": mae.get("constant"),
                "仅通关率基准误差": mae.get("success"),
                "验证误差P90": row.get("error90"),
                "同时胜出内容数": row.get("wins"),
            }
        )
    write_csv(folder / FILES["validation"], forecasts)
    groups = []
    windows = []
    for g in data["groups"]:
        group = {
            "分组": g["label"],
            "编号": g["index"],
            "熟练度": g["ability"],
            "偏好": g["taste"],
            "人数": g["n"],
            "有效局数": g["episodes"],
            **{column(data, k): g["behavior"][k]["value"] for k in DIMS},
        }
        for k in PAIRED:
            v = g["scores"][k]
            group.update(
                {
                    DIMS[k] + label: item
                    for label, item in (
                        ("独赢", v["numerator"]),
                        ("反向独赢", v["reverse"]),
                        ("结果相同", v["tied"]),
                        ("实际胜率差（百分点）", g["behavior"][k]["value"]),
                    )
                }
            )
        for k, name in DIMS.items():
            group[name + "分母"] = g["behavior"][k]["pooled_denominator"]
            group[name + "区间"] = interval(g["behavior"][k])
        groups.append(group)
        for w in g["extra"]["windows"]:
            windows.append(
                {
                    "分组": g["label"],
                    "编号": g["index"],
                    "起始局": w["start"],
                    "截止局": w["end"],
                    "有效局数": w["runs"],
                    "有新互动": w["new"],
                    "可评估重玩": w["eligible"],
                    "新发现占比（%）": points(ratio(w["new"], w["eligible"])),
                    "平均新互动数": ratio(w["distinct"], w["eligible"]),
                    "失败": w["loss"],
                    "自然胜负": w["finished"],
                }
            )
    write_csv(folder / FILES["groups"], groups)
    write_csv(folder / FILES["windows"], windows)
    people = []
    for p in data["players"].values():
        person = {
            "玩家": p["id"],
            "熟练度": data["labels"]["ability"][p["ability"]],
            "偏好": data["labels"]["taste"][p["taste"]],
            "编号": p["cell"],
            "有效局数": p["episodes"],
            "共同地图块": p["block"],
            **{column(data, k): p["behavior"][k]["value"] for k in DIMS},
            "观察": p["advice"],
            "常用起手": p["opener"][0] if p["opener"] else None,
            "起手次数": p["opener"][1] if p["opener"] else None,
            "起手样本": p["opener"][2] if p["opener"] else None,
        }
        for k in PAIRED:
            v = p["contrasts"][k]
            for label, field in (("独赢", "numerator"), ("对照独赢", "reverse"), ("结果相同", "tied")):
                person[DIMS[k] + label] = v[field]
        for k, (a, b) in p["counts"].items():
            person[DIMS[k] + "合并分子"] = a
            person[DIMS[k] + "合并分母"] = b
        person["缺失说明"] = "　".join(f"{DIMS[k]}　{s}" for k, s in p["reasons"].items())
        people.append(person)
    write_csv(folder / FILES["players"], people)


def md_table(head, values):
    def row(vals):
        return "| " + " | ".join(mdtext(v) for v in vals) + " |"

    return [row(head), "|" + "---|" * len(head), *[row(v) for v in values], ""]


def context(data):
    item = data.get("context")
    if item and item["url"].startswith("https://") and not any(ch in item["url"] for ch in " ()\n<>"):
        return item
    return None


def evidence_sections(data):
    peer, forecast = data["benchmark"], data["predictions"]
    rows = []
    for k, entry in peer["metrics"].items():
        count = entry["n"]
        if entry["percentile"] is None:
            rows.append([data["metric_names"][k], count, "—", "—", entry["reason"]])
            continue

        def show(x):
            return pp(x) + " 个百分点" if k in PAIRED else pct(x)

        rows.append(
            [
                data["metric_names"][k],
                count,
                f"P{entry['percentile']:g}",
                show(entry["median"]),
                " 至 ".join(show(v) for v in entry["iqr"]),
            ]
        )
    yield (
        "2　同类游戏基准",
        peer["reason"],
        ["行为", "独立游戏", "本作分位", "同类中位数", "中间 50% 或缺失原因"],
        rows,
    )
    rows = []
    note = forecast["reason"]
    if forecast.get("model"):
        note += (
            " 用新玩家对未见内容的平均回答检验预测。误差越小越好。每道题满分 7，最低 1。"
            "P90 是留出样本中绝对误差的第 90 百分位。"
        )
        for q in forecast["questions"].values():
            errors = q.get("mae", {})

            def number(x):
                return "—" if x is None else f"{x:.2f}"

            tested = q["test"]["contents"]
            rows.append(
                [
                    q["label"],
                    number(q["estimate"]),
                    f"{q['train']['contents']} / {tested}",
                    number(errors.get("model")),
                    number(errors.get("constant")),
                    number(errors.get("success")),
                    number(q.get("error90")),
                    q["reason"] or f"{q['wins']} / {tested} 项同时胜出",
                ]
            )
    else:
        note += " 游玩乐趣、挑战、挫败和当下再玩意愿均待校准。"
    yield (
        "3　真人体验预测",
        note,
        [
            "问卷题",
            "预测均值",
            "训练 / 验证内容",
            "模型误差",
            "均值误差",
            "仅通关率误差",
            "误差 P90",
            "验证结果",
        ],
        rows,
    )


def evidence_panel(data):
    sections = []
    for title, note, headers, rows in evidence_sections(data):
        table = ""
        if rows:
            columns = "".join(f"<th>{text(x)}</th>" for x in headers)
            body = "".join(
                "<tr>" + "".join(f"<td>{text(x)}</td>" for x in row) + "</tr>" for row in rows
            )
            table = (
                f'<div class="xp-overflow" tabindex="0"><table><thead><tr>{columns}</tr></thead>'
                f"<tbody>{body}</tbody></table></div>"
            )
        sections.append(f"<section><h3>{text(title)}</h3><p>{text(note)}</p>{table}</section>")
    ctx = context(data)
    if ctx:
        sections.append(
            f'<aside><b>研究参照　</b>{text(ctx["note"])} <a href="{text(ctx["url"])}" rel="noreferrer">{text(ctx["label"])} ↗</a></aside>'
        )
    return '<div class="xp-validation" id="xp-validation">' + "".join(sections) + "</div>"


def md_section(data):
    observed = data["behavior"]
    lines = ["## 游戏体验诊断", "", "### 1　模拟行为", "", NOTE, ""]
    lines += md_table(
        ["体验问题", "实际观测", "结果", "如何解读"],
        [
            [label, observed[k]["name"], observed[k]["display"], observed[k]["diagnosis"]]
            for k, label in DIMS.items()
        ],
    )
    for heading, note, headers, rows in evidence_sections(data):
        lines += ["### " + heading, "", mdtext(note), ""]
        if rows:
            lines += md_table(headers, rows)
    ctx = context(data)
    if ctx:
        lines += [f"**研究参照**　{mdtext(ctx['note'])} [{mdtext(ctx['label'])}]({ctx['url']})", ""]
    lines += [
        "[查看个人记录、公式和回放](experience.html)　·　[行为与同类基准 CSV](../analysis/experience-scores.csv)"
        "　·　[问卷验证 CSV](../analysis/experience-validation.csv)"
        "　·　[分组 CSV](../analysis/experience-groups.csv)　·　[逐人 CSV](../analysis/experience-players.csv)"
        "　·　[分段 CSV](../analysis/experience-windows.csv)",
        "",
    ]
    for item in data["related"]:
        lines += [f"[{mdtext(item['label'])}]({item['file']})", ""]
    lines += ["### 主要发现与可验证的改动", ""]
    for x in data["findings"]:
        lines.extend(
            [
                "**" + mdtext(x["title"]) + "**　" + mdtext(x["observation"]),
                "",
                mdtext(x["limit"]),
                "",
                "**建议测试**　" + mdtext(x["test"]),
                "",
            ]
        )
    if data["gaps"]:
        lines += ["### 还有哪些问题答不了？", ""]
        lines += ["- **" + mdtext(k) + "**　" + mdtext(v) for k, v in data["gaps"].items()] + [""]
    for field, other, title in (
        ("taste", "ability", "按预设玩法偏好"),
        ("ability", "taste", "按熟练度"),
    ):
        lines += [f"### {title}", ""]
        lines += md_table(
            ["分组", "人数", *[data["metric_names"][k] for k in list(DIMS)[:-1]]],
            [
                [g["label"], g["n"], *[g["behavior"][k]["display"] for k in list(DIMS)[:-1]]]
                for g in data["groups"]
                if g[field] and not g[other]
            ],
        )
    lines += ["### 重玩后还会用出新互动吗？", ""]
    lines += md_table(
        ["局序", "有新互动 / 可评估重玩", "出现比例", "每局首次互动数", "失败 / 有胜负"],
        [
            [
                str(w["start"]) if w["start"] == w["end"] else f"{w['start']}–{w['end']}",
                f"{w['new']:,} / {w['eligible']:,}" if w["eligible"] else "—",
                pct(w["new"] / w["eligible"]) if w["eligible"] else "—",
                f"{w['distinct'] / w['eligible']:.2f}" if w["eligible"] else "—",
                f"{w['loss']:,} / {w['finished']:,}" if w["finished"] else "—",
            ]
            for w in data["groups"][0]["extra"]["windows"]
        ],
    )
    lines += [
        "第一局用来建立个人记录。换外观和坐标不算新发现。胜率差按全部配对计算，其他比例按有记录的模拟玩家平均，自主继续按选择次数统计。"
        "区间只反映抽样波动。玩法偏好由模型预先设定。",
        "",
        "### 如何计算",
        "",
    ]
    lines += md_table(
        ["行为", "计算方法", "95% 模拟区间"],
        [[observed[k]["name"], data["methods"][k], interval(observed[k]) or "—"] for k in DIMS],
    )
    for k in PAIRED:
        for i, study in enumerate(data["studies"][k]):
            n = study["n"]
            effect = pp(ratio(study["gain"] - study["loss"], n))
            label = "主表采用" if i == 0 else "另列对照"
            lines.append(
                f"- {DIMS[k]}　{label} `{study['name']}`，共 {n:,} 对，独赢 {study['gain']:,} 对，"
                f"反向独赢 {study['loss']:,} 对，同胜同败 {n - study['gain'] - study['loss']:,} 对。"
                + (
                    "本批没有实际推演。"
                    if k == "planning" and not study["tested"]
                    else f"全部配对的胜率差为 {effect} 个百分点。"
                    if n
                    else ""
                )
                + f"该批对照的区间设置为重抽 {study['net_design']['draws']:,} 次。"
            )
    lines += [
        "",
        "默认优先使用覆盖人数较多且无执行错误的完整实验。同等覆盖下优先独立复测，再按轮数、局序和名称选择。"
        "各批数据不重复合并。",
        "",
    ]
    return "\n".join(lines) + "\n"


def static_table(data):
    scores = data["behavior"]
    body = []
    for k, name in DIMS.items():
        row = scores[k]
        color = "pressure" if k in ("challenge", "friction") else ""
        body.append(
            f'<tr><th scope="row">{text(row["name"])}<small>{name}</small></th><td class="{color}">{text(row["display"])}</td>'
            f"<td>{text(row['diagnosis'])}</td></tr>"
        )
    return (
        '<table class="xp-table"><thead><tr><th>实际观测</th><th>结果</th><th>如何解读</th></tr></thead>'
        "<tbody>" + "".join(body) + "</tbody></table>"
    )


def evidence_list(data, inline=False):
    result = []
    for i, item in enumerate(data["findings"]):
        rows = []
        proof = data["groups"][0]["proof"]
        for k in item["tags"]:
            if k in proof:
                pid, ep, n = proof[k]
                rows.append(
                    f'<a href="players/{text(pid)}.html#e={ep}&amp;d={n}">'
                    f"{text(pid)} · 第 {ep} 局 D{n} ↗</a>"
                )
        if item["dimension"] == "discovery":
            windows = data["groups"][0]["extra"]["windows"]
            trend = "".join(
                f"<li>第 {w['start']}"
                + (f"–{w['end']}" if w["start"] != w["end"] else "")
                + f" 局 <strong>{pct(w['new'] / w['eligible'])}</strong>"
                + f"<small>{w['new']:,} / {w['eligible']:,}</small></li>"
                for w in windows
                if w["eligible"]
            )
            trend = (
                '<ul class="xp-trend-inline" aria-label="出现新互动的局数占比">' + trend + "</ul>"
                if trend
                else ""
            )
        else:
            trend = ""
        hint = "" if not rows else '<p class="xp-evidence">' + "　".join(rows) + "</p>"
        title = text(item["title"])
        detail = (
            f'<p>{text(item["observation"])}</p>{trend}<p class="small">{text(item["limit"])}</p>'
            f"<p><b>建议测试　</b>{text(item['test'])}</p>{hint}"
        )
        if inline and i >= 3:
            result.append(f"<details><summary>{title}</summary>{detail}</details>")
        else:
            result.append(f"<article><h3>{i + 1:02}　{title}</h3>{detail}</article>")
    if data["gaps"]:
        items = "".join(f"<li><b>{text(k)}</b>　{text(v)}</li>" for k, v in data["gaps"].items())
        result.append(
            "<details><summary>还有哪些问题答不了？</summary><ul>" + items + "</ul></details>"
        )
    return '<div class="xp-findings">' + "".join(result) + "</div>"


def inline_section(data):
    return (
        '<section id="experience" class="section xp"><div class="row"><h2>游戏体验诊断</h2>'
        '<div class="row"><a href="#priority-findings">主要发现与建议 ↓</a>'
        '<a class="xp-link" href="experience.html">分组、个人记录和算法 ↗</a></div></div>'
        '<h3>1　模拟行为</h3><div class="xp-card">' + static_table(data) + "</div>"
        '<p class="small">'
        + NOTE
        + links(data)
        + "</p>"
        + evidence_panel(data)
        + '<h3 id="priority-findings">本次发现与修改建议</h3>'
        + evidence_list(data, True)
        + "</section>"
    )


def standalone(data):
    heading = text(data["project"])
    count = data["summary"]
    sub = f"{count['identities']:,} 个身份　·　{count['complete']:,} 局有效记录　·　{count['exceptions']:,} 局异常或截断"
    extra = links(data)
    main = f"""<div class="xp xp-page">
    <div class="row"><div><p class="eyebrow">{heading}　/　{text(data["id"])}</p>
    <h1>游戏体验诊断</h1><p class="small">{sub}</p></div><div class="row"><a class="xp-link" href="#xp-findings">主要发现与建议 ↓</a><a href="../analysis/experience-scores.csv" download>下载总表</a></div></div>
    <h2>1　模拟行为</h2><div id="xp-scores" class="xp-card"><div class="xp-filters">
    <label>熟练度<select id="xp-ability"><option value="">全部水平</option></select></label>
    <label>玩法偏好<select id="xp-taste"><option value="">全部偏好</option></select></label>
    <label>模拟玩家<select id="xp-player"><option value="">看整组</option></select></label>
    <button type="button" id="xp-reset">全体玩家</button><span id="xp-label" aria-live="polite"></span></div>
    <p id="xp-advice" hidden></p>
    <div id="xp-live">{static_table(data)}</div></div><p class="small">{NOTE}</p>
    <p class="small">点击指标查看计算方法、样本量和回放。下方同类基准和问卷预测仅对应全体样本。{extra}</p>
    {evidence_panel(data)}
    <section id="xp-groups" class="section"><div class="row"><h2>不同玩家的行为</h2>
    <label>对照方式<select id="xp-kind"><option value="taste">玩法偏好</option><option value="ability">熟练度</option><option value="cell">交叉分组</option></select></label>
    </div><div class="xp-card xp-overflow" id="xp-matrix" tabindex="0"></div>
    <p class="small">点击组名切换。偏好由模型事先设定，真实偏好和市场比例仍待调查。自主继续只看全体样本。</p></section>
    <section id="xp-trend" class="section"><h2>重玩后还会用出新互动吗？</h2><p class="small" id="xp-period"></p>
    <div id="xp-windows" class="xp-card"></div></section>
    <section id="xp-findings" class="section"><h2>全体样本的发现与建议</h2>
    <p class="small">下列结论来自完整实验，不随上方人群筛选改变。建议是需要验证的设计假设。</p>{evidence_list(data)}</section>
    <section id="xp-source" class="section"><h2>数据和计算方法</h2>
    <div class="xp-card xp-meta"><p>先计算每名玩家的比例，再取人均值。多种近似选择占比先按局平均。合并计数供核对，直接相除可能得到不同结果。模型主动继续率按选择次数计算。</p>
    <p>胜率差按所有合格配对计算。改变胜负的配对少于 {data["limits"]["min_changes"]} 对时会标注样本提示。模拟行为的 95% 区间按共享地图编号整块重抽 {data["limits"]["draws"]:,} 次，保留同一人的所有记录。可用块少于 {data["limits"]["min_blocks"]} 个或没有可估计的变异时不展示。样本完整且分组均衡时，胜率差的区间沿用原对照的重抽次数，分组另设随机种子。分组对照只适合发现线索。</p>
    <p>多批对照各自列出。优先采用无执行错误、覆盖人数较多的批次。同等覆盖时先取独立复测，再按轮数、局序和名称选择。不会按效果大小挑选。</p>
    <div id="xp-studies"></div><div class="xp-downloads">
    <a href="../analysis/experience-groups.csv">分组行为 CSV ↓</a><a href="../analysis/experience-players.csv">逐人记录 CSV ↓</a>
    <a href="../analysis/experience-validation.csv">问卷验证 CSV ↓</a>
    <a href="../analysis/experience-windows.csv">重玩趋势 CSV ↓</a><a href="../analysis/experience.json">机器可读 JSON ↗</a>
    <a href="SUMMARY.md">完整摘要 ↗</a></div></div></section></div>"""
    scripts = '<script src="data/experience.js"></script><script src="assets/experience.js"></script>'
    nav = [
        ("index.html", "报告首页"),
        ("#xp-groups", "分组对照"),
        ("#xp-findings", "发现与建议"),
        ("#xp-source", "数据"),
    ]
    return frame(data["project"] + " · 游戏体验诊断", nav, main, scripts)


def save(path, data):
    dump(path / FILES["data"], data)
    export(path, data)
    atomic(path / "report/assets/experience.js", (HERE / "page.js").read_bytes())
    atomic(path / "report/data/experience.js", "window.EXPERIENCE=" + json_script(data) + "\n")
    atomic(path / FILES["page"], standalone(data))
