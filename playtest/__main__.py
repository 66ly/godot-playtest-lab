"""Local CLI. Keep machine-readable output on stdout, progress on stderr."""

import argparse
import json
import sys

from . import VERSION
from .bridge import AdapterError, probe
from .common import exp_path, load
from .engine import execute, manifest


def arg_parser():
    parser = argparse.ArgumentParser(prog="python3 -m playtest", description="Godot 离线试玩实验室")
    parser.add_argument("--version", action="version", version=VERSION)
    sub = parser.add_subparsers(dest="cmd", required=True)

    def entry(name, help, flags=""):
        q = sub.add_parser(name, help=help, description=help)
        if "p" in flags:
            q.add_argument(
                "--project",
                default="." if name in ("inspect", "run") else None,
                help="Godot 项目根目录",
            )
            q.add_argument("--godot", help="Godot 4 可执行文件")
        if "a" in flags:
            q.add_argument("--adapter")
        if "e" in flags:
            q.add_argument("--experiment", required=True, help="ID 或实验目录")
        if "w" in flags:
            q.add_argument("--workers", type=int, help="进程数，最多 6")
        if "t" in flags:
            q.add_argument("--through", "--end", type=int, help="只跑到第 N 局，保留其余计划")
            q.add_argument("--no-report", action="store_true")
            q.add_argument("--players", help="逗号分隔的完整 ID")
            q.add_argument("--quiet", action="store_true")
        if "r" in flags:
            q.add_argument("--run", required=True, help="完整 run ID 或 .json.gz 路径")
            q.add_argument("--decision", type=lambda v: int(v.lstrip("Dd")), required=name == "branch")
            q.add_argument("--experiment", help="自定义实验目录")
        q.add_argument("--json", action="store_true", help="单行 JSON，便于脚本读取")
        return q

    from .experience.validation import commands

    commands(entry)
    from .health import cli as health_cli

    health_cli.commands(entry)
    catalog = entry("catalog", "列出本地实验，可按目录、版本和名称查找")
    catalog.add_argument("--base", help="替换默认 experiments 根目录")
    catalog.add_argument("--match", default="")
    catalog.add_argument("--project")
    catalog.add_argument("--exact", action="store_true")
    draft = entry("scaffold", "为新项目生成未注册草稿，不运行游戏", "p")
    draft.set_defaults(project=".")
    draft.add_argument("--name", required=True)
    draft.add_argument("--out")
    check = entry("doctor", "两次进程内重置与新进程的真实轨迹核对", "pa")
    check.set_defaults(project=".")
    check.add_argument("--seed", type=int, default=7611)
    check.add_argument("--steps", type=int, default=12)
    check.add_argument("--config")
    check.add_argument("--scenario")
    play = entry("play", "独立项目一键试玩，自动核对、配对和生成报告", "paw")
    play.add_argument("--targets", help="开局前登记设计目标 JSON，原样存入实验计划")
    play.set_defaults(project=".")
    play.add_argument("--preset", default="pilot")
    play.add_argument("--id")
    play.add_argument("--out")
    play.add_argument("--version-tag", default="workspace")
    play.add_argument("--question")
    play.add_argument("--scenario")
    play.add_argument("--config")
    play.add_argument("--replicas", type=int)
    play.add_argument("--episodes", type=int)
    play.add_argument("--controls", default="core", choices=["none", "core", "memory", "all"])
    play.add_argument("--deep", action="store_true")
    finish = entry("finish", "继续 play 已登记的主实验、对照、报告与核对", "ew")
    finish.add_argument("--godot", help="相同版本的 Godot 可执行文件")
    entry("brief", "生成供 Agent 阅读的证据索引", "e")
    inspect = entry("inspect", "只读检查版本、接入能力和副作用线索", "pa")
    inspect.add_argument("--brief", action="store_true")
    entry("snapshot", "留存一份本地无头规则副本，不复制个人存档", "pa")
    r = entry("run", "登记并执行新实验", "pawt")
    r.add_argument("--preset", default="smoke")
    r.add_argument("--scenario", help="默认取适配器主循环")
    r.add_argument("--id", help="新实验名")
    r.add_argument("--out", help="指定实验目录，必须为空")
    r.add_argument("--version-tag", default="workspace")
    r.add_argument("--config", help="JSON 覆盖项")
    r.add_argument("--targets", help="开局前登记设计目标 JSON，原样存入实验计划")
    r.add_argument("--seeds", help="按身份号及局序排列的 JSON 整数数组")
    r.add_argument("--replicas", type=int)
    r.add_argument("--episodes", type=int)
    r.add_argument("--ability")
    r.add_argument("--taste")
    r.add_argument("--policy", choices=["agent", "random", "greedy", "search"], default="agent")
    r.add_argument("--step-cap", type=int)
    r.add_argument("--wall-seconds", type=float)
    r.add_argument("--log", choices=["compact", "full"])
    r.add_argument("--freeze", default=None, action="store_true", help="每局冻结开局存档")
    r.add_argument("--voluntary", default=None, action="store_true", help="另测自愿重开代理")
    res = entry("resume", "核验前缀并从首个空缺处继续", "pewt")
    res.add_argument("--start", type=int, default=1)
    entry("status", "查看上一次进度快照", "e")
    rep = entry("report", "重建离线报告", "e")
    scope = rep.add_mutually_exclusive_group()
    scope.add_argument("--player")
    scope.add_argument("--all", action="store_true")
    rep.add_argument("--refresh", action="store_true", help="重算缓存")
    query = entry("query", "为 Agent 导出限定范围的可追溯摘要", "e")
    for key in ["player", "ability", "taste", "scene", "issue"]:
        query.add_argument("--" + key)
    query.add_argument("--epoch", type=int)
    query.add_argument("--limit", type=int, default=12)
    events = entry("events", "按事件类型、原生文字或具体动作跨局定位", "e")
    for field in ("player", "ability", "taste", "scene", "action", "event", "text"):
        events.add_argument("--" + field)
    for field in ("epoch", "turn"):
        events.add_argument("--" + field, type=int)
    events.add_argument("--limit", type=int, default=8)
    entry("evidence", "只读查看选项、事件、原因与记忆变更", "r").add_argument(
        "--all", action="store_true"
    )
    replay = entry("replay", "从种子及存档复现到某一步并核验", "pr")
    replay.add_argument("--repeat", type=int, default=1)
    replay.add_argument("--repredict", action="store_true", help="另做策略重算和整局签名对照")
    fork = entry("branch", "核对前缀，换一次合法动作，多次配对延续", "pr")
    fork.add_argument("--alternative")
    fork.add_argument("--repeat", type=int, default=4)
    fork.add_argument("--criterion", choices=["loss", "fee", "reference", "different"], default="loss")
    ctrl = entry("controls", "从同一存档克隆配对对照", "epw")
    ctrl.add_argument(
        "--suite",
        choices=["memory", "planning", "sensitivity", "baselines", "replication", "all"],
        default="all",
    )
    ctrl.add_argument("--blocks", type=int)
    ctrl.add_argument("--epoch", type=int)
    ctrl.add_argument("--players")
    ctrl.add_argument("--name", default="matched")
    ctrl.add_argument("--no-report", action="store_true")
    pair = entry("pairs", "查同一起点的首次输入分歧，或构建离线配对浏览页", "e")
    pair.add_argument("--source", choices=["controls", "replicates"], default="controls")
    pair.add_argument("--name", default="matched")
    pair.add_argument("--contrast")
    pair.add_argument("--round", type=int)
    pair.add_argument("--player")
    pair.add_argument("--limit", type=int, default=4)
    pair.add_argument("--direction", choices=["-1", "0", "1"])
    pair.add_argument("--build", action="store_true", help="核验全组并生成所有配对的 HTML，忽略筛选")
    extra = entry("replicate", "固定存档，多轮新种子配对复测与独立核对", "epw")
    extra.add_argument("--suite", choices=["memory", "planning", "both"])
    extra.add_argument("--rounds", type=int)
    extra.add_argument("--epoch", type=int)
    extra.add_argument("--seed", type=int)
    extra.add_argument("--exclude-seeds", help="不参加抽样的额外种子 JSON 数组")
    extra.add_argument("--name", default="maps")
    extra_mode = extra.add_mutually_exclusive_group()
    extra_mode.add_argument("--plan-only", action="store_true")
    extra_mode.add_argument("--verify", action="store_true")
    ab = entry("compare", "两套本地实验的配对与匿名换序检验")
    ab.add_argument("--a", required=True)
    ab.add_argument("--b", required=True)
    ab.add_argument("--out")
    ab.add_argument("--reviews")
    survey = entry("survey", "生成一人一页的顺序配平问卷，默认仅演示")
    for side in ("a", "b"):
        survey.add_argument("--" + side, required=True, help="固定内容代号")
    survey.add_argument(
        "--experiments", nargs=2, metavar=("EXP_A", "EXP_B"), help="从两份匹配的深审报告登记特征"
    )
    survey.add_argument("--split", choices=("train", "validation"), required=True)
    roster = survey.add_mutually_exclusive_group()
    roster.add_argument("--count", type=int, help="自动生成匿名 ID 的个数，默认 2")
    roster.add_argument("--people", help="无表头、逐行匿名代号的文本文件")
    collect = entry("collect", "按事前分配表将本地问卷还原为固定内容顺序的 CSV")
    collect.add_argument("--survey", nargs="+", required=True, help="一个或多个本地登记目录")
    collect.add_argument("--responses", nargs="+", help="JSON 或其所在目录，默认从各自 responses 读取")
    for step in (survey, collect):
        step.add_argument("--out", required=True, help="新目录或新 CSV")
        step.add_argument("--human", action="store_true", help="用于自愿匿名真人记录。两步都要显式指定")
    cal = entry("calibrate", "本地匿名配对反馈的导入与留出检验")
    cal.add_argument("--feedback", required=True)
    cal.add_argument("--out")
    cal.add_argument("--synthetic", action="store_true")
    entry("audit", "核对报告、日志、身份和样本分母", "e").add_argument("--deep", action="store_true")
    return parser


def invoke(a):
    cmd = a.cmd
    if cmd in ("health", "intervention", "health-check"):
        from .health import cli as health_cli

        return health_cli.execute(a)
    if cmd in ("reference", "validate"):
        from .experience.validation import run

        return run(a)
    if cmd == "catalog":
        from .catalog import scan

        return scan(a.base, a.match, a.project, a.exact)
    if cmd in ("run", "play", "doctor") and a.config:
        # Optional specialised inputs must be validated before any game process.
        config = load(a.config)
        if not isinstance(config, dict):
            raise ValueError("expected config object")
        if config.get("scenario_options"):
            from .agent import plug

            source = probe(a.project, a.godot, a.adapter)
            if source["adapter"] and not source["blockers"]:
                hook = plug(dict(source=source))
                if hook and hasattr(hook, "validate_options"):
                    hook.validate_options(config["scenario_options"])
    if cmd in ("scaffold", "doctor"):
        from .onboard import doctor, scaffold

        return scaffold(a) if cmd == "scaffold" else doctor(a)
    if cmd == "finish":
        from .workflow import finish

        return finish(a)
    if cmd == "brief":
        from .agent import brief

        return brief(a.experiment)
    if cmd == "play":
        from .agent import play

        return play(a)
    if cmd == "snapshot":
        from .archive import snapshot

        return snapshot(a.project or ".", a.godot, a.adapter)
    if cmd == "inspect":
        result = probe(a.project, a.godot, a.adapter)
        if a.brief:
            for k in ["loops", "rng", "telemetry_candidates", "tests", "data"]:
                result[k] = dict(count=len(result[k]), examples=result[k][:4])
        return result
    if cmd in ("run", "resume"):
        if cmd == "run":
            from .health.cli import settings as health_settings

            options = health_settings(load(a.config) if a.config else {}, a)
            path, m = manifest(
                a.project,
                a.preset,
                a.id,
                a.out,
                options,
                a.adapter,
                a.godot,
                a.scenario,
                a.replicas,
                a.episodes,
                dict(ability=a.ability, taste=a.taste, id=a.players),
                load(a.seeds) if a.seeds else None,
                dict(
                    step_cap=a.step_cap,
                    wall_seconds=a.wall_seconds,
                    log=a.log,
                    freeze=a.freeze,
                    forced=False if a.voluntary else None,
                    workers=a.workers,
                ),
                a.policy,
                a.version_tag,
            )
        else:
            path = exp_path(a.experiment)
            m = load(path / "manifest.json")
        if not a.quiet:
            print("实验目录", path, file=sys.stderr, flush=True)
        summary = execute(
            path,
            m,
            a.workers,
            a.through,
            getattr(a, "start", 1),
            a.players,
            a.quiet,
            a.project,
            a.godot,
        )
        result = dict(id=m["id"], folder=str(path), summary=summary)
        if not a.no_report:
            from .report import build

            result["report"] = build(path)
        return result
    if cmd == "status":
        path = exp_path(a.experiment)
        from .workflow import status

        result = (
            load(path / "status.json")
            if (path / "status.json").exists()
            else {"registered": load(path / "manifest.json")["plan"]}
        )
        flow = status(path)
        if flow:
            result["workflow"] = flow
        return result
    if cmd == "report":
        from .report import build

        return build(exp_path(a.experiment), a.player, a.refresh)
    if cmd == "events":
        from .events import examine

        return examine(a)
    if cmd == "query":
        from .report import query

        return query(a)
    if cmd in ("replay", "evidence", "branch"):
        from .replay import handle

        return handle(a)
    if cmd == "controls":
        from .controls import run_controls

        return run_controls(a)
    if cmd == "pairs":
        from .pairs import operate

        return operate(a)
    if cmd == "replicate":
        from .replicate import replicate

        return replicate(a)
    if cmd == "compare":
        from .compare import compare

        return compare(a)
    if cmd in ("survey", "collect"):
        from .survey import collect, survey

        return survey(a) if cmd == "survey" else collect(a)
    if cmd == "calibrate":
        from .calibration import calibrate

        return calibrate(a.feedback, a.out, a.synthetic)
    if cmd == "audit":
        from .audit import audit

        return audit(exp_path(a.experiment), a.deep)
    raise ValueError("unsupported command")


def main():
    a = arg_parser().parse_args()
    try:
        out = invoke(a)
        print(
            json.dumps(
                out, ensure_ascii=False, indent=None if a.json else 2, allow_nan=False, default=str
            )
        )
        if isinstance(out, dict) and (
            out.get("ok") is False
            or (isinstance(out.get("summary"), dict) and out["summary"].get("errors"))
        ):
            return 1
    except (AdapterError, ValueError, OSError, RuntimeError, KeyError, TypeError) as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("已停止。play 的流程可用 finish，单独的 run 可用 resume 读取检查点。", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
