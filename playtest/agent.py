"""One-command workflow and bounded, evidence-only brief for external agents."""

import contextlib
import sys
from argparse import Namespace
from importlib import import_module

from . import ROOT
from .archive import snapshot
from .audit import audit
from .bridge import probe
from .catalog import extras
from .common import clean_id, exp_path, load
from .controls import run_controls
from .engine import execute, manifest
from .judgement import infer
from .present import cmd, command_opts, uri
from .report import build


def intake(meta):
    stop = list(meta.get("blockers", []))
    if not meta["adapter"]:
        stop.append("new_adapter_required")
    return dict(
        ok=not stop,
        state="inspect_only" if stop else "supported",
        launched=False,
        folder=meta["project"],
        name=meta["name"],
        adapter=meta["adapter"],
        engine=meta["engine_version"],
        main=meta["main"],
        languages=meta["language"],
        autoload=meta["autoload"],
        loops=meta["loops"][:25],
        tests=meta["tests"][:15],
        random=meta["rng"][:15],
        telemetry=meta["telemetry_candidates"][:15],
        external=meta["external_candidates"][:25],
        blockers=stop,
        scenarios=meta["scenarios"],
        supported=meta.get("supported", []),
        unsupported=meta.get("unsupported", []),
        adapter_guide=str(ROOT / "docs/adapter.md"),
        example=str(ROOT / "adapters/relay"),
        instruction=(
            "只完成静态检查。读主场景和原生规则，确认副作用，增加独立适配器并通过测试后再跑。"
            if stop
            else "可在隔离项目中运行。只对已支持范围给出证据，避免推断真人感受。"
        ),
    )


def plug(m):
    adapter = clean_id(m["source"]["adapter"])
    hook = ROOT / "adapters" / adapter / "postflight.py"
    if hook.is_file() and not hook.is_symlink() and not hook.parent.is_symlink():
        return import_module("adapters." + adapter + ".postflight")
    return None


def brief(path):
    from .experience import briefing
    from .health import briefing as health_brief

    path = exp_path(path)
    m = load(path / "manifest.json")
    z = load(path / "analysis/overview.json")
    opts = command_opts(path, m)
    status = load(path / "status.json")
    if z["plan_hash"] != m["plan_hash"] or status["total"] != z["summary"]["episodes"]:
        raise ValueError("Report is stale. Run report --all first.")
    main = z["summary"]
    examples = []

    def add(label, p):
        if not p:
            return
        examples.append(
            dict(
                topic=label,
                run=p["run"],
                decision=p["n"],
                scene=p["scene"],
                turn=p["turn"],
                action=p.get("title", p.get("actual")),
                outcome={k: p[k] for k in ("loss", "impact") if k in p},
                alt=p.get("alternative"),
                html=str(path / "report" / uri(p)),
                replay=cmd(p, opts),
                evidence="python3 -m playtest evidence --run "
                + p["run"]
                + " --decision "
                + str(p["n"])
                + opts["external"],
            )
        )

    for q in z["risks"]:
        add(q["code"], q["evidence"])
    add("peak", z["peak"])
    add("opening", z["start"])
    if z.get("domain", {}).get("top"):
        add("planned", z["domain"]["top"])
    for p in m["players"]:
        x = load(path / "analysis/players" / (p["id"] + ".json.gz"))["person"]
        if x["memory_case"]:
            add("memory", x["memory_case"])
            break
    samples = []
    for s in z["controls"]:
        for k, v in s["contrasts"].items():
            samples.append(
                dict(
                    suite=s["name"],
                    code=k,
                    label=v["label"],
                    pairs=v["pairs"],
                    left=v["left"],
                    right=v["right"],
                    tested=v["testable"],
                    effect=v["success"],
                    improved=v["improved"],
                    reversed=v["worse"],
                )
            )
    extra = plug(m)
    custom = extra.brief(z) if extra and hasattr(extra, "brief") else {}
    if extra and hasattr(extra, "evidence"):
        custom.update(extra.evidence(path, z))
    experience = briefing(path, z)
    return dict(
        ok=True,
        experience=experience,
        health=health_brief(path, z),
        additional_studies=extras(path, m),
        adapter_details=custom,
        experiment=z["id"],
        version=z["source_hash"],
        project=z["project"],
        scenario=z["description"],
        query=z["question"],
        main=main,
        metrics={
            k: z["metrics"][k]
            for k in ("success", "progress", "choices", "novelty", "familiar", "wait", "unexpected")
        },
        scope=z["support"],
        unobserved=z["limits"],
        human_calibration=experience.get("human_calibration", False),
        hypotheses=infer(z["controls"]),
        contrasts=samples,
        risks=[
            {
                k: q[k]
                for k in (
                    "code",
                    "label",
                    "qualification",
                    "affected",
                    "exposed",
                    "signal",
                    "against",
                    "test",
                    "trade",
                )
            }
            for q in z["risks"]
        ],
        examples=examples,
        entry=str(path / "report/index.html"),
        markdown=str(path / "report/SUMMARY.md"),
        analysis=str(path / "analysis/overview.json"),
        status=str(path / "status.json"),
        next_step="读取关键 evidence 与对照，说明可观察事实、解释、反例、未测项和可逆测试。模型不能给出真人乐趣或留存率。",
    )


def play(a):
    meta = probe(a.project, a.godot, a.adapter)
    checked = intake(meta)
    if not checked["ok"]:
        return checked
    base = snapshot(a.project, a.godot, a.adapter)
    from .health.cli import settings as health_settings

    settings = health_settings(load(a.config) if a.config else {}, a, meta)
    if a.question:
        settings["query"] = a.question
    path, m = manifest(
        a.project,
        a.preset,
        a.id,
        a.out,
        settings,
        a.adapter,
        a.godot,
        a.scenario,
        a.replicas,
        a.episodes,
        overrides={"workers": a.workers},
        version_tag=a.version_tag,
    )
    if base["source_hash"] != m["source"]["source_hash"]:
        raise ValueError("Source changed during registration.")
    print("实验", path, file=sys.stderr, flush=True)
    from .workflow import begin

    return begin(path, m, a)


def measure(path, m, a, mark):
    from .workflow import GROUPS

    mark("main")
    result = execute(path, m, a.workers, project="@frozen", exe=a.godot)
    review = {}
    extra = plug(m)
    if extra and hasattr(extra, "run") and not result.get("errors"):
        mark("adapter")
        review = extra.run(path, m)
    suites = GROUPS[a.controls]
    ctrl = {}
    completed = True
    if not result.get("errors"):
        for suite in suites:
            mark("controls/" + suite)
            part = run_controls(
                Namespace(
                    experiment=str(path),
                    project="@frozen",
                    godot=a.godot,
                    suite=suite,
                    name="agent-" + suite,
                    blocks=None,
                    epoch=None,
                    players=None,
                    workers=a.workers,
                    no_report=True,
                )
            )
            ctrl[suite] = part["summary"]
            completed = completed and part["ok"]
    mark("report")
    build(path)
    z = load(path / "analysis/overview.json")
    detail = {}
    if extra and hasattr(extra, "after") and not result.get("errors"):
        mark("adapter/after")
        detail = extra.after(path, m, z)
        review.update(detail)
    if a.deep and extra and hasattr(extra, "deep") and not result.get("errors"):
        mark("adapter/deep")
        additions = extra.deep(path, m, z, a.workers)
        review.update(additions)
        detail.update(additions)
    if a.deep and z["risks"] and not result.get("errors") and m["config"]["log"] == "full":
        mark("branches")
        from tools.followups import collect

        with contextlib.redirect_stdout(sys.stderr):
            detail["cases"] = collect(
                Namespace(experiment=str(path), project="@frozen", cases=3, repeat=4)
            )
        review["branches"] = detail["cases"]
    if detail:
        mark("report/final")
        build(path)
    if a.deep and completed and not result.get("errors") and m["config"]["log"] == "full":
        from .pairs import operate

        for suite, data in ctrl.items():
            name = "agent-" + suite
            if not data["done"] or data["pending"] or data["skipped"]:
                continue
            if not load(path / "controls" / name / "summary.json")["contrasts"]:
                continue
            mark("pairs/" + suite)
            operate(
                Namespace(
                    experiment=str(path),
                    name=name,
                    source="controls",
                    build=True,
                    limit=1,
                    player=None,
                    contrast=None,
                    round=None,
                    direction=None,
                )
            )
    mark("audit")
    audit_log = audit(path, deep=a.deep)
    summary = brief(path)
    # A fresh brief is regenerated in memory so that the report can be moved safely.
    return dict(
        ok=not result.get("errors") and completed,
        state="measured",
        experiment=m["id"],
        directory=str(path),
        controls=ctrl,
        postflight=review,
        audit=audit_log["ok"],
        brief=summary,
    )
