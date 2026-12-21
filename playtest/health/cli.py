"""Health commands reuse saved outcomes by default."""

from pathlib import Path

from ..common import exp_path, load
from . import briefing, experiment, goals, needs_build, traces


def commands(entry):
    experiment.commands(entry)
    entry("health-check", "运行有已知答案的设计诊断自检，不启动游戏")
    q = entry("health", "按设计目标检查本批记录。更换目标无需重玩", "e")
    rules = q.add_mutually_exclusive_group()
    rules.add_argument("--targets", help="改用目标 JSON，标为回顾性检查")
    rules.add_argument("--defaults", action="store_true", help="恢复预登记目标或适配器的默认目标")
    att = q.add_mutually_exclusive_group()
    att.add_argument(
        "--intervention", action="append", help="挂接与本批匹配的机制实验目录，可重复指定，替换已有挂接"
    )
    att.add_argument("--clear-interventions", action="store_true", help="取消挂接，保留原实验文件")
    q.add_argument("--full", action="store_true", help="包括未设目标的指标、分母、局限和回放")
    q.add_argument("--catalog", action="store_true", help="列出本批所有实测指标的 ID、单位和适用条件")
    q.add_argument("--verify", action="store_true", help="核对现有结果，禁止重建")


def settings(config, a, source=None):
    cfg = dict(config)
    if getattr(a, "targets", None):
        if "health_targets" in cfg:
            raise ValueError("Use --targets or config.health_targets, not both")
        cfg["health_targets"] = load(Path(a.targets).expanduser())
    if "health_targets" in cfg:
        from .. import profiles
        from ..bridge import adapter_for, probe

        goals.validate(cfg["health_targets"])
        source = source or probe(a.project, a.godot, a.adapter)
        if not source.get("adapter") or source.get("blockers"):
            raise ValueError("Cannot check targets without an approved, compatible local adapter")
        _, spec = adapter_for(Path(source["project"]), source["adapter"])
        module = traces.adapter_for({"spec": spec, "source": source})
        goals.validate_for(cfg["health_targets"], profiles.config(cfg), module)
    return cfg


def execute(a):
    from ..audit import audit
    from ..report import build

    if a.cmd == "intervention":
        return experiment.execute(a)
    if a.cmd == "health-check":
        from .benchmark import run

        return run()
    path = exp_path(a.experiment)
    modify = any((a.targets, a.defaults, a.intervention, a.clear_interventions))
    if a.verify:
        if modify or a.catalog or a.full:
            raise ValueError("Use --verify alone")
        view = audit(path).get("health")
        if not view or needs_build(path):
            raise ValueError("Missing or stale diagnosis. Run report --all.")
        return dict(ok=True, health=view)
    if a.targets:
        m = load(path / "manifest.json")
        goals.validate_for(load(Path(a.targets).expanduser()), m["config"], traces.adapter_for(m))
    if modify or needs_build(path):
        build(path, health_request=a)
    z = load(path / "analysis/overview.json")
    if z["summary"]["episodes"] != load(path / "status.json")["total"]:
        raise ValueError("Stale summary. Run report --all.")
    if a.catalog:
        keys = ("name", "unit", "value", "n", "basis", "limitation")
        return {
            k: {prop: v[prop] for prop in keys}
            for k, v in briefing(path, z, True)["measurements"].items()
        }
    return briefing(path, z, a.full)
