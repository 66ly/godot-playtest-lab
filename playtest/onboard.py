"""Read-only onboarding plus deterministic preflight for a trusted adapter."""

import math
from pathlib import Path

from . import ROOT, policy, profiles
from .agent import intake
from .bridge import Godot, adapter_for, probe
from .common import as_path, atomic, clean_id, dump
from .engine import COMPLETED, run_one
from .replay import first_diff


def scaffold(a):
    name = clean_id(a.name)
    if "__" in name or "." in name or "-" in name or not name.isidentifier():
        raise ValueError("Use a plain Python identifier for a new adapter, e.g. railway")
    meta = probe(a.project, a.godot)
    dest = as_path(a.out) if a.out else ROOT / "drafts" / name
    if dest.is_relative_to(as_path(meta["project"])) or dest.is_relative_to(ROOT / "adapters"):
        raise ValueError("drafts must be outside the game and live adapter registry")
    if (ROOT / "adapters" / name).exists() or dest.exists():
        raise ValueError("choose a fresh adapter name and directory")
    desc = intake(meta)
    spec = dict(
        match={
            "project.godot": meta["name"] or "REPLACE_PROJECT_SIGNATURE",
            "TODO_game.gd": "REPLACE_WITH_NATIVE_ENTRY",
        },
        copy=[],
        suffixes=[".gd", ".tscn", ".tres", ".json"],
        default="core",
        primary=["strategy", "draft"],
        phases=["play"],
        scenarios={"core": "填写起点、目标与结束语义"},
        supported=[],
        unsupported=["草稿待验证"],
        instructions="填写允许继承的状态、观察来源与不能测量的内容。",
    )
    dest.mkdir(parents=True)
    import json

    atomic(dest / "adapter.template.json", json.dumps(spec, ensure_ascii=False, indent=2) + "\n")
    dump(dest / "inspection.json", desc)
    atomic(dest / "pt_adapter.gd", (ROOT / "templates" / "adapter.gd").read_bytes())
    atomic(
        dest / "CHECKLIST.md",
        """# 接入前逐项核对

1. 读取 inspection.json。确认主场景、Autoload、进度与随机源。假设所有网络、支付、外部执行和存档代码都需要人工复查。
2. 只挑选必要原生文件加入 copy。为 match 写项目名和唯一入口文件签名。明确目标受众、阶段、公开输入和真实终点。选择已知任务的进度单位。
3. 在 pt_adapter.gd 接入原生启动、观察、候选、推进和清理。用真实结算事件校验每个输入，禁止返回未公开的状态。确认时间窗与判定条件。
4. 按 docs/adapter.md 在实验室新建 adapters/"""
        + name
        + """，放入已审查的 pt_adapter.gd 与更名后的 adapter.json。保留此草稿做检查记录。
5. 用 inspect 和 doctor 测试。更换不可见信息做对照，再跑 smoke 和真实窗口抽查。准备新种子前登记假设。
""",
    )
    return dict(
        ok=True,
        state="draft_only",
        launched=False,
        registered=False,
        folder=str(dest),
        intake=desc,
        guide=str(ROOT / "docs" / "adapter.md"),
    )


def validate(r):
    if r["status"] not in COMPLETED + ("budget_steps",):
        raise ValueError(str(r["error"])[:650])
    if not r["steps"]:
        raise ValueError("no observed decision in this scenario")
    for s in r["steps"]:
        n = s["n"]
        if not s.get("origin") or not s.get("state"):
            raise ValueError(f"D{n} missing provenance")
        if not s["feedback"]["events"]:
            raise ValueError(f"D{n} no settlement event")
        for a in s["actions"]:
            for key in ("method", "id", "title", "kind", "effect"):
                if not isinstance(a.get(key), str) or not a[key]:
                    raise ValueError(f"D{n} action.{key}")
            if len(a["feat"]) != 6:
                raise ValueError(f"D{n} preference vector dimension")
            for v in a["feat"] + [a[k] for k in ("sal", "base", "risk", "cost")]:
                if not isinstance(v, (float, int)) or not math.isfinite(v):
                    raise ValueError(f"D{n} non-finite feature")
    return r


def doctor(a):
    meta = probe(a.project, a.godot, a.adapter)
    desc = intake(meta)
    if not desc["ok"]:
        return desc
    name, spec = adapter_for(Path(meta["project"]), meta["adapter"])
    c = profiles.config(a.config)
    c["log"] = "full"
    if not 1 <= a.steps <= 1000:
        raise ValueError("choose a prefix from 1 to 1000 decisions")
    if not 0 < a.seed < 2**31:
        raise ValueError("seed must be in [1,2^31)")
    c["step_cap"] = a.steps
    scene = a.scenario or spec["default"]
    if scene not in spec["scenarios"]:
        raise ValueError("unknown scenario")
    sc = dict(id=scene, options=c.get("scenario_options", {}))
    ps = profiles.players(c, spec, 1)
    who = next((p for p in ps if p["ability"] == "tactic"), ps[0])

    def once(g):
        return validate(
            run_one(
                g, who, policy.blank(), "", c, sc, a.seed, 70231, 1, "probe__" + who["id"] + "__0001"
            )
        )

    with Godot(meta) as g:
        hello = g.hello.get("caps")
        original = once(g)
        reset = once(g)
    with Godot(meta) as g:
        restart = once(g)
    same = first_diff(original, reset)
    fresh = first_diff(original, restart)
    return dict(
        ok=same is None and fresh is None,
        launched=True,
        project=meta["name"],
        adapter=name,
        scenario=scene,
        capabilities=hello,
        seed=a.seed,
        player=who["id"],
        steps=len(original["steps"]),
        limit=a.steps,
        terminal=original["status"],
        signature=original["signature"],
        first_difference_reset=same,
        first_difference_restart=fresh,
        observed_phases=sorted({s["view"]["phase"] for s in original["steps"]}),
        evidence="相同策略和种子，比较进程内重置与新进程。budget_steps 表示主动结束前缀。仍需检查可见性、交互覆盖和真实窗口。",
    )
