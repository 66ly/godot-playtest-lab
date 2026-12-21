"""One set of judgements, rendered offline. No game data enters executable JS."""

import base64
import hashlib
import math
import re
from html import escape
from pathlib import Path

from ..common import atomic, clean_id
from ..stats import write_csv
from . import cohorts

HERE = Path(__file__).parent
LABEL = {"fail": "偏离目标", "watch": "待核实", "unknown": "证据不足", "pass": "已达标"}
COUNTS = {"pass": "passed", "watch": "watch", "fail": "failed", "unknown": "unknown"}
PARTIAL = "能评估的目标不到一半。请先补足证据，暂缓解读达成度。"
OTHER = (
    "这些指标有观测值，但尚未设置目标，不计入达成度或覆盖率。设置新目标时请使用对应的指标编号和单位。"
)
NOTE = (
    "分母包含全部目标。达成度只计已达标的项目，覆盖率还计入待核实和偏离目标的项目。真人感受需另行验证。"
)
OFFERS = "同一次菜单里，相同类别只计一次出现。选择率按选中次数除以出现次数计算。这里包含菜单入口，频率不能说明整套构筑的强弱。"
HELP = "胜率差用百分点表示，例如从 40% 升到 45% 就是增加 5 个百分点。95% 区间反映模拟中的抽样波动。判断采用舍入前的原始数值。"
COLUMNS = (
    "编号",
    "维度",
    "检查项目",
    "适用人群",
    "判断",
    "优先级",
    "硬性目标",
    "实测指标",
    "数值",
    "单位",
    "区间下界",
    "区间上界",
    "设计目标",
    "目标下界",
    "目标上界",
    "观测数",
    "模拟玩家",
    "种子块",
    "判断依据",
    "计算方法",
    "局限",
    "其他解释",
    "建议",
    "如何复测",
    "证据路径（相对 report 目录）",
)


def e(val):
    return escape(str(val) if val is not None else "", quote=True)


def md(val):
    """Plain report text remains plain in a table or a paragraph."""
    text = " ".join(e(val).splitlines())
    return re.sub(r"([\\|\[\]*_~\x60])", lambda x: f"&#{ord(x[1])};", text)


def local_link(value):
    """Allow references within the experiment. Never turn input into an external URL."""
    if isinstance(value, str) and re.fullmatch(
        r"(?:\.\.?/)?(?:[A-Za-z0-9_][A-Za-z0-9._-]*/)*[A-Za-z0-9_][A-Za-z0-9._-]*"
        r"\.(?:html|csv|md|json)(?:[?#][A-Za-z0-9_.%&=+~-]+)?",
        value,
    ):
        return value
    return None


def evidence(metric):
    if metric.get("proof"):
        player, epoch, decision = metric["proof"]
        yield (
            f"players/{clean_id(player)}.html#e={int(epoch)}&d={int(decision)}",
            f"回放 · {player} 第 {epoch} 局 D{decision}",
        )
    link = local_link(metric.get("link"))
    if link:
        yield link, "查看实验记录"


def number(x):
    if x is None:
        return "—"
    if 0 < abs(x) < 0.01:
        return f"{x:.2g}"
    return f"{x:,.2f}".rstrip("0").rstrip(".")


def measure(x, unit):
    if x is None:
        return "—"
    if unit == "pp":
        return f"{'+' if x > 0 else ''}{x:.2f} 个百分点" if abs(x) >= 0.01 else number(x) + " 个百分点"
    return number(x) + ("" if unit == "%" else " ") + unit


def interval(metric):
    pair = metric.get("interval95")
    if not pair:
        return "未估计"
    low, high = pair
    unit = metric["unit"]
    if unit == "pp":
        return f"{measure(low, unit).split()[0]} 至 {measure(high, unit)}"
    return f"{measure(low, unit) if unit == '%' else number(low)} 至 {measure(high, unit)}"


def sample(metric):
    return "　·　".join(
        f"{number(metric.get(key))} {title}"
        for key, title in (("n", "条观测"), ("people", "名模拟玩家"), ("blocks", "个种子块"))
        if metric.get(key) is not None
    )


def breakdown(metric):
    d = metric.get("details") or {}
    q = d.get("quantiles") or {}
    if q.get("p50") is not None:
        yield f"回合分布　P10 {number(q['p10'])}，中位数 {number(q['p50'])}，P90 {number(q['p90'])}。"
    if d.get("early") is not None and d.get("late") is not None:
        yield f"平均每手收益从 {number(d['early'])} 变为 {number(d['late'])}。"
    if d.get("categories"):
        yield f"实际记录到 {number(d['categories'])} 个类别。"
    if d.get("coverage") is not None and d.get("total"):
        yield f"可分类 {number(d['eligible'])} / {number(d['total'])} 局，占 {number(d['coverage'])}%。"
    if d.get("statuses"):
        yield "异常记录　" + "、".join(f"{k} {number(v)} 局" for k, v in sorted(d["statuses"].items()))
    if d.get("pooled_numerator") is not None and metric["n"]:
        yield f"合并计数 {number(d['pooled_numerator'])} / {number(metric['n'])}。按人或按局平均时，结果可能与这个比值不同。"
    if "numerator" in d and metric["unit"] == "%" and d.get("denominator"):
        yield f"合并计数 {number(d['numerator'])} / {number(d['denominator'])}。"


def distribution(metric):
    methods = (metric.get("details") or {}).get("distribution") or []
    return sorted(methods, key=lambda r: -r["count"])[:5]


def frequency(row):
    end = "finished" in row
    count = number(row["count"]) + (" 局" if end else " 次")
    label = f"{count} · {pct(row['share'])}"
    if end:
        label += (
            f"　胜出 {number(row['wins'])} / {number(row['finished'])} 局"
            if row["finished"]
            else "　未分胜负"
        )
    return label


def experiment_type(item):
    return "单局复盘" if item.get("kind") == "branch" else "机制实验"


def contrast(item):
    if item.get("experiment_a") and item.get("experiment_b"):
        yield f"A 组 {item['experiment_a']}　·　B 组 {item['experiment_b']}"
    metric = item.get("metric")
    if metric and metric.get("interval95"):
        yield "95% 模拟区间　" + interval(metric)


def export(path, rows):
    def record(c):
        m = c["metric"]
        return (
            c["id"],
            c["dimension"],
            c["name"],
            c["audience"],
            LABEL[c["status"]],
            c["priority"],
            "是" if c["critical"] else "否",
            m["name"],
            m["value"],
            m["unit"],
            *(m.get("interval95") or [None, None]),
            c["target"],
            c.get("min"),
            c.get("max"),
            m.get("n"),
            m.get("people"),
            m.get("blocks"),
            c["reason"],
            m["basis"],
            m["limitation"],
            c["alternative"],
            c["action"],
            c["verify"],
            " ".join(url for url, _ in evidence(m)),
        )

    def protect(x):
        # Also guard formulas preceded by spaces or a BOM. Leave signed numbers numeric.
        if isinstance(x, str) and x.lstrip(" \t\r\n\ufeff")[:1] in ("=", "+", "-", "@"):
            return "'" + x
        return x

    write_csv(path, [dict(zip(COLUMNS, map(protect, record(c)))) for c in rows], COLUMNS)


def conclusion(overall):
    if overall["blocked"]:
        return "硬性目标未达标"
    if overall["measured"] and limited(overall):
        return f"仍有 {overall['unknown']} 项证据不足"
    return {
        "fail": "部分目标有偏差",
        "watch": "仍有目标待核实",
        "unknown": "暂时无法判断",
        "pass": "设计目标已达成",
    }[overall["status"]]


def limited(o):
    return o["measured"] * 2 < o["total"]


def more_metrics(r):
    used = {c["id"] for c in r["checks"]}
    return [
        (key, m)
        for key, m in sorted(r.get("measurements", {}).items())
        if key not in used and not m.get("cohort") and m.get("value") is not None
    ]


def pct(n):
    return "—" if n is None else number(n) + "%"


def downloads(files):
    return [
        ("目标配置 JSON", "../" + files["targets"]),
        ("明细 CSV", "../" + files["csv"]),
        ("完整数据 JSON", "../" + files["data"]),
    ]


def reading(c):
    """Keep rate direction visible even when the question is phrased as its complement."""
    m = c["metric"]
    name = m["name"].removeprefix(c["audience"] + "的")
    title = name + " " if m["name"] != c["name"] else ""
    return title + measure(m["value"], m["unit"])


def markdown(r, picks):
    o, p, s = r["overall"], r["profile"], r["summary"]
    lines = [
        f"# 游戏设计健康诊断 · {md(r['project'])}",
        "",
        f"**{conclusion(o)}**　{md(r['id'])} · {s['players']:,} 名模拟玩家 · {s['runs']:,} 局",
        "",
        *([f"> **{o['unknown']} 项证据不足。** {PARTIAL}", ""] if limited(o) else []),
        f"**证据覆盖率**　{pct(o['coverage'])}（{o['measured']}/{o['total']}）　"
        f"目标达成度　{pct(o['attainment'])}（{o['passed']}/{o['total']}）",
        "",
        "　·　".join(f"{LABEL[k]} {o[v]} 项" for k, v in COUNTS.items()),
        "",
        NOTE,
        "",
        f"**{md(p['name'])}**　{md(p['description'])}　{md(p['origin'])}",
        "",
    ]
    if picks:
        lines += ["## 先看这几项", ""]
        for c in picks:
            lines += [
                f"- **{md(c['priority'])}　[{md(c['name'])}](health.html#goal-{clean_id(c['id'])})**　{md(c['action'])}"
            ]
        lines += [""]
    lines += [
        "## 全部目标",
        "",
        HELP,
        "",
        "| 检查项目 | 适用人群 | 实测 | 95% 区间 | 目标 | 判断 |",
        "|---|---|---|---|---|---|",
    ]
    for c in r["checks"]:
        m = c["metric"]
        label = LABEL[c["status"]] + (" · 硬性" if c["critical"] else "")
        cells = [
            c["name"],
            c["audience"],
            reading(c),
            interval(m),
            c["target"],
            label,
        ]
        lines.append("| " + " | ".join(map(md, cells)) + " |")
    lines += group_markdown(r)
    lines += ["", "## 证据与复测", ""]
    for c in r["checks"]:
        m = c["metric"]
        lines.extend(
            [
                f"### {md(c['dimension'])} · {md(c['name'])}",
                "",
                f"**{LABEL[c['status']]}**　{md(c['reason'])}",
                "",
                f"- **{md(m['name'])}**　{md(m['basis'])}　{md(sample(m))}",
                f"- 指标编号　{md(c['id'])}　·　{md(m['unit'])}",
            ]
        )
        for key, value in notes(c):
            lines.append(f"- **{key}**　{md(value)}")
        lines += ["- " + md(fragment) for fragment in breakdown(m)]
        for row in distribution(m):
            lines.append(f"- {md(row['method'])}　{md(frequency(row))}")
        lines += [f"- [{md(label)}]({url})" for url, label in evidence(m)]
        lines.append("")
    others = more_metrics(r)
    if others:
        lines += [
            "## 其余观测",
            "",
            OTHER,
            "",
            "| 指标编号 | 指标 | 实测 | 95% 区间 | 观测数 | 适用范围 |",
            "|---|---|---|---|---|---|",
        ]
        for k, m in others:
            cells = [
                k,
                m["name"],
                measure(m["value"], m["unit"]),
                interval(m),
                number(m["n"]),
                m["limitation"],
            ]
            lines.append("| " + " | ".join(map(md, cells)) + " |")
        lines.append("")
    if r.get("offers"):
        lines += [
            "## 构筑操作的出现与选择",
            "",
            OFFERS,
            "",
            "| 类别 | 出现次数 | 选中次数 | 选择率 |",
            "|---|---:|---:|---:|",
        ]
        for x in r["offers"]:
            lines.append(
                f"| {md(x['method'])} | {number(x['shown'])} | {number(x['taken'])} | {pct(x['rate'])} |"
            )
        lines.append("")
    for exp in r["experiments"]:
        lines += [
            f"## {experiment_type(exp)} · {md(exp['name'])}",
            "",
            *[md(x) + "\n" for x in contrast(exp)],
            md(exp["summary"]),
            "",
            md(exp["limitation"]),
            "",
            md(exp["action"]),
            "",
        ]
        if local_link(exp.get("link")):
            lines += [f"[查看实验记录]({exp['link']})", ""]
    lines += ["## 证据范围", ""]
    lines += ["- " + md(s) for s in r["gaps"] + r["context"]]
    lines += ["", f"{md(r['version'])} · {md(r['preset'])} · {md(r['source'])}", ""]
    links = [("交互报告", "health.html"), ("体验诊断", "experience.html"), *downloads(r["files"])]
    lines += ["　·　".join(f"[{k}]({v})" for k, v in links), ""]
    return "\n".join(lines)


def notes(c):
    for title, value in (
        ("局限", c["metric"]["limitation"]),
        ("其他解释", c["alternative"]),
        ("下一步", c["action"]),
        ("如何复测", c["verify"]),
    ):
        if value and value != c["reason"]:
            yield title, value


def range_plot(c):
    """Each independent axis includes the observation, its interval and all finite goals."""
    m = c["metric"]
    x, low, high = m["value"], c.get("min"), c.get("max")
    if x is None or (low is None and high is None):
        return ""
    bounds = m.get("interval95")
    points = [v for v in (x, low, high, *(bounds or [])) if v is not None]
    start, end = min(points), max(points)
    pad = (end - start) * 0.18 or max(abs(x) / 10, 1)
    left, right = start - pad, end + pad
    if m["unit"] == "%" and start >= 0 and end <= 100:
        left, right = max(left, 0), min(right, 100)
    if right <= left or not math.isfinite(right - left):
        return ""

    def pos(v):
        return 5 + 190 * ((v - left) / (right - left))

    a, b = pos(low if low is not None else left), pos(high if high is not None else right)
    line = ""
    if bounds:
        lo, hi = map(pos, bounds)
        line = f'<path d="M{lo:.2f} 6v8m0 -4H{hi:.2f}m0 -4v8" stroke="#213f40" stroke-width="1.6" fill="none"/>'
    return (
        '<svg class="range" viewBox="0 0 200 20" aria-hidden="true">'
        '<path d="M5 10H195" stroke="#c1d2cf" stroke-width="1.5"/>'
        f'<rect x="{a:.2f}" y="2" width="{max(2, b - a):.2f}" height="16" rx="2" fill="#bde8d6"/>'
        f'{line}<circle cx="{pos(x):.2f}" cy="10" r="4" stroke="#fff" stroke-width="1.3"/></svg>'
    )


def offers_table(rows):
    if not rows:
        return ""
    body = "".join(
        f'<tr><th scope="row">{e(x["method"])}</th><td>{number(x["shown"])}</td>'
        f"<td>{number(x['taken'])}</td><td>{pct(x['rate'])}</td></tr>"
        for x in rows
    )
    headings = "".join(
        f'<th scope="col"><button type="button" data-sort="{i}">{title}</button></th>'
        for i, title in enumerate(("类别", "出现次数", "选中次数", "选择率"))
    )
    return f"""<details id="offers"><summary>构筑操作的出现与选择 · {len(rows)} 类</summary>
    <p>{OFFERS}</p><table><thead><tr>{headings}</tr></thead><tbody>{body}</tbody></table></details>"""


def methods_table(metric):
    rows = distribution(metric)
    if not rows:
        return ""
    bars = "".join(
        f'<li><span>{e(v["method"])}</span><meter min="0" max="100" value="{float(v["share"])}" '
        f'aria-hidden="true"></meter><span>{e(frequency(v))}</span></li>'
        for v in rows
    )
    return f'<div class="methods"><strong>出现最多的 {len(rows)} 项</strong><ol>{bars}</ol></div>'


def data_note(key, m):
    meta = "".join(f"<p>{e(t)}</p>" for t in breakdown(m))
    links = "".join(f'<a href="{e(url)}">{e(title)} ↗</a>' for url, title in evidence(m))
    return f"""<p>{e(m["basis"])}</p><p class="meta">{e(sample(m))}</p>
        {meta}{methods_table(m)}<div class="links">{links}</div>
        <p class="meta">指标编号　<code>{e(key)}</code>　·　{e(m["unit"])}</p>"""


COHORT_NOTE = "每人各归入一组能力和一种偏好，两张表来自同一批人。近似选择和连续达成采用常规口径，严格口径另列。前瞻和记忆列表示配对胜率差，单位为百分点。带 * 的结果只作描述，— 表示未测到。组间差异不代表真人喜好。"


def group_value(point):
    value = measure(point["value"], point["unit"])
    if point["value"] is None:
        return "—"
    return value.replace(" 个百分点", "") + (" *" if cohorts.limited(point) else "")


def subgroup_rows(r, kind):
    for g in r.get("cohorts", []):
        if g["kind"] == kind:
            yield (
                g,
                [(g["metrics"][key], r["measurements"][g["metrics"][key]]) for key in cohorts.COLUMNS],
            )


def group_markdown(r):
    if not r.get("cohorts"):
        return []
    lines = ["", "## 模拟玩家分组", "", COHORT_NOTE, ""]
    for kind, title in [("ability", "能力"), ("taste", "偏好")]:
        lines += [
            "| " + title + " | 人数 | " + " | ".join(cohorts.COLUMNS.values()) + " |",
            "|---|---:|" + "---:|" * len(cohorts.COLUMNS),
        ]
        for g, entries in subgroup_rows(r, kind):
            fields = [g["name"], str(g["people"])] + [group_value(point) for _, point in entries]
            lines.append("| " + " | ".join(map(md, fields)) + " |")
        lines.append("")
    lines += ["[按组查看样本数、区间和证据](health.html#cohorts)", ""]
    return lines


def group_panel(r):
    if not r.get("cohorts"):
        return ""
    rows = []
    for kind, title in [("ability", "按能力"), ("taste", "按偏好")]:
        headers = "".join("<span>" + e(txt) + "</span>" for txt in cohorts.COLUMNS.values())
        rows.append(f'<div class="cohort-labels" aria-hidden="true"><b>{title}</b>{headers}</div>')
        for g, entries in subgroup_rows(r, kind):
            visible = []
            facts = []
            for label, (key, point) in zip(cohorts.COLUMNS.values(), entries):
                value = group_value(point)
                visible.append(f"<span><small>{e(label)}</small>{e(value)}</span>")
                limits = "仅作描述" if cohorts.limited(point) else "95% 区间　" + interval(point)
                facts.append(
                    f"<div><h3>{e(point['name'])}　{e(measure(point['value'], point['unit']))}</h3>"
                    f'<p>{e(limits)}</p>{data_note(key, point)}<p class="meta">{e(point["limitation"])}</p></div>'
                )
            rows.append(
                f'<details class="cohort"><summary><b>{e(g["name"])} <em>{g["people"]} 人</em></b>'
                f'{"".join(visible)}</summary><div class="cohort-facts">{"".join(facts)}</div></details>'
            )
    return (
        f'<section id="cohorts"><h2>模拟玩家分组</h2><p class="intro">{COHORT_NOTE} 点开一行查看算法、样本和区间。</p>'
        + "".join(rows)
        + "</section>"
    )


def other_readings(r):
    rows = more_metrics(r)
    if not rows:
        return ""
    parts = []
    for key, m in rows:
        ci = f"95% 区间　{e(interval(m))}" if m.get("interval95") else "区间未估计"
        parts.append(f"""<details class="observation"><summary>
            <span>{e(m["name"])}<small>{e(key)}</small></span>
            <strong>{e(measure(m["value"], m["unit"]))}</strong><small>{ci}</small></summary>
            <div><p>{e(m["limitation"])}</p>{data_note(key, m)}</div></details>""")
    return f"""<details id="other"><summary>其余观测 · {len(rows)} 项</summary>
        <p>{OTHER}</p>{"".join(parts)}</details>"""


def check(c):
    m = c["metric"]
    status = c["status"]
    label = LABEL[status]
    value = e(measure(m["value"], m["unit"]))
    ci = f"95% 区间　{e(interval(m))}" if m.get("interval95") else ""
    critical = '<span class="hard">硬性目标</span>' if c["critical"] else ""
    priority = f"<b>{e(c['priority'])}</b>" if c["priority"] else ""
    subtitle = f"<small>{e(m['name'])}</small>" if m["name"] != c["name"] else ""
    body = "".join(f"<p><b>{title}</b>{e(value)}</p>" for title, value in notes(c))
    return f'''<details class="check {status}" id="goal-{clean_id(c["id"])}" data-status="{status}"
        data-dimension="{e(c["dimension"])}" data-audience="{e(c["audience"])}" data-hard="{int(c["critical"])}">
      <summary>
        <span class="question"><small>{priority}{e(c["dimension"])} · {e(c["audience"])}</small>{e(c["name"])}</span>
        <span class="result">{subtitle}<strong>{value}</strong><small>{ci}</small></span>
        <span class="target"><span>目标 </span>{e(c["target"])}{range_plot(c)}</span>
        <span class="decision"><span class="badge">{label}</span>{critical}</span>
      </summary>
      <div class="detail">
        <div><h3>判断依据</h3><p>{e(c["reason"])}</p>{body}</div>
        <div><h3>这项数据怎么算</h3>{data_note(c["id"], m)}</div>
      </div></details>'''


def focus_list(picks):
    if not picks:
        return ""
    parts = []
    for c in picks:
        value = e(reading(c))
        parts.append(f'''<li><a class="{c["status"]}" href="#goal-{clean_id(c["id"])}">
          <span class="rank">{e(c["priority"])}</span>
          <span><b>{e(c["name"])}</b><small>{e(c["audience"])} · {LABEL[c["status"]]} · {value}</small></span>
          <span>{e(c["action"])}</span><span aria-hidden="true">↘</span></a></li>''')
    return '<section><h2>先看这几项</h2><ol class="picks">' + "".join(parts) + "</ol></section>"


def experiment_list(items):
    if not items:
        return ""
    sections = {}
    for item in items:
        url = local_link(item.get("link"))
        link = f'<a href="{e(url)}">查看实验记录 ↗</a>' if url else ""
        parts = sections.setdefault(experiment_type(item), [])
        meta = "".join(f"<small>{e(line)}</small>" for line in contrast(item))
        parts.append(f"""<article><h3>{e(item["name"])}</h3>{meta}
          <p>{e(item["summary"])}</p><p>{e(item["limitation"])}</p><p>{e(item["action"])}</p>{link}</article>""")
    return "".join(
        f'<section><h2>{k}</h2><div class="experiments">' + "".join(v) + "</div></section>"
        for k, v in sections.items()
    )


def filters(r):
    o = r["overall"]
    statuses = {"": ("全部", o["total"]), **{k: (LABEL[k], o[COUNTS[k]]) for k in LABEL}}
    tabs = "".join(
        f'<button type="button" data-filter="{k}" aria-pressed="{str(not k).lower()}">{label} {n}</button>'
        for k, (label, n) in statuses.items()
        if n or not k
    )
    selects = ""
    for prop, label in (("dimension", "维度"), ("audience", "人群")):
        values = dict.fromkeys(c[prop] for c in r["checks"])
        if len(values) > 1:
            options = "".join(f'<option value="{e(v)}">{e(v)}</option>' for v in values)
            selects += f'<select aria-label="{label}" name="{prop}"><option value="">全部{label}</option>{options}</select>'
    hard = (
        '<label><input type="checkbox" name="hard" value="1"> 仅硬性目标</label>'
        if any(c["critical"] for c in r["checks"])
        else ""
    )
    return f"""<div class="filters" hidden>
      <div class="tabs" role="group" aria-label="按判断筛选">{tabs}</div>
      {selects}{hard}<button id="reset" type="button">重置</button>
      <output aria-live="polite"></output></div>"""


def hero(r):
    o, p, s = r["overall"], r["profile"], r["summary"]
    bar = "".join(
        f'<i class="{k}" style="flex:{int(o[field])}"></i>' for k, field in COUNTS.items() if o[field]
    )
    legend = "".join(f'<span class="{k}">{LABEL[k]} {o[field]}</span>' for k, field in COUNTS.items())
    headline = f"""<span>目标达成度</span><strong>{pct(o["attainment"])}</strong>
      <small>{o["passed"]} / {o["total"]} 项已达标</small>"""
    note = NOTE
    if limited(o):
        headline = f"""<span>证据不足</span><strong>{o["unknown"]} / {o["total"]}</strong>
            <small>项暂缓判断</small>"""
        note = PARTIAL + f"目前确认 {o['passed']} 项达标。"
    return f"""<section class="hero">
      <div><p class="project">{e(r["project"])}　/　{e(r["id"])}</p>
      <h1>游戏设计健康诊断</h1>
      <p class="batch">{s["players"]:,} 名模拟玩家 · {s["runs"]:,} 局 · {e(r["preset"])}</p>
      <p class="verdict">{conclusion(o)}</p>
      <div class="bar" aria-hidden="true">{bar}</div><div class="legend">{legend}</div></div>
      <div class="figures"><div>{headline}</div>
      <div><span>证据覆盖率</span><strong>{pct(o["coverage"])}</strong>
      <small>{o["measured"]} / {o["total"]} 项可评估</small></div>
      <p>{note}</p></div></section>
      <div class="profile"><div><b>{e(p["name"])}</b>　{e(p["description"])} <span>{e(p["origin"])}</span></div>
      <a href="../{e(r["files"]["targets"])}" download>下载目标配置 ↓</a></div>"""


def page(r, picks):
    css = (HERE / "health.css").read_text(encoding="utf-8")
    js = (HERE / "health.js").read_text(encoding="utf-8")
    script_hash = base64.b64encode(hashlib.sha256(js.encode()).digest()).decode("ascii")
    files = [("Markdown", "HEALTH.md"), *downloads(r["files"])]
    links = "".join(f'<a href="{e(v)}" download>{k} ↓</a>' for k, v in files)
    gaps = "".join(f"<li>{e(t)}</li>" for t in r["gaps"])
    context = "".join(f"<li>{e(t)}</li>" for t in r["context"])
    o = r["overall"]
    if limited(o):
        context = (
            f"""<li>目标达成度　{pct(o["attainment"])}（{o["passed"]} / {o["total"]}）。{NOTE}</li>"""
            + context
        )
    return f"""<!doctype html>
<html lang="zh-Hans">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; style-src 'unsafe-inline'; script-src 'sha256-{script_hash}'">
<title>游戏设计健康诊断 · {e(r["project"])} · Godot Playtest Lab</title>
<style>{css}</style></head>
<body id="top">
<header><nav aria-label="报告导航"><a href="index.html" class="brand">
<svg aria-hidden="true" viewBox="0 0 36 36" width="32" height="32"><rect width="36" height="36" rx="10" fill="#0b574c"/><path d="M9 25V13l9 6 9-11v16" stroke="#aefbd3" stroke-width="3" fill="none"/><circle cx="9" cy="25" r="3" fill="#ffc77c"/><circle cx="27" cy="9" r="3" fill="white"/></svg>
试玩实验室</a><a href="index.html">报告首页</a><a href="experience.html">体验诊断</a>
<a href="#checks">逐项检查</a>{'<a href="#cohorts">模拟玩家分组</a>' if r.get("cohorts") else ""}<a href="#data">导出</a></nav></header>
<main>{hero(r)}{focus_list(picks)}
<section id="checks"><h2>逐项检查</h2>
<p class="intro">展开查看判断依据和复测建议。<span class="chart-key"><i></i>目标　<b>●</b> 实测　<b>├─┤</b> 95% 区间。各行刻度独立。</span></p>
{filters(r)}
<div class="results"><div class="columns" aria-hidden="true">
<span>设计问题</span><span>实测结果</span><span>设计目标</span><span>判断</span></div>
{"".join(check(c) for c in r["checks"])}
<p id="empty" hidden>没有符合筛选条件的目标。请调整条件或重置筛选。</p></div>
{offers_table(r.get("offers"))}{other_readings(r)}</section>
{group_panel(r)}
{experiment_list(r["experiments"])}
<section id="data"><h2>证据范围与数据</h2>
<div class="info"><p>{HELP}</p>{"<h3>还缺哪些证据</h3><ul>" + gaps + "</ul>" if gaps else ""}
<ul>{context}</ul>
<div class="links">{links}</div><small>{e(r["version"])}　·　游戏版本 {e(r["source"])}</small></div></section>
<footer>Godot Playtest Lab<a href="#top">返回顶部 ↑</a></footer></main>
<script>{js}</script></body></html>
"""


def save(path, report):
    from . import FILES

    files = report["files"]
    if files != FILES:
        raise ValueError("Unexpected health output path")
    by_id = {c["id"]: c for c in report["checks"]}
    picks = [by_id[k] for k in report["priorities"]]
    atomic(path / files["page"], page(report, picks))
    atomic(path / files["markdown"], markdown(report, picks))
    export(path / files["csv"], report["checks"])
