"""Predeclare or audit a single native switch. No synthesis of game outcomes."""

from argparse import Namespace
from collections import Counter
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from .. import ROOT, engine
from ..bridge import godot
from ..common import (
    as_path,
    atomic,
    clean_id,
    code_hash,
    digest,
    dump,
    exp_path,
    files_hash,
    finite,
    load,
    now,
    writer,
)
from ..compare import matching
from ..controls import run_controls
from ..pairs import need
from ..stats import write_csv
from .goals import assess
from .intervention_data import COLUMNS, effect, pairs, planning_names, planning_pairs

VERSION = "intervention-1"
FILES = ("plan.json", "summary.json", "paired.csv", "planning.csv", "INTERVENTION.md")
LABELS = {"pass": "达标", "fail": "偏离目标", "watch": "待核实", "unknown": "证据不足"}
ACTIONS = {
    "pass": "换一批地图复核，并让目标玩家试用。保留此次的目标和限制。",
    "fail": "暂缓采用 B。先检查反向样本和超出限制的指标，单独调整一个因素后复测。",
    "watch": "区间跨过目标边界。另登记更多独立种子块，保留这次结果。",
    "unknown": "先补足缺失的对照、输入记录或独立种子块，再判断是否采用 B。",
}


def commands(entry):
    cmd = entry("intervention", "单项机制实验。先定目标，再配对核验原生游戏结果", "paw")
    cmd.add_argument("--out", required=True, help="机制实验目录，首次使用应为空")
    cmd.add_argument("--a", help="已有基线实验 ID 或目录")
    cmd.add_argument("--b", help="已有变体实验 ID 或目录")
    cmd.add_argument("--config-a", help="新实验的基线 JSON 配置")
    cmd.add_argument("--config-b", help="新实验的变体 JSON 配置")
    cmd.add_argument("--preset", help="新实验的样本规模，默认 pilot")
    start = cmd.add_mutually_exclusive_group()
    start.add_argument("--planning", action="store_true", help="按各自上一局积累的记忆比较前瞻")
    start.add_argument(
        "--fresh-planning", action="store_true", help="在新图上固定首局进度、清空记忆，再比较前瞻"
    )
    cmd.add_argument("--design", help="设计问题、主要目标和限制的 JSON")
    mode = cmd.add_mutually_exclusive_group()
    mode.add_argument("--plan-only", action="store_true", help="只登记，不启动试玩")
    mode.add_argument("--verify", action="store_true", help="从原始日志重算核对，不启动试玩")


def _check(m):
    cfg = m["config"]
    clean_id(m["id"])
    need(
        m["plan_hash"] == engine.plan_hash(m)
        and digest(cfg) == m["config_hash"]
        and m["scenario"] == {"id": cfg["scenario"], "options": cfg.get("scenario_options", {})}
        and m["protocol"] == engine.PROTOCOL
        and m["spec"] == load(ROOT / "adapters" / clean_id(m["source"]["adapter"]) / "adapter.json")
        and m["code_hash"] == code_hash(m["source"]["adapter"])
        and m["metrics_hash"] == files_hash(ROOT, [ROOT / "docs/metrics.tsv", ROOT / "docs/model.md"]),
        "experiment, runtime, measurement definition or configuration changed",
    )
    ids = {clean_id(p["id"]) for p in m["players"]}
    need(
        ids and len(ids) == len(m["players"]) and m["plan"] == len(ids) * m["epochs"],
        "invalid roster",
    )
    # Shared maps across cohorts travel together. A custom seed repeated across
    # supposedly independent replica blocks invalidates the bootstrap.
    assigned = {}
    for block, row in enumerate(m["assignments"]):
        for seed in row["seeds"] + [row["transfer"]]:
            need(assigned.setdefault(seed, block) == block, "overlapping seed blocks")


def _factor(m, n, source_change):
    _check(m)
    _check(n)
    field, a, b = matching(m, n)
    if field == "source_version":
        need(source_change, "source mismatch. A version review needs a source_change note")
    else:
        need(not source_change, "source_change is only for a version review")
        parts = field.split(".")
        need(
            len(parts) == 2
            and parts[0] == "scenario_options"
            and all(parts[1] in r["scenario"]["options"] for r in (m, n))
            and all(type(x) in (int, float, str, bool) for x in (a, b)),
            "set exactly one explicit scalar scenario_options switch in both arms",
        )
        clean_id(parts[1])

    def unchanged(cfg):
        x = {k: v for k, v in cfg.items() if k not in ("workers", "query", "version")}
        if field != "source_version":
            x["scenario_options"] = dict(x["scenario_options"])
            del x["scenario_options"][parts[1]]
        return digest(x)

    need(unchanged(m["config"]) == unchanged(n["config"]), "other configuration difference")
    return {"field": field, "a": a, "b": b}


def _goals(raw, m):
    default = raw is None
    if default:
        raw = {"primary": {"metric": "success", "min": 3}, "guards": []}
        if any(p["ability"] == "learn" for p in m["players"]):
            raw["guards"].append({"metric": "success", "ability": "learn", "min": -3})
    need(
        isinstance(raw, dict)
        and not set(raw) - {"name", "scope", "primary", "guards", "source_change"},
        "invalid design fields",
    )
    name = raw.get("name", "单项机制对照")
    source_change = raw.get("source_change")
    for text in [name] + ([source_change] if source_change is not None else []):
        need(
            isinstance(text, str) and text.strip() and len(text) <= 160 and text.isprintable(),
            "expected a short one-line design label",
        )
    scope = raw.get("scope", "trajectory")
    guards = raw.get("guards", [])
    need(
        scope in ("trajectory", "first") and isinstance(guards, list) and len(guards) <= 16,
        "invalid scope or guard list",
    )
    seen = set()
    for goal in [raw.get("primary")] + guards:
        need(
            isinstance(goal, dict) and not set(goal) - {"metric", "ability", "taste", "min", "max"},
            "invalid target",
        )
        key = goal.get("metric")
        need(key in COLUMNS and (scope != "first" or key != "planning"), "invalid metric for scope")
        cohort = {k: goal[k] for k in ("ability", "taste") if k in goal}
        need(any(all(p[k] == v for k, v in cohort.items()) for p in m["players"]), "unknown audience")
        identity = (key, digest(cohort))
        need(identity not in seen, "duplicate target")
        seen.add(identity)
        limits = [goal[k] for k in ("min", "max") if k in goal]
        need(
            limits
            and all(type(v) in (float, int) and finite(v) for v in limits)
            and limits[0] <= limits[-1],
            "invalid target bounds",
        )
        if COLUMNS[key][1] == "pp":
            need(all(abs(v) <= (200 if key == "planning" else 100) for v in limits), "invalid pp range")
    return dict(
        name=name,
        scope=scope,
        primary=raw["primary"],
        guards=guards,
        source_change=source_change,
        default=default,
    )


def _example(rows, key, sign):
    for r in rows:
        if r.get(key) is None or (r[key] > 0) - (r[key] < 0) != sign:
            continue
        return {
            k: r.get(k)
            for k in (
                "player_id",
                "epoch",
                "seed",
                "a",
                "b",
                "first_difference",
                "field",
                "a_" + key,
                "b_" + key,
            )
        }
    return None


def _evaluate(plan, m, data, planning):
    design = plan["design"]
    first = [r for r in data if r["epoch"] == 1]
    selected = first if design["scope"] == "first" else data
    cfg = m["config"]

    def audience(goal, records):
        return [r for r in records if all(r[k] == goal[k] for k in ("ability", "taste") if k in goal)]

    def measure(goal):
        key = goal["metric"]
        records = planning if key == "planning" else selected
        return effect(audience(goal, records), key, cfg)

    primary = design["primary"]
    decisions = []
    for goal in [primary] + design["guards"]:
        value = measure(goal)
        status, reason = assess(
            dict(goal, unit=value["unit"]), value, pending=value["n"] != value["planned"]
        )
        decisions.append(dict(goal=goal, metric=value, status=status, reason=reason))
    blocked = any(d["status"] == "fail" for d in decisions[1:])
    states = {d["status"] for d in decisions}
    status = next(k for k in ("fail", "unknown", "watch", "pass") if k in states)
    if design["source_change"]:
        status = "unknown"
    effects = {key: measure({"metric": key}) for key in COLUMNS}
    examples = {
        k: _example(audience(primary, selected), "success", s)
        for k, s in (("b_only", 1), ("a_only", -1), ("tie", 0))
    }
    return {
        "registration": digest(plan),
        "status": status,
        "blocked": blocked,
        "planned": len(selected),
        "exclusions": dict(Counter(r["exclusion"] for r in selected if r.get("exclusion"))),
        "different_start": sum(r.get("equal_start") is False for r in selected),
        "different_observation_or_input": sum(bool(r.get("first_difference")) for r in selected),
        "checks": decisions,
        "effects": effects,
        "first": effect(first, "success", cfg),
        "by_ability": {
            a: measure({"ability": a, "metric": "success"})
            for a in sorted({r["ability"] for r in selected})
        },
        "planning_different_start": sum(r.get("equal_start") is False for r in planning),
        "examples": examples,
        "labels": {
            k: {id: spec.get("label", id) for id, spec in cfg[k].items()}
            for k in ("abilities", "tastes")
        },
    }


def _num(x):
    return f"{x:+.2f}" if x is not None else "—"


def _card(plan, result):
    design = plan["design"]
    status = result["status"]
    main = result["checks"][0]
    metric = dict(main["metric"])
    unit = " 个百分点" if metric["unit"] == "pp" else metric["unit"]
    line = (
        f"{metric['name']}相差 {_num(metric['value'])}{unit}"
        if metric["n"]
        else f"{metric['name']}缺少可比数据"
    )
    note = ["结果仅适用于模拟玩家。"]
    if design["default"]:
        note.append("使用示例目标，请按设计需求调整。")
    if not plan["native"]:
        note.append("使用既有批次回顾，未在试玩前登记此对照。")
    if design["scope"] == "trajectory" and result["different_start"]:
        note.append(f"有 {result['different_start']} 对开局状态已分化，差值包含此前累积的影响。")
    elif design["scope"] == "first":
        note.append("仅比较初始状态相同的首局。")
    if main["goal"]["metric"] == "planning" and metric["n"]:
        if plan.get("planning_start") == "fresh":
            note.append("两版均从首局存档、空白记忆和相同新地图开始前瞻对照。")
        elif result["planning_different_start"]:
            note.append(
                f"前瞻对照中有 {result['planning_different_start']} 对的起点已分化。结果包含两版各自积累的经验或进度。"
            )
    if design["source_change"]:
        note.append("源码版本不同，无法归因于单一机制。")
    if not result["different_observation_or_input"]:
        note.append("没有发现菜单、输入或结算差异，须检查开关是否实际生效。")
    if metric["limitation"]:
        note.append(metric["limitation"])
    if status == "unknown":
        note += [
            d["reason"]
            for d in result["checks"]
            if d["status"] == "unknown" and d["reason"] not in note
        ]
    if result["blocked"]:
        names = "、".join(d["metric"]["name"] for d in result["checks"][1:] if d["status"] == "fail")
        line += "，以下限制未通过（" + names + "）"
    audience = " · ".join(
        result["labels"][field][main["goal"][k]]
        for k, field in (("ability", "abilities"), ("taste", "tastes"))
        if k in main["goal"]
    )
    if audience:
        line = audience + "，" + line
    return dict(
        name=design["name"],
        factor=plan["factor"]["field"],
        experiment_a=plan["arms"][0]["id"],
        experiment_b=plan["arms"][1]["id"],
        summary=f"{LABELS[status]}。B 减 A，{line}，共 {metric['n']} 对。",
        limitation="".join(note),
        action=ACTIONS[status],
        effect=metric["value"],
        metric=metric,
        status=status,
        blocked=result["blocked"],
        fingerprint=digest(result),
    )


def _md(text):
    return "".join(f"&#{ord(x)};" if x in "\\|[]*_~`" else x for x in escape(str(text)))


def _markdown(plan, result):
    card, factor = _card(plan, result), plan["factor"]
    lines = [
        "# " + _md(card["name"]),
        "",
        f"A 为 {_md(card['experiment_a'])}，B 为 {_md(card['experiment_b'])}。"
        f"变动项 {_md(factor['field'])} 从 {_md(factor['a'])} 改为 {_md(factor['b'])}。",
        "",
        _md(card["summary"]),
        "",
        _md(card["limitation"]),
        "",
        _md(card["action"]),
        "",
        "## 验收条件",
        "",
        "|目标|人群|要求的变化|实测变化|95% 模拟区间|有效配对 / 计划|判断|",
        "|---|---|---|---:|---|---:|---|",
    ]

    def interval(x):
        ci = x["interval95"]
        return f"{_num(ci[0])} 至 {_num(ci[1])}" if ci else "证据不足"

    for i, d in enumerate(result["checks"]):
        g, v = d["goal"], d["metric"]
        audience = (
            " · ".join(
                _md(result["labels"][field][g[k]])
                for k, field in (("ability", "abilities"), ("taste", "tastes"))
                if k in g
            )
            or "全部"
        )
        target = " 且 ".join(op + str(g[k]) for k, op in (("min", "≥"), ("max", "≤")) if k in g)
        lines.append(
            f"|{'限制' if i else '主要目标'} · {v['name']}|{audience}|{target} {v['unit']}|"
            f"{_num(v['value'])}|{interval(v)}|{v['n']} / {v['planned']}|{LABELS[d['status']]}|"
        )
    lines += [
        "",
        "## 两个版本的表现",
        "",
        "胜率和比例的 A、B 两列用百分比。差值和前瞻增益用百分点（pp）。每局输入增多也可能是因为更晚失败。",
        "",
        "|指标|A|B|B 减 A|95% 模拟区间|配对数|增加 / 减少 / 不变|",
        "|---|---:|---:|---:|---|---:|---:|",
    ]

    def row(name, r):
        a, b = (f"{r[k]:.2f}" if r[k] is not None else "—" for k in ("a", "b"))
        return (
            f"|{name}|{a}|{b}|{_num(r['value'])}|{interval(r)}|{r['n']}|"
            f"{r['up']} / {r['down']} / {r['tie']}|"
        )

    for k in COLUMNS:
        r = result["effects"][k]
        lines.append(row(r["name"] + "（" + r["unit"] + "）", r))
    lines.append(row("首局通关率", result["first"]))
    for key, r in result["by_ability"].items():
        lines.append(row(_md(result["labels"]["abilities"][key]) + " · 通关率", r))
    lines += [
        "",
        "每位模拟玩家的多局先取平均，再按能力和偏好组合等权。每次抽样整块保留共享地图的所有身份和各自的局次。区间只描述模拟抽样波动。分组仅供探索。",
        "",
        f"纳入范围共 {result['planned']} 对。缺失或异常 {sum(result['exclusions'].values())} 对。"
        f"菜单、输入或结算出现差异的有 {result['different_observation_or_input']} 对。",
    ]
    if result["effects"]["planning"]["n"]:
        start = (
            "首局进度和空白记忆" if plan.get("planning_start") == "fresh" else "各自积累的记忆与进度"
        )
        lines += [
            "",
            f"前瞻对照使用相同新地图，带入{start}。其中 {result['planning_different_start']} 对带入的记忆或存档等开局条件不同。",
        ]
    for key, count in sorted(result["exclusions"].items()):
        lines += ["", f"- {_md(key)} 共 {count} 对"]
    for key in COLUMNS:
        r = result["effects"][key]
        if r["limitation"]:
            lines += ["", f"- {r['name']}。{r['limitation']}"]
    lines += [
        "",
        "## 样本复盘",
        "",
        "将 A、B 分别设为对应的原始实验目录。D 是观察、输入或结算首次不同的位置。",
    ]
    for name, title in (("b_only", "只有 B 通关"), ("a_only", "只有 A 通关"), ("tie", "同胜或同败")):
        x = result["examples"][name]
        if not x:
            lines += ["", f"未观察到{title}的样本。"]
            continue
        point = "D" + str(x["first_difference"]) if x["first_difference"] else "未见分歧"
        lines += ["", f"**{title}**　{_md(x['player_id'])} 第 {x['epoch']} 局，{point}。", "", "```sh"]
        for side in ("a", "b"):
            lines.append(
                f'python3 lab.py replay --experiment "${side.upper()}" --run {clean_id(x[side])} --repredict'
            )
        lines += ["```"]
    return "\n".join(lines) + "\n"


def _paths(folder, plan):
    items = (
        [folder / "a", folder / "b"] if plan["native"] else [as_path(x["path"]) for x in plan["arms"]]
    )
    need(
        len(items) == 2 and items[0] != items[1] and all(p.resolve() == p for p in items),
        "unsafe experiment folders",
    )
    return items


def _register(args, out, folders):
    native = not folders
    if native:
        from ..agent import plug

        folders = [out / "a", out / "b"]
        for folder, config in zip(folders, (args.config_a, args.config_b)):
            _, m = engine.manifest(
                args.project,
                args.preset or "pilot",
                out=folder,
                user=config,
                adapter=args.adapter,
                exe=args.godot,
            )
            hook = plug(m)
            if hook and hasattr(hook, "validate_options"):
                hook.validate_options(m["scenario"]["options"])
    manifests = [load(p / "manifest.json") for p in folders]
    design = _goals(load(args.design) if args.design else None, manifests[0])
    factor = _factor(*manifests, design["source_change"])
    if native:
        names = ["intervention", "intervention"] if args.planning or args.fresh_planning else []
    else:
        names = planning_names(folders)
    if design["scope"] == "first":
        need(
            not (args.planning or args.fresh_planning),
            "post-game planning controls require trajectory scope",
        )
        names = []
    plan = dict(
        version=VERSION,
        native=native,
        registered=now(),
        design=design,
        factor=factor,
        planning=names,
        arms=[
            dict(
                id=m["id"],
                path=d.name if native else str(d),
                hash=m["plan_hash"],
                source=m["source"]["source_hash"],
                planned=m["plan"],
            )
            for d, m in zip(folders, manifests)
        ],
    )
    if args.fresh_planning:
        plan["planning_start"] = "fresh"
    dump(out / "plan.json", {"plan": plan, "digest": digest(plan)})
    return plan


def _read_plan(folder):
    raw = load(folder / "plan.json")
    plan = raw["plan"]
    need(plan["version"] == VERSION and digest(plan) == raw["digest"], "intervention plan changed")
    return plan


def _start_native(args, folders, manifests, planning, fresh=False):
    exe = godot(args.godot)
    for folder, m in zip(folders, manifests):
        engine.execute(folder, m, workers=args.workers, project=m["source"]["project"], exe=exe)
        if planning:
            run_controls(
                Namespace(
                    experiment=str(folder),
                    project=m["source"]["project"],
                    godot=exe,
                    name="intervention",
                    suite="fresh_planning" if fresh else "planning",
                    workers=args.workers,
                    epoch=None,
                    players=None,
                    blocks=None,
                    no_report=True,
                )
            )


def _artifacts(folder):
    files = [folder / n for n in FILES]
    need(all(f.is_file() and not f.is_symlink() for f in files), "incomplete intervention")
    return files_hash(folder, files)


def _result(folder, plan):
    bundle = load(folder / "bundle.json")
    need(bundle["digest"] == _artifacts(folder), "intervention output changed")
    result = load(folder / "summary.json")
    need(result["registration"] == digest(plan), "intervention plan mismatch")
    # Text edits to the generator must not invalidate old, sealed experiments.
    # Always check the original document bytes above and recompute the complete
    # measurements on --verify. A snapshot renders the text with current labels.
    if bundle.get("renderer") == files_hash(ROOT, [Path(__file__)]):
        need(
            _markdown(plan, result) == (folder / "INTERVENTION.md").read_text(encoding="utf-8"),
            "intervention report mismatch",
        )
    return result


def snapshot(folder, manifest):
    """Validate a sealed output bundle. No native launch or implicit external log access."""
    folder = as_path(folder)
    plan = _read_plan(folder)
    _check(manifest)
    need(manifest["plan_hash"] in [a["hash"] for a in plan["arms"]], "unrelated intervention")
    result = _result(folder, plan)
    card = _card(plan, result)
    row = result["examples"]["b_only"] or result["examples"]["a_only"] or result["examples"]["tie"]
    if row and row["first_difference"] and plan["design"]["primary"]["metric"] == "success":
        card["metric"]["proof"] = [row["player_id"], row["epoch"], row["first_difference"]]
    return {"card": card, "markdown": _markdown(plan, result)}


def for_report(folder, manifest):
    return snapshot(folder, manifest)["card"]


def _evaluate_files(plan, folders, manifests, out, verify):
    rows = pairs(folders, manifests)
    controls = planning_pairs(folders, plan["planning"], plan.get("planning_start") == "fresh")
    result = _evaluate(plan, manifests[0], rows, controls)
    result["observations"] = digest([rows, controls])
    if verify:
        saved = _result(out, plan)
        need(digest(saved) == digest(result), "intervention no longer matches raw logs")
    else:
        write_csv(out / "paired.csv", rows)
        write_csv(out / "planning.csv", controls, None if controls else ["player_id", "planning"])
        dump(out / "summary.json", result)
        atomic(out / "INTERVENTION.md", _markdown(plan, result))
        dump(
            out / "bundle.json",
            {"digest": _artifacts(out), "renderer": files_hash(ROOT, [Path(__file__)])},
        )
    return {
        "ok": True,
        "verified": verify,
        "folder": str(out),
        "card": _card(plan, result),
        "summary": result,
        "arms": [str(d) for d in folders],
    }


def execute(args):
    out = as_path(args.out)
    existing = (out / "plan.json").is_file()
    need(not args.verify or existing, "no registered intervention to verify")
    need(bool(args.a) == bool(args.b), "both --a and --b are required")
    need(bool(args.config_a) == bool(args.config_b), "both --config-a and --config-b are required")
    need(
        not args.a
        or not any(
            (args.project, args.config_a, args.planning, args.fresh_planning, args.preset, args.adapter)
        ),
        "use existing experiments or register native arms, not both",
    )
    folders = [exp_path(v).resolve() for v in (args.a, args.b)] if args.a else []
    if not existing:
        need(
            folders or (args.project and args.config_a),
            "supply two experiments or a project and configs",
        )
        need(
            not out.exists() or all(p.name == ".writer.lock" for p in out.iterdir()),
            "use an empty output directory",
        )
        roots = folders + [as_path(load(d / "manifest.json")["source"]["project"]) for d in folders]
        if args.project:
            roots.append(as_path(args.project))
        need(
            not any(out.is_relative_to(root) for root in roots), "write outside the game and input runs"
        )
        out.mkdir(parents=True, exist_ok=True)
    with writer(out):
        if existing:
            plan = _read_plan(out)
            need(not folders or folders == _paths(out, plan), "different registered experiments")
            if args.design:
                m = load(_paths(out, plan)[0] / "manifest.json")
                need(digest(_goals(load(args.design), m)) == digest(plan["design"]), "different design")
            need(
                not any(
                    (
                        args.project,
                        args.config_a,
                        args.preset,
                        args.adapter,
                        args.planning,
                        args.fresh_planning,
                    )
                ),
                "already registered. Resume with --out and optional --workers",
            )
        else:
            need(not (out / "plan.json").exists(), "already registered")
            with TemporaryDirectory(dir=out) as temp:
                stage = Path(temp)
                plan = _register(args, stage, folders)
                for name in (["a", "b"] if plan["native"] else []) + ["plan.json"]:
                    (stage / name).rename(out / name)
        folders = _paths(out, plan)
        manifests = [load(p / "manifest.json") for p in folders]
        need(
            [m["plan_hash"] for m in manifests] == [x["hash"] for x in plan["arms"]]
            and _factor(*manifests, plan["design"]["source_change"]) == plan["factor"],
            "arm or design changed",
        )
        if args.plan_only:
            return {"ok": True, "folder": str(out), "registered": plan}
        verify = args.verify or (out / "bundle.json").is_file()
        if plan["native"] and not verify:
            _start_native(
                args, folders, manifests, plan["planning"], plan.get("planning_start") == "fresh"
            )
        with writer(folders[0]), writer(folders[1]):
            return _evaluate_files(plan, folders, manifests, out, verify)
