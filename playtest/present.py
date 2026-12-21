"""Offline HTML components, shared by the overview and per-person reports."""

import json
import math
import shlex
from html import escape

from . import ROOT
from .common import clean_id, compact, load


def e(x):
    return escape(str(x if x is not None else "N/A"), quote=True)


def num(x, d=1):
    return f"{x:,.{d}f}" if isinstance(x, (int, float)) and math.isfinite(x) else "N/A"


def pct(x, d=1):
    return num(x * 100, d) + "%" if x is not None else "N/A"


def pp(x, d=2):
    return f"{x * 100:+.{d}f}" if x is not None else "N/A"


def pts(x, d=2):
    return f"{x:+.{d}f}" if x is not None else "N/A"


def ct(x):
    return num(x, 0)


def interval(a, fn=pct):
    if isinstance(a, dict):
        a = a.get("interval95")
    return " – ".join(fn(v) for v in a) if a else "N/A"


def text(a, sep="、"):
    return sep.join(map(e, a)) or "无"


def tag(a, cls=""):
    return f'<span class="tag {cls}">{e(a)}</span>'


def link(url, title):
    return f'<a href="{e(url)}">{e(title)}</a>'


def clip(cmd):
    return (
        '<div class="copy"><code>'
        + e(cmd)
        + '</code><button type="button" data-copy>复制</button></div>'
    )


def table(head, rows, small=False):
    rows = list(rows)
    if not rows:
        return '<p class="small">没有相应记录。</p>'
    top = "".join('<th scope="col">' + e(s) + "</th>" for s in head)
    body = "".join("<tr>" + "".join("<td>" + str(x) + "</td>" for x in row) + "</tr>" for row in rows)
    cls = ' class="small-table"' if small else ""
    return f'<div class="scroll"><table{cls}><thead><tr>{top}</tr></thead><tbody>{body}</tbody></table></div>'


def details(label, body):
    return f"<details><summary>{e(label)}</summary>{body}</details>"


def raw(label, obj):
    return details(label, "<pre>" + e(json.dumps(obj, ensure_ascii=False, indent=2)) + "</pre>")


def head(ident, title, description=""):
    return f'<section class="section" id="{ident}"><div class="section-head"><h2>{e(title)}</h2><p class="muted">{e(description)}</p></div>'


def stats(values):
    return (
        '<div class="stats">'
        + "".join(
            f'<div class="stat"><span>{e(s)}</span><strong>{e(v)}</strong><small>{e(b)}</small></div>'
            for s, v, b in values
        )
        + "</div>"
    )


def panel(body, cls=""):
    return '<div class="panel stack ' + cls + '">' + body + "</div>"


def note(body, cls=""):
    return f'<div class="callout {cls}">{body}</div>'


def pair(a, b):
    return '<div class="grid2">' + a + b + "</div>"


def epoch(i):
    return "第 " + str(i) + " 局" if i is not None else "未观测"


def brief(p):
    return f"{epoch(p['epoch'])} · {p['scene']} · {p['turn']} 回合或窗口 · D{p['n']}" if p else "N/A"


def uri(p, local=False, ev=None):
    if not p:
        return ""
    pid = clean_id(p["run"].split("__")[1])
    return (
        ("" if local else "players/" + pid + ".html")
        + f"#e={p['epoch']}&d={p['n']}"
        + (f"&ev={int(ev)}" if ev else "")
    )


def anchor(p, label=None, local=False):
    if not p:
        return "未观测"
    return link(uri(p, local), label or brief(p))


def command_opts(path, m):
    regular = path.resolve() == (ROOT / "experiments" / m["id"]).resolve()
    return dict(
        frozen=(ROOT / "archives" / m["source"]["source_hash"] / "project.godot").is_file(),
        external="" if regular else " --experiment " + shlex.quote(str(path)),
    )


def cmd(p, opts):
    return (
        f"python3 -m playtest replay --run {clean_id(p['run'])} --decision {int(p['n'])}"
        + opts["external"]
        + (" --project @frozen" if opts["frozen"] else "")
    )


def json_script(data):
    # Safe to embed in an HTML script, including when action text contains closing tags.
    return (
        compact(data).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    )


def labels(m):
    z = m["config"]
    return {
        "ability": {k: v.get("label", k) for k, v in z["abilities"].items()},
        "taste": {k: v.get("label", k) for k, v in z["tastes"].items()},
    }


def frame(title, lead, content, scripts="", base="", back="index.html"):
    logo = """<svg aria-hidden="true" viewBox="0 0 36 36" width="33" height="33"><rect width="36" height="36" rx="10" fill="#0b574c"/><path d="M9 25V13l9 6 9-11v16" stroke="#aefbd3" stroke-width="3" fill="none"/><circle cx="9" cy="25" r="3" fill="#ffc77c"/><circle cx="27" cy="9" r="3" fill="white"/></svg>"""
    nav = "".join(link(k, v) for k, v in lead)
    return f'''<!doctype html>
<html lang="zh-Hans"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><meta name="color-scheme" content="light"><title>{e(title)} · Godot Playtest Lab</title>
<link rel="stylesheet" href="{base}assets/lab.css"></head><body>
<header class="mast" id="top"><div class="shell"><a class="brand" href="{e(back)}">{logo}试玩实验室 <span>GODOT / LOCAL</span></a><nav class="links">{nav}</nav></div></header>
<main class="shell"><noscript>打开本地脚本可使用筛选、曲线和回放。也可直接查阅同目录的摘要和数据表。</noscript>
{content}
<footer class="footer row"><span>Godot Playtest Lab　·　仅含本地模拟记录，无真人校准</span><a href="#top">返回顶部 ↑</a></footer></main>
<script src="{base}assets/base.js"></script>{scripts}</body></html>'''


def milestone(person):
    rows = []
    for k, title in [
        ("first_action", "首次独立操作"),
        ("success_case", "到达最远的成功"),
        ("failure_case", "到达最远的失败"),
        ("peak", "单手推进峰值"),
        ("bottleneck", "再次同因失败"),
    ]:
        v = person[k]
        if not v:
            continue
        rows.append(
            [
                title,
                anchor(v, local=True),
                e(v["title"]),
                num(v["impact"], 0),
                num(v["loss"], 0),
                e(v.get("cause", "")),
            ]
        )
    return table(["标记", "局面 · 打开回放", "输入", "推进", "净损失", "原因标记"], rows, True)


def memory_actions(path, pid, c):
    """Resolve two equally-titled actions without asking a policy to choose again."""
    item = load(path / "runs" / clean_id(pid) / f"{int(c['epoch']):04}.json.gz")
    s = item["steps"][int(c["n"]) - 1]
    choices = {b["id"]: b for b in s["actions"]}
    a = s["action"]
    b = choices[c["other_key"]]
    if (
        s["choice_hash"] != c["matched_hash"]
        or item["id"] != c["run"]
        or a["id"] == b["id"]
        or a["title"] != c["actual"]
        or b["title"] != c["alternative"]
    ):
        raise ValueError("different action record for personal report")
    return a, b


def personal_page(path, m, p, info, rows, checks, opts, registry, extra=None):
    pid = p["id"]
    names = labels(m)
    label = names["ability"][p["ability"]] + " · " + names["taste"][p["taste"]]
    first = epoch(info["first_win"])
    params = p["params"]
    traits = p["traits"]
    prefix = "../"
    badge = " · ".join([m["id"], m["arm"], "配对块 " + str(p["replica"] + 1)])
    noun = m["spec"]["scenarios"][m["scenario"]["id"]]
    opening = "空白经验起步" if rows and rows[0]["memory_in"] == 0 else "查看起始记录"
    hero = f"""<div class="hero"><div><div class="eyebrow">{e(badge)}</div>
    <h1>{e(label)}</h1><p class="mono">{e(pid)}</p><p>{e(noun)}。{opening}，{"固定重开" if m["config"]["forced"] else "依照重试模型继续"}。角色 {e(info["role"] or "未区分")}。</p></div>
    <div class="focal"><small>首次达成本局目标</small><strong>{first}</strong><p>{info["won"]} 胜　{info["failed"]} 负　{info["faults"]} 异常或截断</p><small>短期目标会随存档变化。单个身份只用于复盘。</small></div></div>"""
    hero += stats(
        [
            ("实际 / 预算", f"{len(rows)} / {m['epochs']} 局", f"{ct(info['steps'])} 个输入决策"),
            ("平均完成进度", pct(info["progress"]), f"早晚差 {pts(info['gain'])} 个百分点"),
            ("平均有效选择", num(info["choices"], 2), "合并当前可见的等价后果"),
            ("已见组合占比", pct(info["familiar"]), f"重复集中度 {pct(info['pooled_repeat'])}"),
        ]
    )
    budget = f"""<div class="stack"><h3>决策预算与个体差异</h3><p>注意上限 {params["attention"]} 项，前瞻预算 {params["plan"]}，宽度 {params["width"]}，记忆容量 {params["capacity"]}。辨识提示的先验为 {pct(params["notice"])}，执行偏差参数为 {pct(params["error"])}，基础延迟 {params["delay"]} 毫秒。</p><p class="small">耐心 {num(traits["patience"], 2)}　好奇 {num(traits["curiosity"], 2)}　风险耐受 {num(traits["risk"], 2)}　熟悉度 {num(traits["familiar"], 2)}</p>"""
    budget += raw("初始参数与策略权重", p) + "</div>"
    chart = '<div class="stack"><h3>逐局进度与熟悉程度</h3><div id="player-chart" class="figure"></div><div id="player-legend"></div></div>'
    c = info.get("memory_case")
    carry = "<h3>经验改变了哪次选择</h3>"
    if c:
        actual, other = c["actual"], c["alternative"]
        if actual == other:
            describe = getattr(extra, "describe_action", lambda a: a["title"] + " · " + a["id"])
            actual, other = (describe(x) for x in memory_actions(path, pid, c))
        carry += f"""<p>{anchor(c, local=True)}。保留之前积累的行动经验时，选中「{e(actual)}」。只清除本局开始时的习惯权重，保持观察、前缀、候选和随机流相同，再算这一步，改选「{e(other)}」。</p>
        <p>模型选中原动作的权重，在清除经验时为 {pct(c["old"], 2)}，保留时为 {pct(c["new"], 2)}。重算原选择的签名一致。一次改变无法证明胜负改善。</p>"""
    else:
        carry += "<p>当前记录未验证某一步由跨局行动经验单独改变。候选不足、记忆过短、精简日志都可能限制这项检查。</p>"
    milestones = registry["milestone"]
    routine = info.get("routine")
    turn = f"首次在第 {routine} 局满足" if routine else "尚未满足"
    carry += f"""<p class="small">{turn}连续 {milestones["repeat_actions"]} 局有至少 {pct(milestones["familiar_share"], 0)} 的相邻操作组合早已出现。熟悉也可能意味着主动深化某种打法。</p>"""
    extra = '<div class="stack"><h3>阶段突破</h3>'
    if info["first_clear"]:
        extra += (
            "<p>"
            + text([f"目标档 {i}　{epoch(n)}" for i, n in info["first_clear"].items()], "　/　")
            + "</p>"
        )
    else:
        extra += "<p>未区分目标档。按每局里程碑观察。</p>"
    extra += f"<p>进度斜率 {pts(info['slope'])} 个百分点 / 局。最常出现的一对行动与结果占 {pct(info['pooled_repeat'])}。</p>"
    extra += (
        raw(
            "卡点、常见行动与同目标档变化",
            {k: info.get(k) for k in ("causes", "top_pattern", "same_tier_gain", "checks")},
        )
        + "</div>"
    )
    body = (
        hero
        + head(
            "profile", "这个身份经历了什么", "曲线按实际局序排列。点击一个数据点可以直接检查那一局。"
        )
        + panel(pair(chart, budget))
        + "</section>"
    )
    body += (
        '<section class="section stack">'
        + panel(milestone(info))
        + pair(panel(carry), panel(extra))
        + "</section>"
    )
    if checks:

        def proof(x):
            diff = (
                "改善"
                if x["success"] == 1
                else "反向"
                if x["success"] == -1
                else "持平"
                if x["success"] == 0
                else "N/A"
            )
            return [
                e(x["label"]),
                diff,
                pp(x["progress"]),
                link("../../" + x["left"], "左侧日志"),
                link("../../" + x["right"], "右侧日志"),
            ]

        body += (
            '<section class="section">'
            + details(
                "同一起点的分支结果 · 不并入上述局数",
                table(["条件", "本对胜负", "进度差 / 百分点", "左", "右"], map(proof, checks), True),
            )
            + "</section>"
        )
    body += head(
        "sessions", "逐局回看", "绿色表示达成，橙色表示失败。中性色保留内容终点、时间窗和异常。"
    )
    choose = "".join(f'<option value="{r["epoch"]}">第 {r["epoch"]} 局</option>' for r in rows)
    tiles = "".join(
        f'<a class="{e(r["status"])}" title="{e(r["status"])} · {pct(r["progress"])}" href="#e={r["epoch"]}&amp;d=1" data-e="{r["epoch"]}">{r["epoch"]}</a>'
        for r in rows
    )
    body += (
        panel(f"""<div class="episodes">{tiles}</div><div class="row"><div class="inline"><h2 id="episode-title">暂无已完成记录</h2><div id="run-tag"></div></div><div class="picking">
    <label>选择局序<select id="episode-box">{choose}</select></label></div></div><div id="episode-note" class="stack"></div>""")
        + "</section>"
    )
    body += head(
        "trace",
        "决策与事件",
        "用 J / K 查看后一步或前一步，点事件编号可分享本地定位。命令从实验室目录执行。",
    )
    body += """<div id="evidence" class="inspector"><aside class="panel timeline"><label>筛选本局步骤<input id="step-filter" type="search" placeholder="场景、决策编号、动作或事件"></label><div id="step-list" class="steps"></div></aside>
    <div id="step-view" class="stack"></div></div></section>"""
    keep = "epoch run status progress decisions limit plays fresh memory_uses top_method max_stage memory_in memory_out game_seed ending cause error unlock_in unlock_out memory_notes signature novelty familiar success tier".split()
    mini = [{k: r.get(k) for k in keep} for r in rows]
    payload = json_script(dict(episodes=mini, profile=p, **opts))
    scripts = (
        f'<script>window.PLAYER={payload}</script><script src="../data/{e(pid)}.js"></script>'
        '<script src="../assets/viewer.js"></script><script src="../assets/player.js"></script>'
    )
    return frame(
        pid,
        [
            ("../index.html", "← 总览"),
            (f"../experience.html?player={pid}", "体验得分"),
            ("#profile", "经历"),
            ("#sessions", "局序"),
            ("#trace", "逐步回放"),
            (f"../../analysis/players/{pid}.json.gz", "个人数据"),
        ],
        body,
        scripts,
        prefix,
        "../index.html",
    )
