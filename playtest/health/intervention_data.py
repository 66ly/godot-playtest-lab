"""Reduce matching native runs to paired, replayable observations."""

from collections import Counter
from pathlib import Path

from .. import policy
from ..audit import inspect_steps
from ..common import clean_id, digest, load
from ..controls import arms, compact_outcome, intervention, paired
from ..engine import COMPLETED, NATURAL, check_run, event_values, run_path
from ..experience.estimate import MIN_FLIPS
from ..metrics import competition
from ..pairs import load_case, need, sources
from ..stats import equal, estimate, mean

# All columns are in display units, including the operands of a contrast.
COLUMNS = {
    "success": ("通关率", "pp"),
    "progress": ("通关进度", "pp"),
    "decisions": ("每局输入", "次"),
    "choices": ("每次决策的有效选项", "种"),
    "agency": ("存在近似选择的决策占比", "pp"),
    "loss": ("每局累计损失", "点"),
    "unwarned": ("受击且预警不足的操作占比", "pp"),
    "planning": ("前瞻带来的胜率增益", "pp"),
}
MAIN = [key for key in COLUMNS if key != "planning"]


def _observation(run, config):
    steps = run["steps"]
    moves = [s for s in steps if s["action"]["kind"] in ("play", "pass", "tool")]
    forecasts = []
    if config["log"] == "full":
        for step in moves:
            opts = step["actions"]
            if any(a.get("reference") is None or a.get("effect") in (None, "") for a in opts):
                forecasts = []
                break
            forecasts.append(competition(opts, config["thresholds"]))
    feedback = [s["feedback"] for s in moves]
    losses = [max(0, s["loss"]) for s in feedback if s.get("loss") is not None]
    hits = [
        100 * int(s["attack"] > 0 and s["attack"] > s.get("warned", 0))
        for s in feedback
        if s.get("attack") is not None and (s["attack"] <= 0 or s.get("warned") is not None)
    ]
    progress = run["initial"].get("fraction")
    for step in steps:
        if step["feedback"].get("progress") is not None:
            progress = step["feedback"]["progress"]
    need(progress == run["progress"], "inconsistent progress")
    return dict(
        success=100 * int(run["status"] == "win") if run["status"] in NATURAL else None,
        progress=100 * progress if progress is not None else None,
        decisions=len(steps),
        choices=mean(x["choices"] for x in forecasts),
        agency=mean(100 * (1 - x["dominant"]) for x in forecasts),
        loss=sum(losses) if losses and len(losses) == len(moves) else None,
        unwarned=mean(hits) if len(hits) == len(moves) else None,
    )


def _divergence(a, b):
    # Step checksums include experiment-specific event IDs. Compare the
    # event values, never their IDs, to detect actual treatment exposure.
    for x, y in zip(a["steps"], b["steps"]):
        if x["view"] != y["view"] or x["option_hash"] != y["option_hash"]:
            return x["n"], "menu"
        if x["action"]["id"] != y["action"]["id"] or x["decision"]["lag_ms"] != y["decision"]["lag_ms"]:
            return x["n"], "input"
        if event_values(x["feedback"]) != event_values(y["feedback"]):
            return x["n"], "feedback"
    return None, None


def _contrast(row, key, a, b):
    row["a_" + key] = a
    row["b_" + key] = b
    row[key] = b - a if a is not None and b is not None else None


def _identity(player):
    return dict(
        player_id=player["id"],
        ability=player["ability"],
        taste=player["taste"],
        replica=player["replica"],
    )


def _lane(folder, m, p):
    mem, carry = policy.blank(), ""
    gap = False
    for i in range(1, m["epochs"] + 1):
        log = run_path(folder, p["id"], i)
        need(log.resolve() == log, "unsafe log path")
        if not log.is_file():
            gap = True
            yield None
            continue
        r = load(log)
        need(not gap and check_run(r, m, p, i, mem, carry), "invalid run or trajectory gap " + str(log))
        inspect_steps(r, m["config"]["log"] == "full")
        mem, carry = r["memory_out"], r["end_carry"]
        yield r


def pairs(folders, manifests):
    """Preserve all planned rows, including truncations, faults and omissions."""
    m, n = manifests
    rows = []
    for player in m["players"]:
        games = [_lane(d, z, player) for d, z in zip(folders, manifests)]
        for epoch, (a, b) in enumerate(zip(*games), 1):
            row = _identity(player)
            row["epoch"] = epoch
            row["seed"] = m["assignments"][player["replica"]]["seeds"][epoch - 1]
            for arm, game in (("a", a), ("b", b)):
                row[arm] = game["id"] if game else None
                row[arm + "_status"] = game["status"] if game else "missing"
                row[arm + "_signature"] = game["signature"] if game else None
            rows.append(row)
            if any(not r or r["status"] not in COMPLETED for r in (a, b)):
                row["exclusion"] = row["a_status"] + "/" + row["b_status"]
                continue
            same = all(a[k] == b[k] for k in ("initial", "memory_in", "start_carry"))
            need(epoch > 1 or same, "different initial state, memory or carry")
            row["equal_start"] = same
            row["first_difference"], row["field"] = _divergence(a, b)
            left, right = _observation(a, m["config"]), _observation(b, n["config"])
            for key in MAIN:
                _contrast(row, key, left[key], right[key])
    for arm, folder in zip(("a", "b"), folders):
        present = len(list(folder.glob("runs/*/*.json.gz")))
        need(sum(r[arm] is not None for r in rows) == present, "extra or duplicate run logs")
    return rows


def planning_names(folders):
    """Choose by coverage, then epoch and stable name. Never select by outcome."""
    available = []
    for folder in folders:
        choices = {}
        for f in sorted(folder.glob("controls/*/plan.json")):
            need(f.resolve() == f, "unsafe planning folder")
            spec = load(f)
            if {"deep", "shallow"}.issubset(spec["cases"]) and (f.parent / "summary.json").is_file():
                key = (spec["epoch"], tuple(sorted(spec["players"])))
                choices.setdefault(key, clean_id(f.parent.name))
        available.append(choices)
    options = set(available[0]) & set(available[1])
    if options:
        key = min(options, key=lambda v: (-len(v[1]), -v[0], v[1]))
        return [items[key] for items in available]
    return []


def _controls(folder, name, fresh=False):
    base, m, meta, contrasts, files = sources(folder, "controls", name)
    plan = load(base / "plan.json")
    tag = "fresh_planning" if fresh else "planning"
    prefix = "fresh_" if fresh else ""
    expected = arms(tag)
    need(
        all(digest(plan["cases"].get(k)) == digest(v) for k, v in expected.items())
        and plan["policy_version"] == m["code_hash"],
        "planning conditions changed",
    )
    epoch = meta["epoch"]
    need(1 <= epoch <= m["epochs"], "planning epoch out of range")
    selected = set(plan["players"])
    people = {p["id"]: p for p in m["players"] if p["id"] in selected}
    need(len(plan["players"]) == len(people), "invalid planning roster")
    observed = {}
    for row in files.values():
        case = row["case"]
        if case not in expected:
            continue
        pid = clean_id(row["player_id"])
        p = people[pid]
        relative = Path("controls") / name / "runs" / pid / (case + ".json.gz")
        need(
            row["log"] == str(relative) and (folder / relative).resolve() == folder / relative,
            "unexpected control path",
        )
        native = load_case(folder, row)
        inspect_steps(native, m["config"]["log"] == "full")
        ref = load(run_path(folder, pid, epoch))
        first = load(run_path(folder, pid, 1)) if fresh and epoch != 1 else ref
        args = intervention(expected[case], ref, first, p, m["assignments"][p["replica"]], epoch)
        need(
            ref["status"] in COMPLETED
            and native["epoch"] == epoch + 1
            and native["scenario"] == m["scenario"]
            and native["profile"] == args["p"]
            and native["start_carry"] == args["carry"]
            and native["memory_in"] == args["memory"]
            and native["start_memory"] == policy.brief(args["memory"])
            and all(native[k] == args[k] for k in ("game_seed", "policy_seed", "arm"))
            and compact_outcome(native, case, relative) == row,
            "planning checkpoint changed",
        )
        observed[pid, case[len(prefix) :]] = row
    matched = {
        p["player_id"]: p for p in paired(observed.values(), prefix + "deep", prefix + "shallow")
    }
    need(
        set(matched) == {r["player_id"] for r in contrasts if r["contrast"] == tag},
        "planning pair counts do not match",
    )
    return epoch, people, observed, matched


def planning_pairs(folders, names, fresh=False):
    if not names:
        return []
    left, right = [_controls(folder, name, fresh) for folder, name in zip(folders, names)]
    need(left[:2] == right[:2], "different planning cohorts")
    rows = []
    for pid, player in left[1].items():
        row = _identity(player)
        rows.append(row)
        for name, side in (("a", left), ("b", right)):
            for case in ("deep", "shallow"):
                arm = side[2].get((pid, case), {})
                row[name + "_" + case + "_status"] = arm.get("status", "missing")
                row[name + "_" + case + "_signature"] = arm.get("signed")
        if any(side[3].get(pid, {}).get("success") is None for side in [left, right]):
            row["exclusion"] = "未取得四条完整胜负记录"
            continue
        a, b = left[2][pid, "deep"], right[2][pid, "deep"]
        need(all(a[k] == b[k] for k in ("game_seed", "policy_seed")), "planning seed mismatch")
        row.update(
            seed=a["game_seed"],
            equal_start=all(a[k] == b[k] for k in ("initial", "memory", "carry")),
            a_tested=left[3][pid]["tested"],
            b_tested=right[3][pid]["tested"],
            a_deep=a["log"],
            b_deep=b["log"],
            a_shallow=left[2][pid, "shallow"]["log"],
            b_shallow=right[2][pid, "shallow"]["log"],
        )
        if fresh:
            need(row["equal_start"], "fresh planning requires matched reset states")
        _contrast(row, "planning", 100 * left[3][pid]["success"], 100 * right[3][pid]["success"])
    return rows


def effect(rows, key, config):
    """Use exactly the same paired subset for A, B and the difference."""
    sample = [r for r in rows if r.get(key) is not None]
    if key == "planning" and not all(any(r[f"{k}_tested"] for r in sample) for k in ("a", "b")):
        sample = []
    fit = estimate(sample, key, config["stats_seed"], max(6, config["thresholds"]["interval_clusters"]))
    directions = Counter("up" if r[key] > 0 else "down" if r[key] < 0 else "tie" for r in sample)
    result = {
        "name": COLUMNS[key][0],
        "unit": COLUMNS[key][1],
        "value": fit["estimate"],
        "a": equal(sample, "a_" + key),
        "b": equal(sample, "b_" + key),
        "interval95": fit["interval95"],
        "n": len(sample),
        "planned": len(rows),
        "people": fit["people"],
        "blocks": fit["blocks"],
        "up": directions["up"],
        "down": directions["down"],
        "tie": directions["tie"],
        "basis": "两组均有记录的同人同种子配对，先逐人平均，再对能力和偏好组合等权。差值为 B 减 A。",
        "limitation": fit.get("reason", ""),
        "proof": None,
    }
    if key in ("success", "planning") and sample and directions["up"] + directions["down"] < MIN_FLIPS:
        result["low_information"] = True
        result["limitation"] = f"结果有差异的配对不足 {MIN_FLIPS} 对，只作描述。"
    if key == "planning":
        result["basis"] = "同人同新地图，分别计算有前瞻减无前瞻的胜率差，再计算 B 减 A。包含平局。"
        result["a_tested"] = sum(r.get("a_tested", 0) for r in rows)
        result["b_tested"] = sum(r.get("b_tested", 0) for r in rows)
        if not sample:
            result["limitation"] = "缺少同一批人的完整前瞻对照，或至少一方没有执行前瞻。"
    elif not sample:
        result["limitation"] = {
            "choices": "需要两侧都保留完整选项及其等价后果和参考收益。",
            "agency": "需要两侧都保留完整选项及其等价后果和参考收益。",
            "unwarned": "缺少两侧可比较的来袭与预告记录。",
            "success": "缺少两侧都有自然胜负的记录。",
        }.get(key, "两侧都需要可比较的有效记录。")
    if sample and len(sample) != len(rows):
        result["limitation"] = f"只有 {len(sample)}/{len(rows)} 对可比，缺失可能与结果有关。"
    return result
