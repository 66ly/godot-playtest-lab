"""Measurements on logged observations. Deliberately no policy, game or Q import."""

import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .common import finite
from .engine import COMPLETED, NATURAL
from .stats import gain, group, mean, ratio, share, slope


@dataclass
class History:
    rules: set = field(default_factory=set)
    success: set = field(default_factory=set)
    causes: set = field(default_factory=set)
    successful_methods: set = field(default_factory=set)
    patterns: set = field(default_factory=set)
    state: dict = field(default_factory=dict)
    last: dict = field(default_factory=dict)
    lost: dict = field(default_factory=dict)


def competition(options, t):
    """Equivalent outcomes have one vote regardless of how many buttons get there."""
    best_by_effect = {}
    for a in options:
        ref = a.get("reference")
        if not finite(ref) or a.get("effect") in (None, ""):
            continue
        key = a["effect"]
        best_by_effect[key] = max(ref, best_by_effect.get(key, -math.inf))
    ranked = sorted(best_by_effect.values(), reverse=True)
    if not ranked:
        return None
    peaks = [
        math.exp((r - ranked[0]) / t["temperature"])
        for r in ranked
        if ranked[0] - r <= t["competitive"]
    ]
    p = [x / sum(peaks) for x in peaks]
    return dict(
        choices=math.exp(-sum(q * math.log(q) for q in p if q > 0)),
        count=len(ranked),
        dominant=int(len(p) == 1),
        margin=ranked[0] - ranked[1] if len(ranked) > 1 else None,
        best=ranked[0],
    )


def signature(a, y, v):
    # Prefer semantic outcome classes over coordinates, names, or skins.
    hp = v.get("hp")
    danger = "low" if hp is not None and hp <= v.get("cap", 0) * 0.4 else "ok"
    return "|".join(
        (
            a["method"],
            danger,
            "urgent" if v.get("threat", 0) > 0 else "calm",
            "hit" if (y.get("impact") or 0) > 0 else "miss",
            "loss" if (y.get("loss") or 0) > 0 else "safe",
            "+".join(sorted(set(y.get("rules", [])))),
        )
    )


def semantic_rules(a, y):
    return (
        {"method/" + a["method"]}
        | {"rule/" + r for r in y.get("rules", [])}
        | {"pair/" + a["method"] + "/" + r for r in y.get("rules", [])}
    )


def facts(step, t):
    a = step["action"]
    view = step["view"]
    y = step["feedback"]
    d = step["decision"]
    opts = step["actions"]
    eligible = a["kind"] in ("play", "tool", "pass")
    active = a["kind"] == "play"
    expected = d["expected"]
    loss = y.get("loss")
    hit = y.get("impact")
    forced = y.get("forced")
    loss_error = loss - expected["loss"] if finite(expected.get("loss")) and finite(loss) else None
    surprise = hit - expected["hit"] if finite(expected.get("hit")) and finite(hit) else None
    compete = competition(opts, t) if eligible else None
    fee = y.get("fee")
    comparable = [b for b in opts if finite(b.get("loss"))]
    alternative = [b for b in comparable if b["id"] != a["id"]]
    avoid = None
    if finite(loss) and loss > 0 and finite(a.get("loss")) and comparable:
        avoid = int(any(b["loss"] < a["loss"] for b in alternative))
    cost = None
    if fee and fee > 0 and "cost_audit" in step:
        settled = step["cost_audit"]["amounts"]
        if settled.get(a["id"]) != fee:
            raise ValueError("receipt and recorded cost disagree")
        cost = int(
            any(
                b["id"] != a["id"] and b["kind"] == a["kind"] and settled.get(b["id"]) == 0
                for b in opts
            )
        )
    warning = None
    if (y.get("attack") or 0) > 0 and finite(y.get("warned")):
        warning = int(y["warned"] >= y["attack"])
    hit_miss = None
    if d["intended"] != a["id"] and finite(a.get("reference")):
        other = next((b.get("reference") for b in opts if b["id"] == d["intended"]), None)
        if finite(other):
            hit_miss = max(0, other - a["reference"])
    return dict(
        n=step["n"],
        phase=view["phase"],
        scene=view["scene"],
        turn=view["turn"],
        stage=view["stage"],
        eligible=eligible,
        active=active,
        method=a["method"],
        build=a["kind"] == "build",
        burst=(hit if active else None),
        loss=loss if eligible else None,
        impact=hit if eligible else None,
        stop=y.get("stage_result", ""),
        goal=y.get("progress"),
        targets=y.get("targets") if active else None,
        surprise=surprise,
        loss_error=loss_error,
        unexpected=int(loss_error > 0) if finite(loss_error) else None,
        avoid=avoid,
        hazard=warning,
        self_cost=cost,
        fee=fee if eligible else None,
        slip_cost=hit_miss,
        wait=int(forced) if forced is not None and eligible else None,
        choices=compete["choices"] if compete else None,
        dominant=compete["dominant"] if compete else None,
        margin=compete["margin"] if compete else None,
        context=signature(a, y, view) if active else None,
        method_count=len({item["method"] for item in opts if item["kind"] == "play"})
        if eligible
        else None,
        alternatives=max(0, len({b["effect"] for b in opts}) - 1),
        looked=d["looked"],
        slip=int(d["intended"] != a["id"]),
        memory=d["memory"],
        rules=y.get("rules", []),
        semantic=sorted(semantic_rules(a, y)) if active else [],
        setup=None,
        action=a["id"],
        title=a["title"],
        origin=step["origin"],
        type=a["kind"],
        stage_kind=view.get("encounter_kind") or None,
        district=view.get("district"),
        game_ticks=y.get("game_ticks"),
        lag_ms=d["lag_ms"],
    )


def add_sequence(history, run, facts):
    """Each experiment lane owns a fresh history. Failed measurements never teach it."""
    fresh_count = 0
    seq = []
    pairs = []
    matched = []
    repeated = []
    previous = None
    max_hit = None
    for i, f in enumerate(facts):
        if not f["active"]:
            continue
        s = run["steps"][i]
        m = f["method"]
        fresh = set(f["semantic"]) - history.rules
        history.rules.update(fresh)
        f["fresh"] = sorted(fresh)
        fresh_count += len(fresh)
        if f["burst"] is not None:
            if max_hit is None or f["burst"] > max_hit["burst"]:
                max_hit = f
            if m in history.successful_methods:
                repeated.append(int(f["burst"] > 0))
            if f["burst"] > 0:
                history.successful_methods.add(m)
        context = f["context"]
        seq.append(context)
        scene = (f["stage"], f["scene"])
        if previous and scene == previous[0]:
            pair = previous[1] + " → " + context
            pairs.append(pair)
            f["pattern"] = pair
            if previous[2]:
                matched_now = int(s["action"].get("item", s["action"]["method"]) == previous[2])
                matched.append(matched_now)
                previous[3]["setup"] = matched_now
        plan = s["decision"].get("plan", {})
        previous = (scene, context, plan.get("next"), f)
    seen_before = mean(int(pair in history.patterns) for pair in pairs)
    history.patterns.update(pairs)
    return dict(
        novelty=ratio(fresh_count, len(seq)),
        fresh=fresh_count,
        repeat=share(pairs),
        pair_count=len(pairs),
        familiar=seen_before,
        pattern_counts=dict(Counter(pairs)),
        setup=mean(matched),
        plans=len(matched),
        plans_met=sum(matched),
        reproduce=mean(repeated),
        reproductions=len(repeated),
        reproduced=sum(repeated),
        burst=max_hit["burst"] if max_hit else None,
        burst_step=max_hit["n"] if max_hit else None,
    )


def split_stages(facts):
    stages = []
    current = None
    for s in facts:
        if not s["eligible"]:
            continue
        key = (s["stage"], s["scene"])
        if current is None or current["key"] != key or current["stop"]:
            current = dict(
                key=key,
                scene=s["scene"],
                stage=s["stage"],
                district=s["district"],
                kind=s["stage_kind"],
                start=s["n"],
                end=s["n"],
                turns=[],
                steps=0,
                active=0,
                hurt=False,
                stop="",
                impact=0,
                loss=0,
                forced=0,
                decision_methods=[],
                options=[],
                novel=0,
                hit=False,
            )
            stages.append(current)
        current["steps"] += 1
        current["active"] += int(s["active"])
        current["end"] = s["n"]
        if s["turn"] not in current["turns"]:
            current["turns"].append(s["turn"])
        if (s["loss"] or 0) > 0:
            current["hurt"] = True
            current["loss"] += s["loss"]
        current["stop"] = s["stop"]
        current["impact"] += s["impact"] or 0
        current["forced"] += s["wait"] or 0
        if s["active"]:
            current["decision_methods"].append(s["method"])
        if s["choices"] is not None:
            current["options"].append(s["choices"])
        current["novel"] += len(s.get("fresh", []))
    for st in stages:
        st.pop("key")
        st.pop("hit")
        st["turns"] = len(st["turns"])
        st["choices"] = mean(st.pop("options"))
        st["opening"] = next(iter(st.pop("decision_methods")), None)
        st["success"] = int(st["stop"] == "win") if st["stop"] in NATURAL else None
    return stages


def point(r, f):
    if f is None:
        return None
    return dict(
        run=r["id"],
        epoch=r["epoch"],
        **{
            k: f.get(k)
            for k in [
                "n",
                "phase",
                "scene",
                "turn",
                "stage",
                "title",
                "origin",
                "loss",
                "impact",
                "method",
                "choices",
                "hazard",
                "self_cost",
                "avoid",
            ]
        },
    )


def metrics(run, t, history=None):
    ok = run["status"] in COMPLETED
    if not ok or history is None:
        history = History()
    p = run["profile"]
    initial = run["initial"]
    fs = [facts(s, t) for s in run["steps"]]
    summary = dict(
        run=run["id"],
        player_id=p["id"],
        replica=p["replica"],
        ability=p["ability"],
        taste=p["taste"],
        epoch=run["epoch"],
        game_seed=run["game_seed"],
        scenario=run["scenario"]["id"],
        role=initial.get("role", p["hero"]),
        tier=initial.get("sector"),
        limit=initial.get("stage_limit"),
        status=run["status"],
        valid=ok,
        progress=run["progress"] if ok else None,
        success=int(run["status"] == "win") if run["status"] in NATURAL else None,
        decisions=len(fs),
        inputs=sum(f["eligible"] for f in fs),
        plays=sum(f["active"] for f in fs),
        memory_in=run["start_memory"]["version"],
        memory_out=run["end_memory"]["version"],
        learned=run["end_memory"]["learned"],
        elapsed_ms=run["elapsed_ms"],
        signature=run["signature"],
        lag_ms=sum(f["lag_ms"] for f in fs),
        game_ticks=sum(f["game_ticks"] or 0 for f in fs),
        phases=sorted({s["phase"] for s in fs}),
        scenes=sorted({s["scene"] for s in fs}),
        events=sum(len(s["feedback"]["events"]) for s in run["steps"]),
        unlock_in=initial.get("progress"),
        unlock_out=run["final_meta"],
        error=(run.get("error") or {}).get("reason"),
        last_step=len(fs) or None,
        cause=run["steps"][-1]["feedback"].get("cause", "") if fs else "",
        first_decision=next((f["n"] for f in fs if f["alternatives"]), None),
        first_action=next((f["n"] for f in fs if f["active"]), None),
    )
    summary.update(add_sequence(history, run, fs))
    contexts = defaultdict(set)
    for f in fs:
        if "pattern" in f:
            contexts[f["pattern"]].add(f["scene"])
    summary["pattern_scenes"] = {k: sorted(v) for k, v in contexts.items()}
    summary["stages"] = stages = split_stages(fs)
    summary["stage_count"] = len(stages)
    summary["turns"] = sum(st["turns"] for st in stages) if stages else None
    summary["max_stage"] = max((f["stage"] for f in fs), default=None)
    summary["max_district"] = max(
        (f["district"] for f in fs if f["district"] is not None), default=None
    )
    summary["slips"] = sum(f["slip"] for f in fs)
    summary["memory_uses"] = sum(f["memory"] != 0 for f in fs)
    summary["first_memory"] = next((f["n"] for f in fs if f["memory"]), None)
    summary["causal_events"] = sum(
        len(s["feedback"]["events"]) for s, f in zip(run["steps"], fs) if f["active"]
    )
    for k in (
        "choices",
        "dominant",
        "margin",
        "surprise",
        "loss_error",
        "unexpected",
        "avoid",
        "hazard",
        "self_cost",
        "wait",
        "slip_cost",
        "targets",
        "method_count",
    ):
        raw = [f[k] for f in fs if finite(f[k])]
        summary[k] = mean(raw)
        summary["n_" + k] = len(raw)
        summary["sum_" + k] = sum(raw) if raw else None
    summary["reaction_steps"] = sum(bool(f["rules"]) for f in fs if f["active"])
    summary["reaction_rate"] = ratio(summary["reaction_steps"], summary["plays"])
    summary["rule_counts"] = dict(Counter(u for f in fs if f["active"] for u in set(f["rules"])))
    summary["voluntary_pass"] = sum(f["type"] == "pass" and f["wait"] == 0 for f in fs)
    summary["fee_paid"] = sum(f["fee"] or 0 for f in fs)
    summary["damage_taken"] = sum(max(0, f["loss"] or 0) for f in fs)
    summary["impact"] = sum(f["impact"] or 0 for f in fs)
    summary["loss_unwarned"] = sum(f["hazard"] == 0 for f in fs)
    summary["hurt_stages"] = sum(st["hurt"] and st["stop"] in NATURAL for st in stages)
    summary["recovered"] = sum(st["hurt"] and st["stop"] == "win" for st in stages)
    summary["recovery"] = ratio(summary["recovered"], summary["hurt_stages"])
    summary["builds"] = [s["method"] for s in fs if s["build"]]
    summary["build"] = share(summary["builds"])
    summary["methods"] = dict(Counter(f["method"] for f in fs if f["active"]))
    summary["opening"] = next((f["method"] for f in fs if f["active"]), None)
    summary["top_method"] = max(summary["methods"], key=summary["methods"].get, default=None)
    summary["transitions"] = dict(
        Counter(a["phase"] + "→" + b["phase"] for a, b in zip(fs, fs[1:]) if a["phase"] != b["phase"])
    )
    summary["ending"] = fs[-1]["scene"] if fs else None
    summary["recurrence"] = None
    summary["retry_cost"] = None
    summary["retried"] = None
    summary["fee_step"] = next((s["n"] for s in reversed(fs) if s["self_cost"] == 1), None)
    summary["avoidable_step"] = next((s["n"] for s in reversed(fs) if s["avoid"] == 1), None)
    summary["hazard_step"] = next((s["n"] for s in reversed(fs) if s["hazard"] == 0), None)
    summary["repeat_step"] = next(
        (f["n"] for f in fs if summary["pattern_counts"].get(f.get("pattern"), 0) > 1), None
    )
    summary["fault_step"] = (run.get("error") or {}).get("at")
    if history.lost and history.lost["epoch"] + 1 == run["epoch"]:
        q = history.lost
        first = next(
            (
                f["n"]
                for f in fs
                if f["stage"] == q["stage"] and f["scene"] == q["scene"] and f["eligible"]
            ),
            None,
        )
        summary.update(retried=int(first is not None), retry_cost=first - 1 if first else None)
    history.lost = {}
    if run["status"] == "loss" and fs:
        if summary["cause"]:
            if history.causes:
                summary["recurrence"] = int(summary["cause"] in history.causes)
            history.causes.add(summary["cause"])
        history.lost = {"stage": fs[-1]["stage"], "scene": fs[-1]["scene"], "epoch": run["epoch"]}
    for key, where in [
        ("first", summary["first_action"]),
        ("peak", summary["burst_step"]),
        ("end", len(fs)),
        ("fee", summary["fee_step"]),
        ("avoid", summary["avoidable_step"]),
        ("warn", summary["hazard_step"]),
        ("repeat", summary["repeat_step"]),
    ]:
        summary[key + "_point"] = point(run, fs[where - 1]) if where else None
    return summary, fs


def person_metrics(rows):
    """Descriptive trajectory only. Task mix may change as the account progresses."""
    good = [r for r in rows if r["valid"]]
    attempts = [r for r in good if r["inputs"] and r["progress"] is not None and r["plays"]]
    result = dict(
        episodes=len(rows),
        complete=len(good),
        finished=sum(r["success"] is not None for r in good),
        won=sum(r["success"] == 1 for r in good),
        failed=sum(r["success"] == 0 for r in good),
        faults=len(rows) - len(good),
        steps=sum(r["decisions"] for r in rows),
    )
    for name in (
        "progress",
        "success",
        "novelty",
        "repeat",
        "choices",
        "dominant",
        "avoid",
        "surprise",
        "unexpected",
        "hazard",
        "self_cost",
        "setup",
        "margin",
        "recovery",
        "wait",
        "burst",
        "recurrence",
        "retry_cost",
        "reproduce",
        "reaction_rate",
        "familiar",
        "slip_cost",
        "turns",
        "inputs",
        "build",
    ):
        result[name] = mean(r[name] for r in good)
    result["gain"] = gain(r["progress"] for r in attempts)
    value = slope((r["epoch"], r["progress"]) for r in attempts)
    result["slope"] = value * 100 if value is not None else None
    result["build"] = share(m for r in good for m in r["builds"])
    patterns = Counter()
    for r in good:
        patterns.update(r["pattern_counts"])
    result["pooled_repeat"] = ratio(max(patterns.values(), default=0), sum(patterns.values()))
    result["top_pattern"] = patterns.most_common(1)[0][0] if patterns else None
    result["first_win"] = next((r["epoch"] for r in good if r["success"] == 1), None)
    result["max_tier"] = max((r["tier"] for r in good if r["tier"] is not None), default=None)
    result["first_clear"] = {
        str(i): next((r["epoch"] for r in good if r["tier"] == i and r["success"] == 1), None)
        for i in sorted({r["tier"] for r in good if r["tier"] is not None})
    }
    result["same_tier_gain"] = {
        str(tier): gain(r["progress"] for r in xs)
        for tier, xs in group(attempts, lambda r: r["tier"]).items()
    }
    window = attempts[:10]
    result["gain10"] = gain(r["progress"] for r in window) if len(window) == 10 else None
    result["slope10"] = (
        slope((r["epoch"], 100 * r["progress"]) for r in window) if len(window) == 10 else None
    )
    return result
