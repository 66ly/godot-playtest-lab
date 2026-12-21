"""Matched branches. Each arm independently resets from the declared baseline."""

import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy

from . import policy
from .bridge import Godot
from .common import clean_id, digest, dump, exp_path, load, now, seed, writer
from .engine import (
    COMPLETED,
    FAULTS,
    NATURAL,
    integrity,
    rss,
    run_one,
    run_path,
    verify_version,
    worker_count,
)
from .stats import dist, estimate, group, mean, write_csv

# arm = (exposure, retain learned memory, policy family, parameter substitution)
SUITES = {
    "memory": {
        "old_keep": ("seen", True, "agent", {}),
        "old_clear": ("seen", False, "agent", {}),
        "new_keep": ("new", True, "agent", {}),
        "new_clear": ("new", False, "agent", {}),
        "fixed_keep": ("fixed", True, "agent", {}),
        "fixed_clear": ("fixed", False, "agent", {}),
        "first_keep": ("first", True, "agent", {}),
        "first_clear": ("first", False, "agent", {}),
    },
    "planning": {
        "deep": ("new", True, "agent", dict(plan=12, width=8)),
        "shallow": ("new", True, "agent", dict(plan=0, width=0)),
    },
    "sensitivity": {
        "risk_high": ("new", True, "agent", dict(risk_scale=1.35)),
        "risk_low": ("new", True, "agent", dict(risk_scale=0.70)),
        "attend_16": ("new", True, "agent", dict(attention=16)),
        "attend_3": ("new", True, "agent", dict(attention=3)),
        "noticing": ("new", True, "agent", dict(notice=1.0)),
        "overlooking": ("new", True, "agent", dict(notice=0.0)),
    },
    "baselines": {key: ("new", False, key, {}) for key in ("random", "greedy", "search")},
    "replication": {
        "hold_keep": ("second", True, "agent", {}),
        "hold_clear": ("second", False, "agent", {}),
        "hold_deep": ("second", True, "agent", dict(plan=12, width=8)),
        "hold_shallow": ("second", True, "agent", dict(plan=0, width=0)),
    },
}
CONTRASTS = [
    ("fresh_planning", "fresh_deep", "fresh_shallow", "空白记忆和首局进度 · 前瞻减不前瞻"),
    ("transfer", "new_keep", "new_clear", "陌生种子 · 记忆减清空"),
    ("old", "old_keep", "old_clear", "旧图 · 记忆减清空"),
    ("fixed", "fixed_keep", "fixed_clear", "新图 · 固定首局存档，记忆减清空"),
    ("first", "first_keep", "first_clear", "原首图 · 固定首局存档，记忆减清空"),
    ("planning", "deep", "shallow", "同观察量 · 前瞻减不前瞻"),
    ("attention", "attend_16", "attend_3", "观察上限 16 减 3"),
    ("risk", "risk_high", "risk_low", "风险系数 1.35 减 0.70"),
    ("notice", "noticing", "overlooking", "高提示注意率减低注意率"),
    ("hold_transfer", "hold_keep", "hold_clear", "独立复核 · 记忆减清空"),
    ("hold_plan", "hold_deep", "hold_shallow", "独立复核 · 前瞻减不前瞻"),
    ("search", "search", "greedy", "大预算搜索减即刻贪心"),
    ("greedy", "greedy", "random", "即刻贪心减均匀随机"),
]


def arms(suite):
    # This separate experiment intentionally stays out of the historical 'all'
    # suite. Its cost and starting progress differ from the learned controls.
    if suite == "fresh_planning":
        return {
            "fresh_deep": ("fixed", False, "agent", dict(plan=12, width=8)),
            "fresh_shallow": ("fixed", False, "agent", dict(plan=0, width=0)),
        }
    return {k: v for name, d in SUITES.items() if suite in ("all", name) for k, v in d.items()}


def intervention(spec, ref, first, p, block, epoch):
    exposure, remember, arm, changes = spec
    profile = deepcopy(p)
    for k, v in changes.items():
        if k == "risk_scale":
            profile[k] = v
        else:
            profile["params"][k] = v
    original = first if exposure in ("fixed", "first") else ref
    mem = deepcopy(ref["memory_out"]) if remember else policy.blank()
    carry = original["start_carry"]
    game_seed = (
        original["game_seed"]
        if exposure in ("seen", "first")
        else block["replication"]
        if exposure == "second"
        else block["transfer"]
    )
    if exposure not in ("seen", "first") and game_seed in block["seeds"]:
        raise ValueError("contaminated holdout")
    return dict(
        p=profile,
        memory=mem,
        carry=carry,
        game_seed=game_seed,
        policy_seed=seed(
            "test", block["control"], epoch, "confirm" if exposure == "second" else "primary"
        ),
        arm=arm,
    )


def compact_outcome(branch, case, path):
    p = branch["profile"]
    ss = branch["steps"]
    initial = branch["initial"]
    good = branch["status"] in COMPLETED
    rows = [s for s in ss if s["action"]["kind"] == "play"]
    hits = [s["feedback"]["impact"] for s in rows if s["feedback"].get("impact") is not None]
    return dict(
        case=case,
        run=branch["id"],
        log=str(path),
        player_id=p["id"],
        replica=p["replica"],
        ability=p["ability"],
        taste=p["taste"],
        role=initial.get("role"),
        tier=initial.get("sector"),
        game_seed=branch["game_seed"],
        policy_seed=branch["policy_seed"],
        initial=digest(initial),
        memory=branch["start_memory"]["hash"],
        carry=digest(branch["start_carry"]),
        status=branch["status"],
        decisions=len(ss),
        actions=len(rows),
        signed=branch["signature"],
        success=int(branch["status"] == "win") if branch["status"] in NATURAL else None,
        progress=branch["progress"] if good else None,
        previewed=sum(bool(s["decision"].get("plan")) for s in rows),
        evaluated=sum(bool(c.get("plan")) for s in rows for c in s["decision"]["scores"]),
        looked=mean(s["decision"]["looked"] for s in rows),
        burst=max(hits, default=None),
        fee=sum(s["feedback"].get("fee") or 0 for s in rows),
        loss=sum(max(0, s["feedback"].get("loss") or 0) for s in rows),
        impact=mean(hits),
        unexpected=branch["unexpected_steps"],
        ending=ss[-1]["view"]["scene"] if ss else None,
    )


def paired(rows, lhs, rhs):
    pairs = []
    for pid, sample in group(rows, lambda z: z["player_id"]).items():
        data = {z["case"]: z for z in sample}
        if len(data) != len(sample):
            raise ValueError("duplicate branch for the same player")
        if lhs not in data or rhs not in data:
            continue
        a, b = data[lhs], data[rhs]
        if a["status"] not in COMPLETED or b["status"] not in COMPLETED:
            continue
        for k in (
            "initial",
            "game_seed",
            "policy_seed",
            "carry",
            "tier",
            "role",
            "player_id",
            "ability",
            "taste",
            "replica",
        ):
            if a[k] != b[k]:
                raise ValueError(f"unpaired treatment {pid}/{k}")
        result = {
            k: a[k] for k in ("player_id", "replica", "ability", "taste", "role", "tier", "game_seed")
        }
        result.update(
            left=a["log"],
            right=b["log"],
            left_rate=a["success"],
            right_rate=b["success"],
            tested=a["evaluated"] > 0,
            different=a["signed"] != b["signed"],
        )
        for k in (
            "success",
            "progress",
            "fee",
            "loss",
            "burst",
            "impact",
            "decisions",
            "unexpected",
            "looked",
            "actions",
        ):
            result[k] = a[k] - b[k] if a[k] is not None and b[k] is not None else None
        pairs.append(result)
    return pairs


def effect(rows, stats_seed, nmin, samples=1200):
    info = dict(pairs=len(rows))
    for key in ("success", "progress", "impact"):
        info[key] = estimate(rows, key, stats_seed, nmin, samples)
    info.update(
        testable=sum(r["tested"] for r in rows),
        improved=sum(r["success"] == 1 for r in rows),
        worse=sum(r["success"] == -1 for r in rows),
        same=sum(r["success"] == 0 for r in rows),
        diff_progress=dist(r["progress"] for r in rows),
        cost=mean(r["fee"] for r in rows),
        loss=mean(r["loss"] for r in rows),
        unexpected=mean(r["unexpected"] for r in rows),
        left=mean(r["left_rate"] for r in rows),
        right=mean(r["right_rate"] for r in rows),
        examples={str(i): next((r for r in rows if r["success"] == i), None) for i in (-1, 1)},
    )
    return info


def summarize(m, rows):
    stats_seed = m["config"]["stats_seed"]
    nmin = m["config"]["thresholds"]["interval_clusters"]
    grouped = group(rows, lambda z: z["case"])
    summary = dict(arms={}, contrasts={})
    for case, z in grouped.items():
        summary["arms"][case] = dict(
            n=len(z),
            status=dict(Counter(r["status"] for r in z)),
            success=estimate(z, "success", stats_seed, nmin),
            progress=estimate(z, "progress", stats_seed, nmin),
            planning_used=sum(r["evaluated"] > 0 for r in z),
            ability={
                k: mean(r["success"] for r in v) for k, v in group(z, lambda a: a["ability"]).items()
            },
        )
    all_pairs = []
    for tag, lhs, rhs, label in CONTRASTS:
        if lhs not in grouped or rhs not in grouped:
            continue
        data = paired(rows, lhs, rhs)
        summary["contrasts"][tag] = d = effect(data, stats_seed, nmin)
        d.update(label=label, a=lhs, b=rhs)
        d["splits"] = {
            k: {
                str(name): effect(s, stats_seed, nmin, 600)
                for name, s in group(data, lambda a: a[k]).items()
            }
            for k in ("role", "ability", "taste", "tier")
        }
        d["by_player"] = {
            z["player_id"]: {k: z[k] for k in ("success", "progress", "tested", "left", "right")}
            for z in data
        }
        all_pairs.extend([dict(contrast=tag, **r) for r in data])
    return summary, all_pairs


def run_controls(a):
    import sys

    path = exp_path(a.experiment)
    m = load(path / "manifest.json")
    meta = verify_version(m, a.project, a.godot)
    cases = arms(a.suite)
    players = m["players"]
    epoch = a.epoch or m["epochs"]
    if not 1 <= epoch <= m["epochs"]:
        raise ValueError("invalid control epoch")
    if a.blocks is not None:
        if a.blocks < 1 or a.blocks > len(m["assignments"]):
            raise ValueError("invalid block count")
        players = [p for p in players if p["replica"] < a.blocks]
    if a.players:
        ids = set(a.players.split(","))
        if ids - {p["id"] for p in players}:
            raise ValueError("unknown control IDs")
        players = [p for p in players if p["id"] in ids]
    if not players:
        raise ValueError("empty control group")
    count = worker_count(a.workers if a.workers is not None else m["config"]["workers"], len(players))
    dst = path / "controls" / clean_id(a.name)
    dst.mkdir(exist_ok=True, parents=True)
    registry = dict(
        experiment=m["plan_hash"],
        cases=cases,
        players=[p["id"] for p in players],
        epoch=epoch,
        policy_version=m["code_hash"],
        suite=a.suite,
        planned=len(players) * len(cases),
        formula="paired-controls-1",
        assignment=(
            "使用首局开始的存档与空白记忆。"
            if a.suite == "fresh_planning"
            else "按身份第 N 局的开局进度和终局记忆克隆。固定进度分支另取第 1 局开局。"
        ),
    )
    start = time.monotonic()
    lock = threading.Lock()
    stop = threading.Event()
    data = []
    skipped = []
    counts = Counter()
    progress = dict(
        name=a.name, planned=registry["planned"], workers=count, status=counts, started=now(), reused=0
    )
    last = [-5.0]

    def update(force=False):
        elapsed = time.monotonic() - start
        if not force and elapsed - last[0] < 8:
            return
        last[0] = elapsed
        progress.update(
            done=len(data),
            skipped=len(skipped) * len(cases),
            elapsed_s=round(elapsed, 2),
            pending=registry["planned"] - len(data) - len(skipped) * len(cases),
            updated=now(),
        )
        progress.update(rss())
        dump(dst / "status.json", progress)
        print(a.name, f"{len(data)}/{registry['planned']}", dict(counts), file=sys.stderr, flush=True)

    def batch(ids):
        g = None
        games = 0
        try:
            for p in ids:
                pid = p["id"]
                if stop.is_set():
                    return
                b = m["assignments"][p["replica"]]
                if not run_path(path, pid, epoch).exists():
                    with lock:
                        skipped.append(dict(player_id=pid, reason="没有到达对照起点"))
                    continue
                first = load(run_path(path, pid, 1))
                ref = load(run_path(path, pid, epoch))
                if (
                    not integrity(ref)
                    or not integrity(first)
                    or ref["profile"] != p
                    or ref["epoch"] != epoch
                ):
                    raise ValueError("checkpoint changed " + pid)
                if ref["status"] not in COMPLETED or first["status"] not in COMPLETED:
                    with lock:
                        skipped.append(dict(player_id=pid, reason="起点未正常完结"))
                    continue
                for case, spec in cases.items():
                    if stop.is_set():
                        return
                    facts = intervention(spec, ref, first, p, b, epoch)
                    filename = dst / "runs" / pid / (case + ".json.gz")
                    rid = "-".join([m["id"], a.name, pid, case])
                    reused = filename.exists()
                    if reused:
                        result = load(filename)
                        if (
                            not integrity(result)
                            or result["id"] != rid
                            or result["game_seed"] != facts["game_seed"]
                            or result["policy_seed"] != facts["policy_seed"]
                            or result["profile"] != facts["p"]
                            or result["memory_in"] != facts["memory"]
                            or result["start_carry"] != facts["carry"]
                        ):
                            raise ValueError("control checkpoint mismatch")
                    else:
                        if not g:
                            g = Godot(meta)
                            games = 0
                        result = run_one(
                            g, **facts, c=m["config"], scenario=m["scenario"], epoch=epoch + 1, rid=rid
                        )
                        if spec[0] in ("seen", "first"):
                            matching = ref if spec[0] == "seen" else first
                            if result["initial"] and matching["initial"] != result["initial"]:
                                raise ValueError("old-map control lost its starting state")
                        dump(filename, result)
                        games += 1
                        if result["status"] in FAULTS + ("budget_time",) or games >= 96:
                            g.close()
                            g = None
                    item = compact_outcome(result, case, filename.relative_to(path))
                    with lock:
                        data.append(item)
                        counts[item["status"]] += 1
                        progress["reused"] += int(reused)
                        update()
        finally:
            if g:
                g.close()

    with writer(dst):
        specfile = dst / "plan.json"
        if specfile.exists():
            if digest(load(specfile)) != digest(registry):
                raise ValueError("new design needs a new control name")
        else:
            dump(specfile, registry)
        with ThreadPoolExecutor(count) as pool:
            jobs = [pool.submit(batch, players[i::count]) for i in range(count)]
            try:
                for f in as_completed(jobs):
                    f.result()
            except BaseException:
                stop.set()
                raise
        data.sort(key=lambda x: (x["case"], x["player_id"]))
        update(True)
        summary, pairs = summarize(m, data)
        summary.update(
            experiment=m["id"],
            name=a.name,
            epoch=epoch,
            counts=progress,
            excluded=skipped,
            registration=digest(registry),
        )
        dump(dst / "summary.json", summary)
        write_csv(dst / "episodes.csv", data)
        write_csv(dst / "paired.csv", pairs)
        dump(dst / "episodes.json.gz", data)
    if not a.no_report:
        from .report import build

        build(path)
    return dict(
        ok=not any(counts[k] for k in FAULTS),
        location=str(dst),
        summary=progress,
        contrasts={k: v["success"] for k, v in summary["contrasts"].items()},
    )
