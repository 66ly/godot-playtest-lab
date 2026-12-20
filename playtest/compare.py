"""One-factor A/B and two-order, anonymous local evidence review."""

import csv
from collections import Counter

from . import ROOT
from .common import as_path, atomic, digest, dump, load, stream, writer
from .engine import COMPLETED, NATURAL, integrity, plan_hash, run_path
from .stats import estimate, group, write_csv


def changes(a, b, prefix=""):
    if a == b:
        return []
    if not isinstance(a, dict) or not isinstance(b, dict):
        return [(prefix, a, b)]
    result = []
    for k in sorted(set(a) | set(b)):
        result.extend(changes(a.get(k), b.get(k), prefix + "." + k if prefix else k))
    return result


def matching(a, b):
    if a["plan_hash"] != plan_hash(a) or b["plan_hash"] != plan_hash(b):
        raise ValueError("experiment plan changed")
    for key in (
        "players",
        "epochs",
        "assignments",
        "code_hash",
        "protocol",
        "arm",
        "preset",
        "metrics_hash",
    ):
        if a[key] != b[key]:
            raise ValueError("not a matched design: " + key)
    for k in ("adapter", "engine_version"):
        if a["source"][k] != b["source"][k]:
            raise ValueError("different runtime or adapter")
    check = (
        "step_cap",
        "wall_seconds",
        "max_repeats",
        "softlock",
        "freeze",
        "forced",
        "master",
        "thresholds",
    )
    for key in check:
        if a["config"][key] != b["config"][key]:
            raise ValueError("different budget or measurement definition")
    diff = changes(a["config"], b["config"])
    allowed = [x for x in diff if x[0] not in ("workers", "log", "query", "version")]
    if a["source"]["source_hash"] != b["source"]["source_hash"]:
        allowed.append(("source_version", a["source"]["source_hash"], b["source"]["source_hash"]))
    if len(allowed) > 1:
        raise ValueError("change only one factor: " + str([x[0] for x in allowed]))
    return allowed[0] if allowed else ("replication", None, None)


def indicators(r):
    s = r["status"]
    return dict(
        status=s,
        success=int(s == "win") if s in NATURAL else None,
        progress=r["progress"] if s in COMPLETED else None,
        decisions=len(r["steps"]),
        unexpected=r["unexpected_steps"],
        cost=sum(t["feedback"].get("fee") or 0 for t in r["steps"]),
    )


def anonymize(r):
    # Strip run labels, filenames, internal node IDs and version identifiers.
    seq = r["steps"]
    sample = seq[:2] + seq[max(2, len(seq) - 2) :]
    clip = [
        dict(
            step=s["n"],
            action=s["action"]["title"],
            expected=s["decision"]["expected"],
            delta={k: s["feedback"].get(k) for k in ("impact", "loss", "progress", "stage_result")},
        )
        for s in sample
    ]
    return dict(outcome=indicators(r), sample=clip)


def panels(cases, key):
    order = []
    lookup = {}
    for idx, (token, a, b) in enumerate(cases):
        first = bool(stream(key, "position", idx).getrandbits(1))
        for page, swap in enumerate((first, not first)):
            uid = digest([token, page, key])[:18]
            left, right = (b, a) if swap else (a, b)
            order.append(dict(panel=uid, left=left, right=right))
            lookup[uid] = dict(case=token, left_is="b" if swap else "a")
    stream(key, "mix").shuffle(order)
    return order, lookup


def judge(rows, key):
    accepted = {}
    votes = {}
    for r in rows:
        pid = r["panel"]
        if pid not in key:
            raise ValueError("unregistered review panel")
        chosen = r["choice"]
        if not chosen:
            continue
        if chosen not in ("left", "right", "tie", "neither"):
            raise ValueError("unknown comparison label")
        if pid in votes:
            raise ValueError("duplicate review")
        if chosen in ("left", "right"):
            left = key[pid]["left_is"]
            chosen = left if chosen == "left" else ("a" if left == "b" else "b")
        votes[pid] = chosen
    for case, pids in group(key, lambda k: key[k]["case"]).items():
        choices = [votes.get(p) for p in pids]
        if len(choices) != 2 or None in choices:
            accepted[case] = "missing"
        else:
            accepted[case] = choices[0] if choices[0] == choices[1] else "order_conflict"
    return dict(counts=dict(Counter(accepted.values())), cases=accepted)


def compare(a):
    A, B = exp_path_local(a.a), exp_path_local(a.b)
    m, n = load(A / "manifest.json"), load(B / "manifest.json")
    factor = matching(m, n)
    rel = m["id"] + "-vs-" + n["id"]
    target = as_path(a.out) if a.out else ROOT / "comparisons" / rel
    if any(target.is_relative_to(as_path(x["source"]["project"])) for x in (m, n)):
        raise ValueError("write outside game")
    target.mkdir(parents=True, exist_ok=True)
    with writer(target):
        trial = target / "summary.json"
        signature = digest([m["plan_hash"], n["plan_hash"]])
        if trial.exists() and load(trial)["signature"] != signature:
            raise ValueError("choose a new output folder")
        if not trial.exists() and any(x.name != ".writer.lock" for x in target.iterdir()):
            raise ValueError("output not empty")
        cases = []
        facts = []
        excluded = []
        origins = {}
        post_changes = 0
        for p in m["players"]:
            pid = p["id"]
            for i in range(1, m["epochs"] + 1):
                files = [run_path(x, pid, i) for x in (A, B)]
                if not all(f.is_file() for f in files):
                    excluded.append(dict(player_id=pid, epoch=i, why="missing"))
                    continue
                x, y = map(load, files)
                if not all(map(integrity, (x, y))):
                    raise ValueError("damaged log")
                if any(
                    x[k] != y[k]
                    for k in ("player_id", "profile", "epoch", "game_seed", "policy_seed", "arm")
                ):
                    raise ValueError("assignment changed")
                if any(x[k] != y[k] for k in ("memory_in", "start_carry")):
                    if i == 1:
                        raise ValueError("unmatched initial progress or memory")
                    post_changes += 1
                if x["status"] not in COMPLETED or y["status"] not in COMPLETED:
                    excluded.append(dict(player_id=pid, epoch=i, why=x["status"] + "/" + y["status"]))
                    continue
                u, v = indicators(x), indicators(y)
                data = dict(
                    player_id=pid,
                    epoch=i,
                    replica=p["replica"],
                    ability=p["ability"],
                    taste=p["taste"],
                    seed=x["game_seed"],
                    a=x["id"],
                    b=y["id"],
                    status_a=x["status"],
                    status_b=y["status"],
                )
                for k in ("success", "progress", "decisions", "cost", "unexpected"):
                    data["a_" + k] = u[k]
                    data["b_" + k] = v[k]
                    data[k] = v[k] - u[k] if v[k] is not None and u[k] is not None else None
                facts.append(data)
                if i == 1:
                    token = digest([x["signature"], y["signature"]])[:16]
                    origins[token] = [x["id"], y["id"]]
                    cases.append((token, anonymize(x), anonymize(y)))
        if not facts:
            raise ValueError("no usable matching runs")
        key = m["config"]["stats_seed"]
        panels_list, legend = panels(cases, key)
        review = target / "review.csv"
        if not review.exists():
            write_csv(
                review, [dict(panel=r["panel"], choice="") for r in panels_list], ["panel", "choice"]
            )
        if a.reviews:
            with as_path(a.reviews).open(encoding="utf-8-sig", newline="") as f:
                reviews = judge(csv.DictReader(f), legend)
        else:
            reviews = judge([], legend)
        write_csv(target / "paired.csv", facts)
        dump(target / "panels.json", panels_list)
        dump(target / "private-keys.json", dict(legend=legend, origins=origins))
        effects = {
            k: estimate(facts, k, key, m["config"]["thresholds"]["interval_clusters"])
            for k in (
                "a_success",
                "b_success",
                "success",
                "progress",
                "decisions",
                "cost",
                "unexpected",
            )
        }
        result = dict(
            a=m["id"],
            b=n["id"],
            factor=factor,
            signature=signature,
            matched=len(facts),
            excluded=len(excluded),
            post_start_different=post_changes,
            interval="按身份号配对整条序列重采样，模拟不确定性，B 减 A。第二局起可含由实验条件引起的记忆和存档差异。",
            effects=effects,
            review_counts=reviews["counts"],
            planned=m["plan"],
        )
        dump(trial, result)
        dump(target / "exceptions.json", excluded)
        dump(target / "review_status.json", reviews)
        lines = [
            "# 配对实验 " + rel,
            "",
            f"变动项 `{factor[0]}`。A 为 `{factor[1]}`，B 为 `{factor[2]}`。",
            f"共 {len(facts)} 个有效配对， {len(excluded)} 个未配对或异常。{post_changes} 局的开局记忆或继承进度已因前序选择分化。",
            result["interval"],
            "",
            "|指标|估计|95% 区间|身份|种子块|",
            "|---|---:|---:|---:|---:|",
        ]
        for k, ef in effects.items():
            ci = ef["interval95"]
            span = f"[{ci[0]:.4f}, {ci[1]:.4f}]" if ci else "N/A"
            point = f"{ef['estimate']:.4f}" if ef["estimate"] is not None else "N/A"
            lines.append(f"|{k}|{point}|{span}|{ef['people']}|{ef['blocks']}|")
        lines += [
            "",
            "方向按 B 减 A，a_success 与 b_success 为两组绝对达成率。",
            "",
            "离线盲评只打开 panels.json 与 review.csv。首局同一对证据会以两种顺序出现，选 left、right、tie 或 neither。未填写即未评。双顺序冲突单列。保留结果供开发者核验，不自动改动任何版本。",
            "",
            str(reviews["counts"]),
        ]
        atomic(target / "README.md", "\n".join(lines) + "\n")
        return dict(folder=str(target), **result)


def exp_path_local(key):
    from .common import exp_path

    return exp_path(key)
