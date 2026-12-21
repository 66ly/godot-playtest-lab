"""Additional precommitted maps for paired memory and look-ahead checks.

A round is a reset to the same saved history under a new game/decision stream.
It does not extend the target history. A player and their entire shared map
block remain one unit at inference. Original study results are never pooled.
"""

import hashlib
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import policy
from .bridge import Godot
from .common import atomic, clean_id, digest, dump, exp_path, load, now, seed, stream, writer
from .controls import arms, compact_outcome, intervention, paired
from .engine import (
    COMPLETED,
    check_run,
    integrity,
    rss,
    run_one,
    run_path,
    verify_version,
    worker_count,
)
from .present import ct, interval, pp
from .stats import estimate, group, mean, write_csv

CONTRASTS = {
    "memory": ("new_keep", "new_clear", "保留记忆减清空"),
    "planning": ("deep", "shallow", "同观察上限，有前瞻减无前瞻"),
}


def ensure(v, message):
    if not v:
        raise ValueError(str(message))


def design(m, name, n, suite, master, epoch, exclude):
    """No dependence on observed outcomes, worker count, or order of execution."""
    ensure(1 <= n <= 32 and 1 <= epoch <= m["epochs"], "rounds must be 1–32, epoch inside experiment")
    ensure(suite in ("memory", "planning", "both"), "invalid contrasts")
    ids = [k for k in CONTRASTS if suite in ("both", k)]
    specs = arms("all")
    conditions = {a: list(specs[a]) for k in ids for a in CONTRASTS[k][:2]}
    used = {s for a in m["assignments"] for s in a["seeds"] + [a["transfer"], a["replication"]]}
    ensure(
        isinstance(exclude, list) and all(type(v) is int for v in exclude),
        "exclude-seeds must be an integer array",
    )
    used.update(exclude)
    pool = [s for s in range(1100, 99000) if s not in used]
    blocks = len(m["assignments"])
    ensure(n * blocks <= len(pool), "insufficient unused seeds")
    maps = stream("extra-maps", master, name).sample(pool, n * blocks)
    matrix = []
    for j in range(n):
        matrix.append(
            [
                dict(transfer=maps[j * blocks + i], control=seed("extra-actions", master, name, j, i))
                for i in range(blocks)
            ]
        )
    return dict(
        protocol="replicate-1",
        base=m["plan_hash"],
        name=clean_id(name),
        root_seed=master,
        exclusions=sorted(set(exclude)),
        suite=suite,
        conditions=conditions,
        contrasts=ids,
        rounds=n,
        blocks=blocks,
        epoch=epoch,
        assignments=matrix,
        people=len(m["players"]),
        scheduled=len(m["players"]) * len(conditions) * n,
        bootstrap=4800,
        min_blocks=6,
        scope="独立补测。复制指定局开局存档与终局记忆，每轮使用新游戏种子和新策略流，各条件独立重置。清空组单独使用空白记忆。",
        rule="有胜负时按达成差，无胜负时只报告进度差。先配对，再合并同一身份的多轮，能力与偏好单元等权。同一编号共享的全部身份和地图整块重采样。原实验不混入。",
    )


def reference(folder, m, p, epoch):
    f = run_path(folder, p["id"], epoch)
    if not f.is_file():
        return None, "未到达指定局"
    ref = load(f)
    previous = load(run_path(folder, p["id"], epoch - 1)) if epoch > 1 else None
    if previous:
        ensure(
            integrity(previous) and previous["status"] in COMPLETED and previous["profile"] == p,
            "invalid prior history",
        )
    mem, carry = (previous["memory_out"], previous["end_carry"]) if previous else (policy.blank(), "")
    ensure(check_run(ref, m, p, epoch, mem, carry), "invalid source episode " + p["id"])
    if ref["status"] not in COMPLETED:
        return None, "指定局未自然结束"
    return ref, None


def plan_for(folder, m, settings):
    eligible = {}
    skipped = {}
    for p in m["players"]:
        ref, reason = reference(folder, m, p, settings["epoch"])
        if reason:
            skipped[p["id"]] = reason
            continue
        eligible[p["id"]] = digest([ref["signature"], ref["memory_out"], ref["start_carry"]])
    ensure(eligible, "no completed histories to copy")
    return dict(
        **settings,
        eligible=eligible,
        skipped=skipped,
        planned=len(eligible) * settings["rounds"] * len(settings["conditions"]),
    )


def compare_cases(rows, settings):
    output = []
    for k in settings["contrasts"]:
        lhs, rhs, _ = CONTRASTS[k]
        matched = paired(rows, lhs, rhs)
        if matched:
            by = {t["case"]: t for t in rows}
            z = matched[0]
            z.update(
                contrast=k, round=by[lhs]["round"], differed=by[lhs]["sequence"] != by[rhs]["sequence"]
            )
            output.append(z)
    return output


def aggregate(rows, settings, stats_seed):
    def effect(key):
        return estimate(rows, key, stats_seed, settings["min_blocks"], settings["bootstrap"])

    def one(stat):
        a = group([v for v in rows if v.get(stat) is not None], lambda v: v["player_id"])
        mixed = sum(min(u[stat] for u in g) < 0 < max(u[stat] for u in g) for g in a.values())
        return dict(
            effect=effect(stat),
            positive=sum(u[stat] > 0 for g in a.values() for u in g),
            negative=sum(u[stat] < 0 for g in a.values() for u in g),
            mixed=mixed,
            eligible_mixed=sum(len(g) >= 2 for g in a.values()),
            by_round=[
                mean(r[stat] for r in rows if r["round"] == q) for q in range(1, settings["rounds"] + 1)
            ],
        )

    return dict(
        pairs=len(rows),
        people=len({t["player_id"] for t in rows}),
        same_action_sequence=sum(not t["differed"] for t in rows),
        left=effect("left_rate"),
        right=effect("right_rate"),
        progress=one("progress"),
        success=one("success"),
    )


def render(summary):
    out = [
        "# 新种子复测 · " + summary["name"],
        "",
        summary["scope"],
        "",
        summary["rule"],
        "",
        f"计划 {ct(summary['scheduled'])} 局。实际 {ct(summary['episodes'])} 局，跳过 {ct(summary['skipped'])} 局，异常或截断 {ct(summary['faults'])} 局。",
        "",
        "原结论与复测分开解释。以下区间只描述模拟抽样，正向与负向都在同一身份出现时列为方向不一。没有对应量时显示 N/A。",
        "",
    ]
    for name, z in summary["results"].items():
        out += [
            "## " + CONTRASTS[name][2],
            "",
            f"{ct(z['people'])} 个身份，{ct(z['pairs'])} 对有效结局。相同实际操作序列 {ct(z['same_action_sequence'])} 对。",
            "",
            "| 指标 | 配对数 | 左减右（百分点） | 95% 模拟区间 | 增 / 减 | 方向不一 / 至少两对 |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for k, label in [("success", "目标达成"), ("progress", "归一进度")]:
            v = z[k]
            e = v["effect"]
            out.append(
                "| "
                + " | ".join(
                    (
                        label,
                        ct(e["observations"]),
                        pp(e["estimate"]),
                        interval(e, pp),
                        f"{v['positive']} / {v['negative']}" if e["observations"] else "N/A",
                        f"{v['mixed']} / {v['eligible_mixed']}" if v["eligible_mixed"] else "N/A",
                    )
                )
                + " |"
            )
        out += [
            "",
            "每轮配对达成差（百分点）依次为 "
            + "、".join(pp(x) for x in z["success"]["by_round"])
            + "。",
            "",
        ]
    out += [
        "[配对轨迹](paired.csv) · [逐次结果](plays.csv) · [复测方案](plan.json) · [可读数据](summary.json)",
        "",
        "每条 log 路径相对原实验根目录。在命令行把相应文件的实际路径交给 `lab.py replay --run ... --project @frozen --repredict --repeat 2`。",
    ]
    return "\n".join(out) + "\n"


def evaluate(folder, m, dst, plan, meta, workers, verify=False):
    root = digest(plan)
    epoch = plan["epoch"]
    name = plan["name"]
    saved = dst / "summary.json"
    if verify:
        ensure(saved.is_file(), "missing previous results")
    began = time.monotonic()
    lock = threading.Lock()
    stop = threading.Event()
    plays = []
    matched = []
    counts = Counter()
    players = [p for p in m["players"] if p["id"] in plan["eligible"]]
    count = worker_count(workers if workers is not None else m["config"]["workers"], len(players))
    last = [-10.0]
    state = dict(plan=root, started=now(), workers=count, planned=plan["planned"], reused=0)

    def update(force=False):
        elapsed = time.monotonic() - began
        if not force and elapsed - last[0] < 10:
            return
        last[0] = elapsed
        state.update(
            done=len(plays),
            pending=plan["planned"] - len(plays),
            elapsed_s=round(elapsed, 2),
            updated=now(),
            status=dict(counts),
            **rss(),
        )
        if not verify:
            dump(dst / "status.json", state)
        print(
            "verified" if verify else "replicate",
            name,
            str(len(plays)) + "/" + str(plan["planned"]),
            round(elapsed, 1),
            file=sys.stderr,
            flush=True,
        )

    def lane(chunk):
        g = None
        try:
            for p in chunk:
                if stop.is_set():
                    return
                pid = p["id"]
                ref, reason = reference(folder, m, p, epoch)
                ensure(
                    not reason
                    and digest([ref["signature"], ref["memory_out"], ref["start_carry"]])
                    == plan["eligible"][pid],
                    "changed source " + pid,
                )
                for j, items in enumerate(plan["assignments"], 1):
                    paired_rows = []
                    cases = [arm for key in plan["contrasts"] for arm in CONTRASTS[key][:2]]
                    stream("order", root, pid, j).shuffle(cases)
                    b = dict(items[p["replica"]], seeds=m["assignments"][p["replica"]]["seeds"])
                    for case in cases:
                        if stop.is_set():
                            return
                        fn = dst / "runs" / pid / (f"{j:02}-" + case + ".json.gz")
                        rid = "-".join((m["id"], name, pid, f"r{j:02}", case))
                        spec = plan["conditions"][case]
                        facts = intervention(spec, ref, ref, p, b, epoch)
                        exists = fn.is_file()
                        if exists:
                            r = load(fn)
                        else:
                            ensure(not verify, "missing episode " + rid)
                            if not g:
                                g = Godot(meta)
                                uses = 0
                            r = run_one(
                                g,
                                **facts,
                                c=m["config"],
                                scenario=m["scenario"],
                                epoch=epoch + 1,
                                rid=rid,
                            )
                            dump(fn, r)
                            uses += 1
                            if uses >= 64 or r["status"] not in COMPLETED:
                                g.close()
                                g = None
                        ensure(
                            r["id"] == rid
                            and r["player_id"] == pid
                            and r["epoch"] == epoch + 1
                            and r["scenario"] == m["scenario"]
                            and r["arm"] == facts["arm"]
                            and r["profile"] == facts["p"]
                            and r["game_seed"] == facts["game_seed"]
                            and r["policy_seed"] == facts["policy_seed"]
                            and r["memory_in"] == facts["memory"]
                            and r["start_carry"] == facts["carry"]
                            and r["start_memory"] == policy.brief(facts["memory"])
                            and (
                                r["status"] not in COMPLETED
                                or r["end_memory"] == policy.brief(r["memory_out"])
                            )
                            and integrity(r),
                            "invalid trial " + rid,
                        )
                        row = compact_outcome(r, case, fn.relative_to(folder))
                        row.update(
                            round=j,
                            order=len(paired_rows) + 1,
                            sequence=digest([x["action"] for x in r["steps"]]),
                            file_hash=hashlib.sha256(fn.read_bytes()).hexdigest(),
                        )
                        paired_rows.append(row)
                        with lock:
                            plays.append(row)
                            state["reused"] += int(exists)
                            counts[r["status"]] += 1
                            update()
                    with lock:
                        matched.extend(compare_cases(paired_rows, plan))
        finally:
            if g:
                g.close()

    with ThreadPoolExecutor(count) as pool:
        jobs = [pool.submit(lane, players[i::count]) for i in range(count)]
        try:
            for job in as_completed(jobs):
                job.result()
        except BaseException:
            stop.set()
            raise
    ensure(
        len(plays) == plan["planned"] and len(set(r["run"] for r in plays)) == len(plays),
        "coverage error",
    )
    ensure(sum(1 for _ in (dst / "runs").glob("*/*.json.gz")) == len(plays), "unexpected files")
    update(True)
    plays.sort(key=lambda x: (x["player_id"], x["round"], x["case"]))
    matched.sort(key=lambda x: (x["contrast"], x["player_id"], x["round"]))
    results = {
        k: aggregate(
            [r for r in matched if r["contrast"] == k], plan, seed(m["config"]["stats_seed"], name, k)
        )
        for k in plan["contrasts"]
    }
    result = dict(
        name=name,
        plan=root,
        base=plan["base"],
        registered=plan["registered"],
        scope=plan["scope"],
        rule=plan["rule"],
        episodes=len(plays),
        scheduled=plan["scheduled"],
        skipped=plan["scheduled"] - len(plays),
        rounds=plan["rounds"],
        status=dict(counts),
        faults=sum(k for status, k in counts.items() if status not in COMPLETED),
        checksums=digest([plays, matched]),
        results=results,
    )
    if verify or saved.exists():
        ensure(
            result == load(saved)
            and render(result) == (dst / "SUMMARY.md").read_text(encoding="utf-8"),
            "summary mismatch",
        )
        import tempfile

        with tempfile.TemporaryDirectory() as root:
            for key, rows in [("paired", matched), ("plays", plays)]:
                tmp = Path(root) / (key + ".csv")
                write_csv(tmp, rows)
                ensure(tmp.read_bytes() == (dst / tmp.name).read_bytes(), "changed table " + key)
    else:
        write_csv(dst / "paired.csv", matched)
        write_csv(dst / "plays.csv", plays)
        atomic(dst / "SUMMARY.md", render(result))
        dump(saved, result)
    return dict(ok=not result["faults"], verified=verify, summary=str(saved), **result)


def replicate(a):
    folder = exp_path(a.experiment)
    m = load(folder / "manifest.json")
    meta = verify_version(m, a.project or "@frozen", a.godot)
    dst = folder / "replicates" / clean_id(a.name)
    record = dst / "plan.json"
    ensure(not a.verify or record.is_file(), "no registered plan")
    ensure(
        not dst.is_symlink() and dst.resolve().is_relative_to(folder.resolve()), "invalid output folder"
    )
    dst.mkdir(parents=True, exist_ok=True)
    with writer(dst):
        if record.is_file():
            plan = load(record)
            for attr, key in [
                ("suite", "suite"),
                ("epoch", "epoch"),
                ("rounds", "rounds"),
                ("seed", "root_seed"),
            ]:
                v = getattr(a, attr)
                ensure(v is None or plan[key] == v, "different settings require a new name")
            if a.exclude_seeds:
                ensure(
                    plan["exclusions"] == sorted(set(load(a.exclude_seeds))), "different exclusion list"
                )
            settings = design(
                m,
                a.name,
                plan["rounds"],
                plan["suite"],
                plan["root_seed"],
                plan["epoch"],
                plan["exclusions"],
            )
            ensure(all(plan[k] == v for k, v in settings.items()), "changed plan")
            ensure(
                plan["planned"] == len(plan["eligible"]) * plan["rounds"] * len(plan["conditions"])
                and set(plan["eligible"]).isdisjoint(plan["skipped"])
                and set(plan["eligible"]) | set(plan["skipped"]) == {x["id"] for x in m["players"]},
                "invalid player list",
            )
        else:
            ensure(
                not any(x.name != ".writer.lock" for x in dst.iterdir()), "not an empty study folder"
            )
            cfg = design(
                m,
                a.name,
                a.rounds if a.rounds is not None else 2,
                a.suite or "memory",
                m["config"]["master"] if a.seed is None else a.seed,
                a.epoch if a.epoch is not None else m["epochs"],
                load(a.exclude_seeds) if a.exclude_seeds else [],
            )
            plan = dict(plan_for(folder, m, cfg), registered=now())
            dump(record, plan)
        if a.plan_only:
            return dict(
                ok=True,
                plan=str(record),
                hash=digest(plan),
                registered=plan["registered"],
                rounds=plan["rounds"],
                people=len(plan["eligible"]),
                scheduled=plan["scheduled"],
                planned=plan["planned"],
            )
        result = evaluate(folder, m, dst, plan, meta, a.workers, a.verify)
    if not a.verify and (folder / "analysis/overview.json").is_file():
        from .report import build

        result["experience"] = build(folder)["experience"]
    return result
