"""A restartable wrapper around the complete one-command playtest.

A workflow freezes its budget and comparison suites before the first launch.
Each original runner remains responsible for validating and reusing its files.
No phase is treated as complete merely because a status file says so.
"""

from argparse import Namespace

from .common import digest, dump, exp_path, load, now, writer
from .controls import arms
from .engine import verify_version, worker_count

GROUPS = {"none": [], "memory": ["memory"], "core": ["memory", "planning", "baselines"], "all": ["all"]}


def design(m, controls, deep):
    suites = GROUPS[controls]
    return dict(
        protocol="play-1",
        base=m["plan_hash"],
        controls=controls,
        deep=bool(deep),
        suites=suites,
        conditions=digest({s: arms(s) for s in suites}),
    )


def begin(path, m, a):
    folder = path / "workflow"
    folder.mkdir()
    plan = design(m, a.controls, a.deep)
    dump(folder / "request.json", dict(plan=plan, fingerprint=digest(plan), registered=now()))
    return drive(path, m, a.workers, a.godot, False)


def finish(a):
    path = exp_path(a.experiment)
    return drive(path, load(path / "manifest.json"), a.workers, a.godot, True)


def status(path):
    f = path / "workflow"
    if not (f / "request.json").is_file():
        return None
    return load(f / "status.json") if (f / "status.json").is_file() else dict(phase="registered")


def drive(path, m, workers, godot, resuming):
    from .agent import brief, measure
    from .audit import audit

    folder = path / "workflow"
    if not (folder / "request.json").is_file():
        raise ValueError(
            "This experiment has no one-command workflow. Use resume and controls for manually registered experiments."
        )
    if folder.is_symlink() or not folder.resolve().is_relative_to(path.resolve()):
        raise ValueError("external workflow folder")
    with writer(folder):
        record = load(folder / "request.json")
        plan = record["plan"]
        if plan != design(m, plan["controls"], plan["deep"]) or record["fingerprint"] != digest(plan):
            raise ValueError("Workflow or comparison definition has changed.")
        worker_count(workers if workers is not None else m["config"]["workers"], len(m["players"]))
        before = status(path)
        # On successful completion another finish only reads the results and checks them.
        # In particular this never replaces the original elapsed-time information.
        if resuming:
            verify_version(m, "@frozen", godot)
            if before["phase"] == "completed" and (folder / "result.json").is_file():
                prior = load(folder / "result.json")
                if prior["fingerprint"] != record["fingerprint"]:
                    raise ValueError("wrong workflow result")
                data = prior["outcome"]
                if not data["ok"]:
                    raise ValueError("invalid completion")
                from .experience import needs_build
                from .health import needs_build as needs_health

                if needs_build(path) or needs_health(path):
                    from .report import build

                    build(path)
                checked = audit(path, deep=plan["deep"])
                for suite in plan["suites"]:
                    if checked["controls"]["agent-" + suite]["pending"]:
                        raise ValueError("unfinished control")
                return dict(
                    **data,
                    brief=brief(path),
                    directory=str(path),
                    workflow=before,
                    previously_complete=True,
                )
        state = dict(
            attempt=1 + before.get("attempt", 0),
            started=now(),
            resumed=resuming,
            controls=plan["controls"],
            deep=plan["deep"],
            plan=record["fingerprint"],
            previous_phase=before["phase"],
        )

        def mark(phase):
            state.update(phase=phase, updated=now())
            dump(folder / "status.json", state)

        args = Namespace(workers=workers, godot=godot, controls=plan["controls"], deep=plan["deep"])
        try:
            result = measure(path, m, args, mark)
            portable = {k: v for k, v in result.items() if k not in ("directory", "brief")}
            dump(folder / "result.json", dict(outcome=portable, fingerprint=record["fingerprint"]))
            mark("completed" if result["ok"] else "review_required")
            return dict(**result, workflow=state, previously_complete=False)
        except BaseException as exc:
            state.update(interrupted_at=state.get("phase", "starting"), exception=type(exc).__name__)
            mark("interrupted")
            raise
