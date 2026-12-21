"""Anonymous, opt-in reference records. Never search the user's experiments for peers."""

from collections import Counter
from math import isfinite
from pathlib import Path
from re import fullmatch

from .. import ROOT
from ..calibration import FEATURES, anonymous
from ..common import as_path, digest, dump, files_hash, load
from ..stats import percentile
from .estimate import DIMS, PAIRED, rounded

SCHEMA = "lab-reference-1"
MIN_GAMES = 10
SCOPE = ("genre", "game", "protocol", "content")
KEYS = tuple(k for k in DIMS if k != "return")


def codes(args):
    result = {k: getattr(args, k) for k in SCOPE}
    if not all(isinstance(x, str) and anonymous(x) for x in result.values()):
        raise ValueError("Use four opaque codes (letters, digits, _ or -)")
    return result


def inputs(z):
    return {k: z["metrics"][k]["estimate"] for k in FEATURES}


def reference(m, z, data, scope):
    summary, cfg = data["summary"], m["config"]
    if (
        summary["complete"] != m["plan"]
        or summary["pending"]
        or summary["skipped"]
        or summary["exceptions"]
    ):
        raise ValueError("Reference requires all planned episodes without exceptions")
    # Names, project path, scenarios, question text and identifiers stay local.
    policy = {
        k: cfg.get(k)
        for k in (
            "policy_version",
            "step_cap",
            "forced",
            "freeze",
            "outcome",
            "thresholds",
            "normalize",
            "max_repeats",
        )
    }
    population = sorted(
        digest([p["ability"], p["taste"], p["replica"], p["params"], p["weights"]])
        for p in m["players"]
    )
    design = digest(
        [
            data["version"],
            m["source"]["engine_version"],
            files_hash(
                ROOT,
                [
                    ROOT / "playtest" / filename
                    for filename in ("policy.py", "engine.py", "profiles.py", "metrics.py")
                ],
            ),
            m["protocol"],
            m["epochs"],
            m["arm"],
            m["metrics_hash"],
            data["mandatory"],
            policy,
            population,
        ]
    )
    methods, values = {}, {}
    for k in KEYS:
        behavior = data["behavior"][k]
        value = behavior["estimate"]
        extra = None
        if k in PAIRED:
            sample = data["studies"][k]
            if not sample or sample[0]["missing"] or sample[0]["faults"]:
                value = None
            else:
                extra = {
                    field: sample[0][field]
                    for field in ("basis", "contrast", "rounds", "epoch", "people", "n")
                }
        if k == "payoff":
            extra = {name: data["rules"][name] for name in ("mode", "event", "stage")}
        methods[k] = digest([design, k, behavior["unit"], data["methods"][k], extra])
        values[k] = value
    build = m["source"]["source_hash"]
    record = {
        "schema": SCHEMA,
        **scope,
        "build": build,
        "version": digest([build, m["scenario"]]),
        "design": design,
        "features_method": z["measurement_hash"],
        "features": inputs(z),
        "definitions": methods,
        "values": values,
    }
    return {**record, "checksum": digest(record)}


def read_record(file):
    record = load(file)
    expected = {
        "schema",
        "checksum",
        "build",
        "version",
        "design",
        "features_method",
        "features",
        "definitions",
        "values",
        *SCOPE,
    }
    if (
        not isinstance(record, dict)
        or set(record) != expected
        or record["schema"] != SCHEMA
        or not all(isinstance(record[k], dict) for k in ("values", "features", "definitions"))
        or record["checksum"] != digest({k: v for k, v in record.items() if k != "checksum"})
        or set(record["values"]) != set(KEYS)
        or set(record["definitions"]) != set(KEYS)
        or set(record["features"]) != set(FEATURES)
    ):
        raise ValueError("Invalid reference or checksum")
    if not all(isinstance(record[k], str) and anonymous(record[k]) for k in SCOPE):
        raise ValueError("Invalid reference codes")
    hashes = [record[k] for k in ("build", "version", "design", "features_method")]
    if not all(
        isinstance(h, str) and fullmatch("[0-9a-f]{64}", h)
        for h in [*hashes, *record["definitions"].values()]
    ):
        raise ValueError("Invalid reference hashes")
    for k, x in {**record["features"], **record["values"]}.items():
        low = -1 if k in PAIRED else 0
        high = 1e5 if k in ("choices", "novelty") else 1
        if x is not None and (type(x) not in (int, float) or not isfinite(x) or not low <= x <= high):
            raise ValueError("Invalid reference value")
    return record


def export_reference(path, args):
    from . import FILES, audit_report, needs_build

    out = as_path(args.out)
    if (
        out.exists()
        or Path(args.out).expanduser().is_symlink()
        or out.suffix != ".json"
        or any((p / "project.godot").exists() or (p / "manifest.json").exists() for p in out.parents)
    ):
        raise ValueError("Use a new JSON file outside experiments and game projects")
    m, z = load(path / "manifest.json"), load(path / "analysis/overview.json")
    if needs_build(path, z):
        raise ValueError("Regenerate the report before exporting references")
    audit_report(path, z, True)
    audit = load(path / "verification/audit-deep.json")
    if (
        not audit["ok"]
        or not audit["deep"]
        or audit["plan_hash"] != m["plan_hash"]
        or audit["measurement_hash"] != z["measurement_hash"]
        or audit["episodes"] != m["plan"]
        or audit["pending"]
        or audit["skipped"]
        or audit["exclusions"]
    ):
        raise ValueError("Run audit --deep on this complete experiment before export")
    record = reference(m, z, load(path / FILES["data"]), codes(args))
    dump(out, record)
    return dict(ok=True, reference=str(out), checksum=record["checksum"])


def baseline(reason=None):
    return dict(
        status="insufficient",
        minimum=MIN_GAMES,
        provided=0,
        excluded={},
        metrics={},
        reason=reason or f"还没有可比游戏。每项至少需要 {MIN_GAMES} 款同类型、同测试条件的独立游戏。",
    )


def compare(target, records):
    candidates, excluded = [], Counter()
    for row in records:
        if row["game"].casefold() == target["game"].casefold() or row["build"] == target["build"]:
            excluded["self"] += 1
        elif any(row[k] != target[k] for k in ("genre", "protocol", "design")):
            excluded["protocol"] += 1
        else:
            candidates.append(row)
    # No picking a convenient version when multiple builds of a game were supplied.
    games = Counter(r["game"].casefold() for r in candidates)
    builds = Counter(r["build"] for r in candidates)
    peers = [r for r in candidates if games[r["game"].casefold()] == builds[r["build"]] == 1]
    excluded["duplicates"] = len(candidates) - len(peers)
    metrics = {}
    for k in KEYS:
        x = target["values"][k]
        cohort = [
            p
            for p in peers
            if p["definitions"][k] == target["definitions"][k] and p["values"][k] is not None
        ]
        vals = [p["values"][k] for p in cohort]
        row = {"n": len(vals), "percentile": None, "reason": None}
        if x is None:
            row["reason"] = "目标没有可用数据"
        elif len(vals) < MIN_GAMES:
            row["reason"] = "同口径游戏不足"
        else:
            below = sum(y < x - 1e-12 for y in vals)
            tied = sum(abs(y - x) <= 1e-12 for y in vals)
            row.update(
                percentile=rounded(100 * (below + 0.5 * tied) / len(vals)),
                below=below,
                tied=tied,
                median=percentile(vals, 0.5),
                iqr=[percentile(vals, q) for q in (0.25, 0.75)],
                reference_digest=digest(sorted(p["checksum"] for p in cohort)),
            )
        metrics[k] = row
    ranked = sum(v["percentile"] is not None for v in metrics.values())
    reason = (
        f"有 {ranked} 项可比。分位表示这批游戏里的相对位置，高低不代表品质。"
        if ranked
        else f"提供了 {len(records)} 份记录，匹配到 {len(peers)} 款独立游戏。每项至少需要 {MIN_GAMES} 款有同口径记录的游戏。"
    )
    return dict(
        status="available" if ranked else "insufficient",
        minimum=MIN_GAMES,
        provided=len(records),
        eligible=len(peers),
        excluded=dict(excluded),
        metrics=metrics,
        reason=reason,
    )
