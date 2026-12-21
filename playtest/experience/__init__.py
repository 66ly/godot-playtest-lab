"""Versioned, descriptive experience measurements for reports and external agents."""

from pathlib import Path

from ..common import digest, dump, files_hash, load, writer
from ..present import labels
from ..stats import group, ratio
from .behavior import names, present, sensitivity
from .estimate import DIMS, DRAWS, MIN_FLIPS, PAIRED, SEED, measures, populations
from .findings import definitions, describe, findings, missing_comparisons, player_advice
from .observe import player_facts, rules_for, supplemental, timeline
from .pairs import studies

VERSION = "experience-2"
FILES = {
    "page": "report/experience.html",
    "data": "analysis/experience.json",
    "scores": "analysis/experience-scores.csv",
    "groups": "analysis/experience-groups.csv",
    "players": "analysis/experience-players.csv",
    "windows": "analysis/experience-windows.csv",
    "validation": "analysis/experience-validation.csv",
}


ARTIFACTS = (*FILES.values(), "report/assets/experience.js", "report/data/experience.js")


def artifact_digest(path):
    return files_hash(path, [path / name for name in ARTIFACTS])


def needs_build(path, overview=None):
    if overview is None:
        filename = path / "analysis/overview.json"
        if not filename.is_file():
            return True
        overview = load(filename)
    view = overview.get("experience")
    return (
        not view
        or view.get("version") != VERSION
        or view.get("generator") != version()
        or not all((path / name).is_file() for name in ARTIFACTS)
    )


def version():
    root = Path(__file__).parent
    return files_hash(root, [f for f in root.iterdir() if f.suffix in (".py", ".js", ".css")])


def choices(z):
    info = z.get("retention") or {}
    counts = info.get("observed") or {}
    yes = counts.get("continue", 0)
    n = yes + counts.get("stop", 0)
    if not n or z["mandatory"]:
        return None
    return {"yes": yes, "n": n, "rate": ratio(yes, n), "scenarios": info.get("scenarios", [])}


def assemble(path, m, z, episodes, adapter=None, refresh=False, evidence=None):
    rules = rules_for(adapter, m)
    config = m["config"]
    matched, info = studies(path)
    windows = timeline(m["epochs"])
    by_player = group(episodes, lambda r: r["player_id"])
    people = [
        player_facts(
            path, p, by_player.get(p["id"], []), matched, rules, windows, refresh, config["thresholds"]
        )
        for p in m["players"]
    ]
    groups = populations(people, config, windows, info)
    voluntary = choices(z)
    metric_names = names(rules)
    tolerance = config["thresholds"]["competitive"]
    for g in groups:
        describe(g, rules, voluntary, tolerance)
    for p in people:
        scores = measures([p], config["thresholds"]["interval_clusters"], info)
        p["behavior"] = present(scores, metric_names)
        p["reasons"] = {k: v["reason"] for k, v in scores.items() if v["reason"]}
        p["contrasts"] = {k: scores[k] for k in PAIRED}
        p["individual_growth"] = supplemental([p], windows)["growth"]
        p["advice"] = player_advice(p)
        del p["growth"]
        del p["repeat_causes"]
    notes = findings(groups, rules, config["thresholds"])
    supplement = getattr(adapter, "experience_notes", None)
    tailored = supplement(path, m, z, groups, info) if supplement else {}
    if "priorities" in tailored:
        indexed = {q["dimension"]: q for q in notes}
        focus = [dict(indexed[k], **item) for k, item in tailored["priorities"].items() if k in indexed]
        notes = focus + [q for q in notes if q["dimension"] not in tailored["priorities"]]
    notes.extend(tailored.get("findings", []))
    for g in groups:
        g["behavior"] = present(g["scores"], metric_names, voluntary if not g["index"] else None)
        g["sensitivity"] = sensitivity(g, rules, tolerance)
    report = {
        "version": VERSION,
        "generator": version(),
        "plan": m["plan_hash"],
        "measurement": z["measurement_hash"],
        "id": m["id"],
        "source": z["source_hash"],
        "project": z["project"],
        "preset": m["preset"],
        "epochs": m["epochs"],
        "mandatory": z["mandatory"],
        "summary": z["summary"],
        "behavior": groups[0]["behavior"],
        "sensitivity": groups[0]["sensitivity"],
        "metric_names": metric_names,
        "dimensions": DIMS,
        "order": list(DIMS),
        "rules": rules,
        "methods": definitions(rules, config["thresholds"]["competitive"]),
        "limits": {
            "min_changes": MIN_FLIPS,
            "draws": DRAWS,
            "seed": SEED,
            "min_blocks": config["thresholds"]["interval_clusters"],
        },
        "labels": labels(m),
        "studies": info,
        "voluntary": voluntary,
        "findings": notes,
        "gaps": missing_comparisons(groups),
        "groups": groups,
        "players": {p["id"]: p for p in people},
        "related": tailored.get("related", []),
        "context": tailored.get("context"),
    }
    from .validation import attach

    attach(path, report, m, z, evidence)
    return report


LAYERS = (
    "behavior",
    "sensitivity",
    "benchmark",
    "predictions",
    "human_calibration",
    "validation",
    "context",
)


def publish(path, m, z, rows, adapter, refresh, evidence=None):
    from .render import save

    report = assemble(path, m, z, rows, adapter, refresh, evidence)
    save(path, report)
    z["human_calibration"] = report["human_calibration"]
    scores = report["groups"][0]
    z["experience"] = {
        "version": VERSION,
        "generator": report["generator"],
        "files": FILES,
        "digest": digest(report),
        "artifacts": artifact_digest(path),
        "dimensions": DIMS,
        "methods": report["methods"],
        "scores": scores["scores"],
        **{key: report[key] for key in LAYERS},
        "findings": report["findings"],
        "gaps": report["gaps"],
        "extra": scores["extra"],
        "studies": report["studies"],
        "voluntary": report["voluntary"],
        "groups": [
            {
                "index": g["index"],
                "label": g["label"],
                "ability": g["ability"],
                "taste": g["taste"],
                "n": g["n"],
                "behavior": {k: v["display"] for k, v in g["behavior"].items()},
                "sensitivity": g["sensitivity"],
                "contrasts": {
                    k: {
                        name: g["scores"][k][name]
                        for name in ("net", "net_interval95", "n", "tested", "reason")
                    }
                    for k in PAIRED
                },
            }
            for g in report["groups"]
        ],
    }
    return report


def briefing(path, overview):
    view = overview.get("experience")
    if needs_build(path, overview):
        return {
            "available": False,
            "reason": "报告需要更新或有文件缺失。请用 report --all 从现有日志生成。",
        }
    return {
        "available": True,
        "model": view["version"],
        **{key: view[key] for key in LAYERS},
        "meaning": "先读 behavior 的名称、数值和单位。pp 表示所有配对的胜率差，0 为持平。benchmark 只报同协议的游戏分位。predictions 只在独立真人验证通过后给出对应问卷预测。旧 scores 仅供核对计数。没有总分。",
        "files": {k: str(path / name) for k, name in view["files"].items()},
        "dimensions": view["dimensions"],
        "scores": view["scores"],
        "formulas": view["methods"],
        "findings": view["findings"],
        "gaps": view["gaps"],
        "trend": view["extra"]["windows"],
        "groups": [g for g in view["groups"] if not (g["ability"] and g["taste"])],
        "within_run": view["extra"]["growth"],
        "voluntary": view["voluntary"],
    }


def audit_report(path, overview, required=False):
    """Keep older archived measurements auditable without rewriting their manifests."""
    view = overview.get("experience")
    if view is None:
        if required:
            raise ValueError("Missing experience measurements")
        return None
    required_files = (
        FILES
        if view.get("version") != "experience-1"
        else {k: v for k, v in FILES.items() if k != "validation"}
    )
    if view["files"] != required_files or not all(
        (path / filename).is_file() for filename in required_files.values()
    ):
        raise ValueError("Missing experience files. Run report --all.")
    data = load(path / FILES["data"])
    if (
        view.get("artifacts") != artifact_digest(path)
        or data["plan"] != overview["plan_hash"]
        or data["measurement"] != overview["measurement_hash"]
        or data["source"] != overview["source_hash"]
        or data["version"] != view["version"]
        or data["studies"] != view["studies"]
        or data["methods"] != view["methods"]
        or data["groups"][0]["extra"] != view["extra"]
        or data["dimensions"] != view["dimensions"]
        or data["summary"] != overview["summary"]
        or (
            data["version"] == VERSION
            and (
                any(data.get(k) != view.get(k) for k in LAYERS)
                or data["behavior"] != data["groups"][0]["behavior"]
                or data["human_calibration"] != overview.get("human_calibration")
            )
        )
        or data["groups"][0]["scores"] != view["scores"]
        or data["gaps"] != view["gaps"]
        or data["findings"] != view["findings"]
        or data["groups"][0]["scores"]["return"]["score"] is not None
        or digest(data) != view["digest"]
    ):
        raise ValueError("Experience report mismatch. Run report --all.")
    if data["version"] == VERSION:
        from .validation import verify

        verify(data, overview)
    return {"model": data["version"], "groups": len(data["groups"]), "players": len(data["players"])}


def viewer_ready(path, basis, name):
    """Expose newly built paired replays without recomputing the underlying observations."""
    from .render import save

    overview = path / "analysis/overview.json"
    if not overview.is_file():
        return
    with writer(path):
        z = load(overview)
        view = z.get("experience")
        if not view or view.get("generator") != version():
            return
        records = [
            s
            for series in view["studies"].values()
            for s in series
            if s["basis"] == basis and s["name"] == name and not s["has_page"]
        ]
        if not records:
            return
        audit_report(path, z, required=True)
        data = load(path / FILES["data"])
        for row in records:
            row["has_page"] = True
        data["studies"] = view["studies"]
        save(path, data)
        view["digest"] = digest(data)
        view["artifacts"] = artifact_digest(path)
        dump(overview, z)
