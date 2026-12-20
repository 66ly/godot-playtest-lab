"""Discover local experiments and portable study links without launching a game."""

from . import ROOT
from .common import as_path, digest, load
from .engine import plan_hash


def extras(path, m):
    result = []
    for source in ("controls", "replicates"):
        for record in sorted((path / source).glob("*/plan.json")):
            d = record.parent
            if d.is_symlink() or not d.resolve().is_relative_to(path.resolve()):
                continue
            plan = load(record)
            repeated = source == "replicates"
            if plan.get("base" if repeated else "experiment") != m["plan_hash"]:
                continue
            current = dict(
                source=source,
                name=d.name,
                epoch=plan["epoch"],
                rounds=plan.get("rounds", 1),
                planned=plan["planned"],
                plan=str(record),
                status="planned",
            )
            if (d / "status.json").is_file():
                x = load(d / "status.json")
                current.update(status="running_or_paused", done=x["done"], pending=x["pending"])
            if (d / "summary.json").is_file():
                x = load(d / "summary.json")
                if x.get("plan" if repeated else "registration") != digest(plan):
                    current.update(status="plan_mismatch")
                else:
                    current.update(
                        status="finished", summary=str(d / "summary.json"), paired=str(d / "paired.csv")
                    )
                    if repeated:
                        current.update(
                            markdown=str(d / "SUMMARY.md"),
                            faults=x["faults"],
                            measures={
                                k: dict(
                                    pairs=c["pairs"],
                                    people=c["people"],
                                    success=c["success"]["effect"],
                                    progress=c["progress"]["effect"],
                                    both=c["success"]["mixed"],
                                )
                                for k, c in x["results"].items()
                            },
                        )
                    view = d / "pairs" / "index.html"
                    if view.is_file() and (view.parent / "index.json").is_file():
                        current.update(viewer=str(view))
            result.append(current)
    return result


def scan(base, match="", project=None, exact=False):
    """Only examine registered children of one local root. No recursive user directory scan."""
    probe_data = None
    if project:
        from .bridge import probe

        probe_data = probe(project)
    if exact and (not probe_data or not probe_data.get("source_hash")):
        raise ValueError("use --exact with an inspectable --project")
    want = match.casefold().strip()
    root = as_path(base) if base else ROOT / "experiments"
    if base and not root.is_dir():
        raise ValueError("experiment folder is missing")
    trials = []
    issues = []
    for f in sorted(root.glob("*/manifest.json")):
        p = f.parent
        if p.is_symlink() or f.is_symlink() or not p.resolve().is_relative_to(root.resolve()):
            continue
        try:
            m = load(f)
            if m["plan_hash"] != plan_hash(m):
                raise ValueError("changed manifest")
            src = m["source"]
            sid = src["source_hash"]
            if want and not any(
                want in str(v).casefold()
                for v in (
                    m["id"],
                    src["name"],
                    src["adapter"],
                    m["scenario"]["id"],
                    sid,
                    m["version_tag"],
                )
            ):
                continue
            same = None
            if probe_data:
                same = (
                    bool(probe_data.get("source_hash"))
                    and probe_data.get("source_hash") == sid
                    and probe_data.get("adapter") == src["adapter"]
                )
                if not same and (exact or as_path(src["project"]) != as_path(project)):
                    continue
            state = load(p / "status.json") if (p / "status.json").is_file() else {}
            count = state.get("total", 0)
            pending = state.get("pending", m["plan"])
            audit = p / "verification" / "audit-deep.json"
            report = p / "report" / "index.html"
            valid = False
            complete = False
            if report.is_file() and (p / "analysis/overview.json").is_file():
                z = load(p / "analysis/overview.json")
                valid = (
                    z.get("plan_hash") == m["plan_hash"]
                    and z["summary"]["episodes"] == count
                    and z["summary"]["pending"] == pending
                )
                if audit.is_file() and valid:
                    q = load(audit)
                    complete = bool(
                        q.get("ok")
                        and q["plan_hash"] == m["plan_hash"]
                        and q["episodes"] == count
                        and q["measurement_hash"] == z["measurement_hash"]
                        and q["pending"] == pending
                    )
            trials.append(
                dict(
                    id=m["id"],
                    project=src["name"],
                    adapter=src["adapter"],
                    scenario=m["scenario"]["id"],
                    registered=m["registered"],
                    source=sid,
                    preset=m["preset"],
                    people=len(m["players"]),
                    plan=m["plan"],
                    executed=count,
                    pending=pending,
                    errors=len(state.get("errors", [])),
                    same_snapshot=same,
                    reported=valid,
                    deep_audit_recorded=complete,
                    folder=str(p),
                    entry=str(report) if valid else None,
                )
            )
        except (ValueError, TypeError, OSError, KeyError, AttributeError) as e:
            issues.append(dict(folder=str(p), reason=str(e)[:200]))
    trials.sort(key=lambda x: (x["registered"], x["id"]), reverse=True)
    return dict(
        ok=True,
        base=str(root),
        count=len(trials),
        invalid=issues,
        experiments=trials,
        note="仅列本地登记目录。same_snapshot 比较适配器和源文件，重放还会检查引擎和策略。历史核验标志不代替重新核验。",
    )
