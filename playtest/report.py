"""Compile portable file:// reports and the agent-facing read API, without a server."""

import importlib.util
import sys
from pathlib import Path

from . import ROOT, compart, health, metric_table
from .analysis import controls, controls_person, summarize
from .capture import capture, extension, measurement_hash
from .common import atomic, clean_id, dump, exp_path, load, writer
from .experience import publish
from .experience.render import inline_section, md_section
from .judgement import infer
from .overview import render
from .present import (
    cmd,
    command_opts,
    ct,
    interval,
    json_script,
    labels,
    memory_actions,
    num,
    pct,
    personal_page,
    pp,
    uri,
)
from .stats import write_csv

WEB = ROOT / "playtest/web"


def display_extension(m, folder):
    """Optional presentation is shipped with a local trusted adapter, never with the game."""
    root = ROOT / "adapters" / clean_id(m["spec"].get("domain", m["source"]["adapter"]))
    if root.is_symlink() or not root.resolve().is_relative_to(ROOT / "adapters"):
        raise ValueError("unsafe presentation plugin")
    viewer = root / "viewer.js"
    file = root / "display.py"
    if viewer.is_symlink() or file.is_symlink():
        raise ValueError("unsafe view extension")
    atomic(folder / "assets/viewer.js", viewer.read_bytes() if viewer.is_file() else b"/* generic */\n")
    if not file.is_file():
        return None
    spec = importlib.util.spec_from_file_location("local_display_" + root.name, file)
    d = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d)
    if hasattr(d, "vocabulary") and viewer.is_file():
        dictionary = d.vocabulary(m)
        atomic(
            folder / "assets/viewer.js",
            "window.GAME_LABELS="
            + json_script(dictionary)
            + ";\n"
            + viewer.read_text(encoding="utf-8"),
        )
    return d


def slim(rows, omit=()):
    return [
        {k: v for k, v in r.items() if not isinstance(v, (list, dict, tuple)) and k not in omit}
        for r in rows
    ]


def index_data(path, m, z, rows, extra):
    players = [{k: p[k] for k in ("id", "ability", "taste")} for p in m["players"]]
    look = {p["id"]: i for i, p in enumerate(players)}
    groups = {k: list(dict.fromkeys(p[k] for p in players)) for k in ("ability", "taste")}
    names = labels(m)
    scenes = {s for r in rows for s in r["scenes"]}
    expanded = extra.names(path) if extra and hasattr(extra, "names") else {}
    choices = {s: expanded.get(s, s) for s in sorted(scenes)}
    runs = [
        dict(
            p=look[r["player_id"]],
            visits=[
                [st["scene"], st["start"], st["turns"], st["success"], st["stage"]]
                for st in r["stages"]
            ],
            **{
                k: r[k]
                for k in (
                    "epoch",
                    "status",
                    "success",
                    "valid",
                    "scenes",
                    "choices",
                    "inputs",
                    "repeat",
                    "familiar",
                    "novelty",
                    "progress",
                    "unexpected",
                    "first_action",
                )
            },
        )
        for r in rows
    ]
    return dict(
        players=players,
        groups=groups,
        labels=names,
        boards=compart.boards(z),
        runs=runs,
        epochs=m["epochs"],
        scenes=choices,
        issues=z["risks"],
    )


def md(z, m, opts, extra):
    a = z["summary"]
    t = z["metrics"]
    names = labels(m)
    lines = [
        f"# {z['project']} · 模拟试玩摘要",
        "",
        f"{z['description']}。{z['scope']}",
        "",
        f"实验 `{z['id']}`，Godot `{z['version']}`，源文件指纹 `{z['source_hash'][:16]}`。",
        "",
        "**" + z["question"] + "**",
        "",
        f"{ct(a['identities'])} 个身份，{ct(a['episodes'])} / {ct(a['plan'])} 局，{ct(a['wins'])} 胜，{ct(a['losses'])} 负。"
        f"其他正常边界 {ct(a['complete'] - a['finished'])}，异常或截断 {ct(a['exceptions'])}，"
        f"按模型停止后跳过 {ct(a['skipped'])}，待跑 {ct(a['pending'])}。",
        "",
        "固定次数的重复不表示主动重玩。"
        if z["mandatory"]
        else "自愿重试根据参数抽样，仅分母可见的选择点可用。",
        "按身份再按组等权。区间按整段身份历史和共享种子块重采样，仅描述模拟不确定性。N/A 表示条件不足或不适用。",
        "",
        f"等权目标达成率 {pct(t['success']['estimate'])}，95% 模拟区间 {interval(t['success'])}。"
        f"平均进度 {pct(t['progress']['estimate'])}，有效选择 {num(t['choices']['estimate'], 2)}。",
        "",
        "## 配对与敏感性",
        "",
    ]
    lines += z["judgement"]["notes"] + [""]
    if not z["controls"]:
        lines += ["本次没有完成配对对照。不能将进度变化解释为学习。", ""]
    for suite in z["controls"]:
        lines += [
            f"### {suite['name']} · {suite['counts']['done']} 个额外分支",
            "",
            "| 条件 | 对数 | 块 | 左 | 右 | 差值（百分点） | 95% 模拟区间 |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
        for key, c in suite["contrasts"].items():
            v = c["success"]
            ok = key not in ("planning", "hold_plan") or c["testable"]
            lines.append(
                f"| {c['label']} | {c['pairs']} | {v['blocks']} | {pct(c['left'])} | {pct(c['right'])} | "
                f"{pp(v['estimate']) if ok else 'N/A'} | {interval(v, pp) if ok else 'N/A'} |"
            )
        lines += [""]
    lines += [
        "## 能力分组",
        "",
        "| 层级 | 身份 | 人局 | 等权达成 | 进度 | 每手新交互 | 已见组合占比 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in z["curves"]["abilities"]:
        lines.append(
            f"| {names['ability'][r['ability']]} | {r['people']} | {r['episodes']} | {pct(r['success'])} | {pct(r['progress'])} | {num(r['novelty'], 3)} | {pct(r['familiar'])} |"
        )
    lines += [""]
    if extra and hasattr(extra, "markdown"):
        lines += extra.markdown(z)
    lines += ["## 首先核对的局面", ""]
    if not z["risks"]:
        lines += ["当前预设或样本没有符合条件的优先项。", ""]
    for r in z["risks"]:
        a = r["evidence"]
        lines += [
            f"### {r['label']} · {r['severity']}",
            "",
            f"{r['affected']} / {r['exposed']} 位已曝光身份。{r['signal']} {r['qualification']}。",
            "",
            r["against"],
            "",
            r["test"] + r["trade"],
            "",
        ]
        if a:
            lines += [
                f"[{a['run']} · {a['scene']} · D{a['n']}]({uri(a)})　`{a['origin']}`",
                "",
                "```bash",
                cmd(a, opts),
                "```",
                "",
            ]
    if z["peak"]:
        a = z["peak"]
        lines += [
            f"单手推进量峰值可在 [{a['run']} · D{a['n']}]({uri(a)}) 复核。绝对峰值不代表普遍体验。",
            "",
        ]
    lines += [
        "## 边界",
        "",
        "已接入" + "、".join(z["support"]) + "。",
        "",
        "未验证或受限的部分包括" + "、".join(z["limits"]) + "。",
        "",
        "没有真人标注。请先让试玩者预测损失、复现关键互动并解释重开理由，再评估信息是否可读、重复是否令人满意。",
        "",
        "[打开交互报告](index.html) · [聚合 JSON](../analysis/overview.json) · [逐局 CSV](../analysis/episodes.csv) · [数据字典](../analysis/metrics.tsv)",
    ]
    return "\n".join(lines) + "\n"


def install_assets(path, m):
    folder = path / "report"
    for name in ("base.js", "index.js", "player.js"):
        atomic(folder / "assets" / name, (WEB / name).read_bytes())
    style = (
        (WEB / "lab.css").read_bytes() + b"\n" + (ROOT / "playtest/experience/page.css").read_bytes()
    )
    atomic(folder / "assets/lab.css", style)
    return display_extension(m, folder)


def build(path, player=None, refresh=False, evidence=None, health_request=None):
    path = Path(path).resolve()
    with writer(path):
        m = load(path / "manifest.json")
        if player and not any(p["id"] == player for p in m["players"]):
            raise ValueError("unknown player")
        out = path / "analysis"
        folder = path / "report"
        options = command_opts(path, m)
        extra = install_assets(path, m)
        plugin = extension(m)
        version = measurement_hash(plugin)
        ctrl, indices = controls(path, m)
        reg = load(ROOT / "config/exploration.json")
        roster = []
        rows = []
        narrow = bool(player and (folder / "index.html").exists() and (out / "overview.json").exists())
        if narrow and not (folder / "experience.html").is_file():
            narrow = False
        for i, p in enumerate(m["players"]):
            pid = clean_id(p["id"])
            if narrow and pid != player:
                continue
            u, episodes = capture(
                path, m, p, plugin, version, reg, indices, refresh and (not player or pid == player)
            )
            roster.append(u)
            rows.extend(episodes)
            per = controls_person(ctrl, pid)
            atomic(
                folder / "players" / (pid + ".html"),
                personal_page(path, m, p, u, episodes, per, options, reg, extra),
            )
            if not narrow and (i + 1) % 48 == 0:
                print(
                    "已核对", m["id"], i + 1, "个身份，", len(rows), "局", file=sys.stderr, flush=True
                )
        if not narrow:
            status = load(path / "status.json") if (path / "status.json").exists() else {}
            z = summarize(path, m, status, roster, rows, ctrl, plugin, reg)
            z["judgement"] = infer(z["controls"])
            z.update(
                measurement_hash=version,
                registered=m["registered"],
                plan_hash=m["plan_hash"],
                thresholds=m["config"]["thresholds"],
                machine={
                    k: status.get(k)
                    for k in ("elapsed_s", "bytes", "python_mib", "largest_child_mib", "workers")
                },
            )
            compart.enrich(path, m, z, options)
            if extra and hasattr(extra, "supplements"):
                z["supplements"] = extra.supplements(path, z)
            scores = publish(path, m, z, rows, extra, refresh, evidence)
            review = health.publish(path, m, z, rows, scores, health_request, refresh)
            intro, notes = health.sections(review)
            intro += metric_table.table(review)
            notes += metric_table.markdown(review)
            metric_table.include(path, z, review)
            index = index_data(path, m, z, rows, extra)
            content = extra.show(z, index["labels"]) if extra and hasattr(extra, "show") else ""
            page = render(z, m, status, reg, index, options, content, intro + inline_section(scores))
            title, rest = md(z, m, options, extra).split("\n", 1)
            markdown = title + "\n\n" + notes + md_section(scores) + rest
            write_csv(out / "players.csv", slim(roster))
            write_csv(out / "episodes.csv", slim(rows))
            write_csv(out / "cohorts.csv", z["curves"]["cells"])
            write_csv(out / "curves.csv", z["curves"]["epochs"])
            write_csv(out / "estimates.csv", [dict(name=k, **v) for k, v in z["metrics"].items()])
            write_csv(out / "progression.csv", z["stages"])
            write_csv(out / "transitions.csv", [dict(edge=k, n=v) for k, v in z["transitions"].items()])
            write_csv(
                out / "controls.csv",
                [
                    dict(
                        suite=s["name"],
                        contrast=k,
                        **{a: b for a, b in v.items() if a not in ("examples", "traces")},
                    )
                    for s in z["controls"]
                    for k, v in s["contrasts"].items()
                ],
            )
            atomic(out / "metrics.tsv", (ROOT / "docs/metrics.tsv").read_bytes())
            dump(out / "issues.json", z["risks"])
            dump(out / "overview.json", z)
            atomic(folder / "data/index.js", "window.INDEX=" + json_script(index) + "\n")
            atomic(folder / "SUMMARY.md", markdown)
            atomic(folder / "index.html", page)
        answer = folder / "players" / (player + ".html") if player else folder / "index.html"
        return dict(
            id=m["id"],
            ok=True,
            players=len(roster),
            episodes=len(rows),
            html=str(answer),
            experience=str(folder / "experience.html"),
            health=str(folder / "health.html"),
            summary=str(folder / "SUMMARY.md"),
            aggregate_refreshed=not narrow,
            analysis=str(out / "overview.json"),
            measurement_hash=version,
        )


def query(a):
    path = exp_path(a.experiment)
    m = load(path / "manifest.json")
    data = path / "analysis"
    if not (data / "overview.json").exists():
        raise ValueError("run report --all first")
    z = load(data / "overview.json")
    if z["plan_hash"] != m["plan_hash"]:
        raise ValueError("stale report")
    options = command_opts(path, m)
    if not 1 <= a.limit <= 1000:
        raise ValueError("--limit must be in 1..1000")
    issue = next((v for v in z["risks"] if v["code"] == a.issue), None)
    if a.issue not in (None, "fault") and not issue:
        raise ValueError("unknown issue")
    if a.epoch is not None and not 1 <= a.epoch <= m["epochs"]:
        raise ValueError("invalid epoch")
    out = dict(
        experiment=m["id"],
        report=str(path / "report/index.html"),
        analysis=str(data / "overview.json"),
        all_sample=z["summary"],
        primary=z["question"],
        limits=z["limits"],
        human=False,
        matched=0,
        players=0,
        examples=[],
    )
    if a.player and not any(u["id"] == a.player for u in m["players"]):
        raise ValueError("unknown player")
    if a.player:
        out["profile"] = next(u for u in m["players"] if u["id"] == a.player)
        out["history"] = load(data / "players" / (a.player + ".json.gz"))["person"]
        case = out["history"].get("memory_case")
        if case:
            keep, clear = memory_actions(path, a.player, case)
            out["memory_comparison"] = dict(
                run=case["run"], decision=case["n"], retained=keep, cleared=clear
            )
    for p in m["players"]:
        pid = p["id"]
        if (
            a.player
            and pid != a.player
            or a.ability
            and p["ability"] != a.ability
            or a.taste
            and p["taste"] != a.taste
        ):
            continue
        if issue and pid not in issue["runs"]:
            continue
        pack = load(data / "players" / (pid + ".json.gz"))
        found = False
        for r in pack["episodes"]:
            epoch_no = r["epoch"]
            if a.epoch and epoch_no != a.epoch or a.scene and a.scene not in r["scenes"]:
                continue
            if issue and epoch_no not in issue["runs"][pid] or a.issue == "fault" and r["valid"]:
                continue
            found = True
            out["matched"] += 1
            if len(out["examples"]) >= a.limit:
                continue
            n = r["first_action"] or r["first_decision"] or r["last_step"]
            if issue:
                critical = issue.get("evidence")
                if critical and critical["run"] == r["run"]:
                    n = critical["n"]
                elif a.issue == "retry":
                    n = r["last_step"]
                elif a.issue == "cost":
                    n = r["fee_step"] or n
                elif a.issue == "cue":
                    n = r["hazard_step"] or n
            if a.scene:
                n = next((st["start"] for st in r["stages"] if st["scene"] == a.scene), None)
                if n is None:
                    raw = load(path / "runs" / pid / f"{epoch_no:04}.json.gz")
                    n = next((s["n"] for s in raw["steps"] if s["view"]["scene"] == a.scene), None)
            item = {
                k: r.get(k)
                for k in (
                    "run",
                    "epoch",
                    "player_id",
                    "status",
                    "valid",
                    "progress",
                    "cause",
                    "tier",
                    "limit",
                    "ending",
                    "decisions",
                    "turns",
                    "memory_in",
                    "memory_out",
                    "top_method",
                    "choices",
                    "novelty",
                    "familiar",
                    "unexpected",
                    "error",
                )
            }
            if n:
                where = dict(run=r["run"], epoch=epoch_no, n=n)
                item.update(
                    decision=n,
                    replay=cmd(where, options),
                    evidence="python3 -m playtest evidence --run "
                    + r["run"]
                    + " --decision "
                    + str(n)
                    + options["external"],
                    html=str(path / "report" / uri(where)),
                    end_point=r["end_point"],
                    peak=r["peak_point"],
                )
            else:
                item["html"] = str(path / "report/players" / (pid + ".html"))
            out["examples"].append(item)
        out["players"] += int(found)
    out["omitted"] = out["matched"] - len(out["examples"])
    return out
