"""Turn independent histories into countable observations. Never score policy utility."""

from collections import Counter
from statistics import median

from ..common import clean_id, digest, dump, finite, load
from ..metrics import competition
from ..stats import mean, ratio

BASIS = {
    "mode": "streak",
    "event": None,
    "stage": "阶段",
    "streak_goal": None,
    "first": None,
    "last": None,
    "kind": None,
    "activity": "操作",
    "run": "局",
    "region": "区域",
    "last_scene": None,
    "cause_labels": {},
}


def rules_for(adapter, manifest):
    settings = dict(BASIS)
    hook = getattr(adapter, "experience_rules", None)
    if hook:
        custom = hook(manifest)
        if set(custom) - set(BASIS):
            raise ValueError("Unknown experience rule")
        settings.update(custom)
    if settings["mode"] not in ("streak", "multi", "multi_rule", "off"):
        raise ValueError("Unsupported payoff definition")
    if settings["event"] and settings["mode"] not in ("multi", "multi_rule"):
        raise ValueError("An event requires action-level payoff observations")
    if (settings["first"] is None) != (settings["last"] is None) or (
        settings["first"] is not None and settings["first"] == settings["last"]
    ):
        raise ValueError("Growth needs two distinct comparison regions")
    return settings


def timeline(epochs):
    # One baseline and five-run windows. No window with zero width.
    if epochs <= 5:
        return [(i, i) for i in range(1, epochs + 1)]
    return [(1, 1)] + [
        (max(2, n), min(n + 4, epochs)) for n in range(1, epochs + 1, 5) if max(2, n) <= epochs
    ]


def locate(row, step=None):
    n = step or row.get("first_action") or row.get("first_decision") or row.get("last_step")
    return [row["epoch"], n] if n else None


def _bursts(run, stages, rules):
    """Count at most once per eligible stage, even with many qualifying events."""
    found = []
    steps = run["steps"]
    for stage in stages:
        best = chain = 0
        witness = None
        amount = 0
        complete = True
        actions = 0
        for step in steps[stage["start"] - 1 : stage["end"]]:
            if step["action"]["kind"] != "play":
                continue
            actions += 1
            feedback = step["feedback"]
            hit, targets = feedback.get("impact"), feedback.get("targets")
            require_rule = rules["mode"] == "multi_rule"
            if not finite(hit) or not finite(targets) or (require_rule and "rules" not in feedback):
                complete = False
                continue
            amount += hit
            if hit <= 0 or (require_rule and not feedback.get("rules")):
                continue
            if targets > best:
                best, witness = targets, step["n"]
            if rules["event"] and any(
                x.get("event", {}).get("type") == rules["event"] for x in feedback.get("events", [])
            ):
                chain = max(chain, targets)
        if actions != stage["active"]:
            raise ValueError("Stage action count changed")
        found.append([best, chain, witness, amount] if complete and actions else None)
    return found


def strict_choices(run, thresholds):
    """Change just the tolerance. Keep the same decisions and equivalent outcomes."""
    strict = dict(thresholds, competitive=thresholds["competitive"] / 2)
    choices = eligible = 0
    for step in run["steps"]:
        if step["action"]["kind"] not in ("play", "tool", "pass"):
            continue
        result = competition(step["actions"], strict)
        if result:
            eligible += 1
            choices += 1 - result["dominant"]
    return [choices, eligible]


def action_data(path, player, episodes, rules, refresh, thresholds):
    bursts = rules["mode"] in ("multi", "multi_rule")
    if not path or not (thresholds or bursts):
        return {}, {}
    pid = clean_id(player["id"])
    source = path / "analysis/players" / (pid + ".json.gz")
    target = path / "analysis/score-cache" / (pid + ".json.gz")
    key = digest(["events-2", load(source)["stamp"], rules["mode"], rules["event"], thresholds])
    if target.is_file() and not refresh:
        cache = load(target)
        if cache.get("key") == key and digest(cache["rows"]) == cache.get("checksum"):
            return cache["rows"]
    multi, strict = {}, {}
    for row in episodes:
        if not bursts and not row["n_dominant"]:
            continue
        run = load(path / "runs" / pid / f"{row['epoch']:04}.json.gz")
        if run["id"] != row["run"] or row["signature"] != run["signature"]:
            raise ValueError("Experience log mismatch")
        if bursts:
            multi[row["run"]] = _bursts(run, row["stages"], rules)
        if thresholds and row["n_dominant"]:
            pair = strict_choices(run, thresholds)
            if pair[1] != row["n_dominant"] or pair[0] > pair[1] - row["sum_dominant"]:
                raise ValueError("Decision set changed during sensitivity check")
            strict[row["run"]] = pair
    rows = [multi, strict]
    dump(target, {"key": key, "rows": rows, "checksum": digest(rows)})
    return rows


def _streak(row):
    length = best = known = 0
    witness = None
    for stage in row["stages"]:
        outcome = stage.get("success")
        if outcome is not None:
            known += 1
        length = length + 1 if outcome == 1 else 0
        if length > best:
            best = length
            witness = stage["end"]
    return (best, witness) if known >= 2 else (None, None)


def stage_facts(row, rules, cached, profile):
    proof = profile["proof"]
    marks = profile["multi"]
    if rules["mode"] == "streak":
        length, point = _streak(row)
        if length is not None:
            marks[3] += 1
            for i in range(3):
                marks[i] += int(length >= i + 1)
            stages = row["stages"]
            adjacent = any(
                a.get("success") == b.get("success") == 1 and a["end"] + 1 == b["end"]
                for a, b in zip(stages, stages[1:])
            )
            profile["adjacent"] += int(adjacent)
            proof.setdefault("payoff" if length >= 2 else "plain", locate(row, point))
    regions = {rules["first"]: [0, 0], rules["last"]: [0, 0]}
    steps = {}
    for j, stage in enumerate(row["stages"]):
        record = cached[row["run"]][j] if row["run"] in cached else None
        if record is not None:
            best, linked, index, amount = record
            marks[3] += 1
            for i in range(3):
                marks[i] += int(best >= i + 1)
            marks[4] += int(linked >= 2)
            proof.setdefault("payoff" if best >= 2 else "plain", locate(row, index or stage["start"]))
        if rules["first"] is None or rules["last"] is None:
            continue
        if rules["kind"] is not None and stage.get("kind") != rules["kind"]:
            continue
        district = stage.get("district")
        if district not in regions or not stage["active"]:
            continue
        if rules["mode"] in ("multi", "multi_rule") and record is None:
            continue
        regions[district][0] += record[3] if record is not None else stage["impact"]
        regions[district][1] += stage["active"]
        steps.setdefault(district, stage["start"])
    if len(steps) == 2:
        early, late = [ratio(*regions[k]) for k in (rules["first"], rules["last"])]
        proof.setdefault("early", locate(row, steps[rules["first"]]))
        proof.setdefault("late", locate(row, steps[rules["last"]]))
        profile["growth"].append([early, late])


def player_facts(path, person, rows, matched, rules, windows, refresh=False, thresholds=None):
    pid = person["id"]
    good = sorted([r for r in rows if r["valid"]], key=lambda r: r["epoch"])
    profile = {
        "id": pid,
        "ability": person["ability"],
        "taste": person["taste"],
        "block": person["replica"],
        "episodes": len(good),
        "excluded": len(rows) - len(good),
        "stages": sum(r["stage_count"] for r in good),
        "active": sum(r["plays"] for r in good),
        "proof": {},
        "growth": [],
        "multi": [0, 0, 0, 0, 0],
        "adjacent": 0 if rules["mode"] == "streak" else None,
        "returns": [],
        "repeat_causes": {},
        "pairs": {k: x.get(pid, []) for k, x in matched.items()},
    }
    proof = profile["proof"]
    cached, strict = action_data(path, person, good, rules, refresh, thresholds)
    profile["strict_agency"] = mean(ratio(*pair) for pair in strict.values())
    profile["strict_hits"] = sum(pair[0] for pair in strict.values())
    known_causes = set()
    last = rules["last_scene"]
    point = None
    seen_end = False
    history = False
    complete = 0
    previous = None
    retries, repeat = [0, 0], [0, 0]
    agency = [0, 0]
    raw_agency = []
    calls = Counter()
    challenges = [0, 0]
    details = []
    reached = False
    paid = [0, 0]
    for row in good:
        if row["plays"]:
            proof.setdefault("first", locate(row))
        eligible = row["n_dominant"]
        if eligible and row["dominant"] is not None:
            raw_agency.append(1 - row["dominant"])
            agency[0] += eligible - row["sum_dominant"]
            agency[1] += eligible
            proof.setdefault("agency", locate(row, row.get("first_decision")))
        if row.get("n_self_cost"):
            paid[0] += row["sum_self_cost"]
            paid[1] += row["n_self_cost"]
        stage_facts(row, rules, cached, profile)
        for stage in row["stages"]:
            if stage.get("opening"):
                calls[stage["opening"]] += 1
        if (
            previous
            and previous["status"] == "loss"
            and row["epoch"] == previous["epoch"] + 1
            and row["tier"] == previous["tier"]
            and row["limit"] == previous["limit"]
            and row["success"] is not None
            and row["max_stage"] is not None
            and previous["max_stage"] is not None
        ):
            retries[1] += 1
            retries[0] += int(row["status"] == "loss" and row["max_stage"] <= previous["max_stage"])
        previous = row
        # A failure signature includes the scene even when the adapter emits only a skill.
        if row["success"] is not None:
            challenges[0] += int(row["success"] == 0)
            challenges[1] += 1
            proof.setdefault(row["status"], locate(row, row["last_step"]))
        if row["status"] == "loss" and row.get("cause") and row["stages"]:
            scene = row["stages"][-1]["scene"]
            cause = str(row["cause"])
            key = (scene, cause)
            if known_causes:
                repeat[1] += 1
                if key in known_causes:
                    repeat[0] += 1
                    proof.setdefault("friction", locate(row, row["last_step"]))
                    name = cause if cause.startswith(str(scene) + "/") else str(scene) + "/" + cause
                    freq = profile["repeat_causes"]
                    freq[name] = freq.get(name, 0) + 1
            known_causes.add(key)
        if last is not None:
            for s in row["stages"]:
                if s["scene"] == last:
                    if point is not None and not profile["returns"]:
                        profile["returns"].append(complete - point)
                        proof["return_visit"] = locate(row, s["start"])
                    if not seen_end and s["stop"] == "loss":
                        point = complete + 1
                        proof["last_loss"] = locate(row, s["end"])
                    seen_end = True
                    if s["stop"] == "win":
                        reached = True
                complete += 1
        seen = history and row["epoch"] > 1 and row["plays"] > 0
        if seen:
            proof["new" if row["fresh"] else "known"] = locate(row)
        history = history or row["plays"] > 0
        details.append((row["epoch"], row["success"], row["fresh"] if seen else None, row["choices"]))
    profile["milestone"] = reached if last is not None else None
    profile["opener"] = list(calls.most_common(1)[0]) + [sum(calls.values())] if calls else None
    profile["quick_retry"] = retries
    profile["cost"] = paid
    profile["choices"] = mean(d[3] for d in details)
    profile["windows"] = []
    for start, end in windows:
        part = [d for d in details if start <= d[0] <= end]
        fresh = [d[2] for d in part if d[2] is not None]
        profile["windows"].append(
            {
                "start": start,
                "end": end,
                "new": sum(v > 0 for v in fresh),
                "eligible": len(fresh),
                "distinct": sum(fresh),
                "loss": sum(d[1] == 0 for d in part),
                "finished": sum(d[1] is not None for d in part),
                "runs": len(part),
            }
        )
    v = profile["multi"]
    discovery = [sum(w[k] for w in profile["windows"]) for k in ("new", "eligible")]
    profile["counts"] = {
        "payoff": [v[1], v[3]],
        "agency": agency,
        "discovery": discovery,
        "challenge": challenges,
        "friction": repeat,
    }
    profile["rates"] = {k: ratio(*values) for k, values in profile["counts"].items()}
    profile["rates"]["agency"] = mean(raw_agency)
    return profile


def supplemental(players, windows):
    matched = [v for p in players for v in p["growth"]]
    costs = [v for p in players for v in p["returns"]]
    counts = Counter()
    for p in players:
        counts.update(p["repeat_causes"])
    return {
        "choices": mean(p["choices"] for p in players),
        "windows": [
            {
                "start": start,
                "end": end,
                **{
                    k: sum(p["windows"][i][k] for p in players)
                    for k in ("new", "eligible", "distinct", "loss", "finished", "runs")
                },
            }
            for i, (start, end) in enumerate(windows)
        ],
        "growth": {
            "runs": len(matched),
            "people": sum(bool(p["growth"]) for p in players),
            "higher": sum(a < b for a, b in matched),
            "early": mean(a for a, _ in matched),
            "late": mean(b for _, b in matched),
        },
        "milestone": sum(bool(p["milestone"]) for p in players),
        "returning": len(costs),
        "return_median": median(costs) if costs else None,
        "hotspot": list(counts.most_common(1)[0]) if counts else None,
        "retry": [sum(p["quick_retry"][i] for p in players) for i in (0, 1)],
        "cost": [sum(p["cost"][i] for p in players) for i in (0, 1)],
        "payoff_rates": [
            mean(ratio(p["multi"][i], p["multi"][3]) for p in players) for i in (0, 1, 2, 4)
        ],
        "chain": sum(p["multi"][4] for p in players),
        "adjacent": mean(
            ratio(p["adjacent"], p["multi"][3]) for p in players if p["adjacent"] is not None
        ),
        "adjacent_hits": sum(p["adjacent"] or 0 for p in players),
        "strict_agency": mean(p["strict_agency"] for p in players),
        "strict_hits": sum(p["strict_hits"] for p in players),
    }
