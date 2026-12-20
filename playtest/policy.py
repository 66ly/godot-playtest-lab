"""Only player-visible data enters this module. No imports from game or diagnostic modules."""

import math

from .common import clamp, digest, stream

DIM = ["布局", "协同", "爆发", "探索", "积累", "简明"]


def blank():
    return dict(version=0, rules={}, habits={}, failed={}, notes=[], recent=[], age=0)


def brief(m):
    return dict(
        version=m["version"],
        learned=len(m["rules"]),
        patterns=len(m["habits"]),
        notes=m["notes"][-3:],
        hash=digest(m)[:16],
    )


def context(obs):
    return (
        f"{obs['phase']}/"
        + ("urgent" if obs.get("threat", 0) > 0 else "calm")
        + ("/low" if obs.get("hp", 1) < max(1, obs.get("cap", 1)) * 0.45 else "")
    )


def cue(obs, act):
    return context(obs) + "/" + act["method"]


def choose(profile, memory, view, choices, random_key, number, plan_fn=None, arm="agent"):
    """A private random stream per decision avoids RNG drift from evaluating another branch."""
    if not choices:
        raise ValueError("no perceived input")
    by_id = {a["id"]: a for a in choices}
    if len(choices) != len(by_id):
        raise ValueError("nonunique action id")
    p = profile["params"].copy()
    w = profile["weights"]
    traits = profile["traits"]
    curiosity = traits["curiosity"]
    risk = (1.5 - traits["risk"]) * profile.get("risk_scale", 1.0)
    if arm == "search":
        p.update(attention=128, notice=1, plan=30, width=20, error=0, temp=0.035)
    if arm in ("greedy", "random"):
        p.update(attention=len(choices), notice=1, plan=0, error=0)
    base = (random_key, number)
    rng = stream(*base, "look")
    # Candidate salience is a public cue, not the value of a future state.
    visible = []
    for a in choices:
        expr = sum(i * j for i, j in zip(w, a["feat"]))
        stale = memory["rules"].get("try:" + a["method"], 0)
        rank = (
            a["sal"]
            + 0.24 * expr
            + curiosity * 0.17 / (1 + stale)
            + rng.random() * (1.45 - 0.35 * traits["familiar"])
        )
        visible.append((rank, a))
    if arm in ("greedy", "random"):
        visible.sort(key=lambda x: x[1]["id"])
    else:
        visible.sort(key=lambda x: -x[0])
    attended = [a for _, a in visible[: p["attention"]]]
    anticipated = {}
    if p["plan"] and plan_fn and view.get("can_plan", False):
        candidates = [a["id"] for a in attended[: p["plan"]] if a["kind"] == "play"]
        if candidates:
            anticipated = plan_fn(candidates, p["width"])
    info = {}
    candidates = []
    for a in attended:
        ident = a["id"]
        # Same random draw for this action in paired arms with the same candidate set.
        rr = stream(*base, "notice", ident)
        knowledge = memory["habits"].get(cue(view, a), {})
        warnings = memory["failed"].get(context(view), 0)
        seen = rr.random() < clamp(
            p["notice"] + min(0.16, warnings * 0.05) + 0.03 * (traits["familiar"] - 0.5)
        )
        scale = risk if seen else risk * 0.18
        loss = a.get("loss")
        expected = loss if seen or loss is None else 0
        hit = a.get("hit")
        desire = [x * y for x, y in zip(w, a["feat"])]
        interest = max(range(len(desire)), key=desire.__getitem__)
        plan = anticipated.get(ident, {})
        future = float(plan.get("value", 0)) * (0.57 + 0.32 * w[0])
        note = knowledge.get("value", 0)
        novelty = curiosity / (1 + memory["rules"].get("try:" + a["method"], 0))
        repeats = sum(t == a["method"] for t in memory["recent"][-4:])
        penalty = repeats * (0.11 + 0.16 * curiosity) if a["kind"] == "play" else 0.72 * repeats
        if view.get("repeat", 0) == 0:
            penalty = 0
        riskcost = a["risk"] * scale
        if expected and expected >= view.get("hp", math.inf):
            riskcost += 10
        weighted = sum(desire) * 0.66
        total = a["base"] + weighted + future + note + 0.45 * novelty - riskcost - a["cost"] - penalty
        if arm == "random":
            total = 0.0
        if arm == "greedy":
            total = a["hit"] if "hit" in a else a["base"] - a["cost"]
        detail = {
            "base": round(a["base"], 3),
            "preference": round(weighted, 3),
            "focus": DIM[interest],
            "risk": round(riskcost, 3),
            "memory": round(note, 3),
            "novel": round(0.45 * novelty, 3),
            "repeat": round(penalty, 3),
            "future": round(future, 3),
        }
        r = {
            "id": ident,
            "q": round(total, 5),
            "expected": {"hit": hit, "loss": expected},
            "looked": seen,
            "why": detail,
            "plan": plan,
        }
        info[ident] = r
        candidates.append(r)
    best = max(a["q"] for a in candidates)
    weights = [math.exp((a["q"] - best) / max(0.001, p["temp"])) for a in candidates]
    if arm == "greedy":
        chosen = max(candidates, key=lambda a: a["q"])
        weights = [float(a is chosen) for a in candidates]
    norm = sum(weights)
    for a, value in zip(candidates, weights):
        a["p"] = round(value / norm, 9)
    if arm != "greedy":
        chosen = stream(*base, "choose").choices(candidates, weights=weights)[0]
    err = stream(*base, "slip")
    actual = chosen
    if len(candidates) > 1 and err.random() < p["error"]:
        actual = err.choice([a for a in candidates if a["id"] != chosen["id"]])
    delay = round(
        p["delay"] * (1 + 0.10 * math.log2(len(candidates))) * stream(*base, "time").uniform(0.88, 1.12)
    )
    why = actual["why"]
    text = {
        "random": "均匀随机合法动作",
        "greedy": "只比即刻目标量，同值按观察顺序",
        "search": "扩大可见候选并比较后手",
    }.get(arm, "")
    if not text:
        text = f"比较 {len(candidates)} 项，偏向{why['focus']}。预期推进 {why['base']:+.2f}，风险扣 {why['risk']:.2f}"
        if why["future"]:
            text += f"，后手 {why['future']:+.2f}"
        if why["memory"]:
            text += f"，经验 {why['memory']:+.2f}"
    if chosen != actual:
        text += "，执行偏差"
    return dict(
        chosen=actual["id"],
        intended=chosen["id"],
        reason=text,
        arm=arm,
        lag_ms=delay,
        attention=len(candidates),
        expected=actual["expected"],
        looked=actual["looked"],
        plan=actual["plan"],
        memory=why["memory"],
        scores=candidates,
    )


def observe(memory, profile, view, choice, decision, feedback):
    """Learning uses feedback that the controlling player could have seen, never evaluator labels."""
    p = profile["params"]
    key = cue(view, choice)
    counts = memory["rules"]
    rules = ["try:" + choice["method"]] + list(feedback.get("rules", []))
    fresh = [r for r in rules if r not in counts]
    for r in rules:
        counts[r] = counts.get(r, 0) + 1
    rec = memory["habits"].get(key, {"value": 0.0, "n": 0})
    loss = feedback.get("loss") or 0
    exp = decision["expected"]
    predicted = exp.get("hit")
    difference = 0 if predicted is None else feedback.get("impact", 0) - predicted
    surprise = max(0, loss - (exp.get("loss") or 0))
    success = feedback.get("stage_result") == "win"
    failure = feedback.get("status") == "loss"
    # Learn generalizable action patterns in broad resource/threat contexts. No seed or coordinate keys.
    effect = clamp(
        0.18 * difference
        + 0.16 * min(4, feedback.get("impact", 0))
        - 0.38 * max(0, loss)
        - 0.5 * surprise
        + 0.17 * len(feedback.get("rules", []))
        + 0.45 * success
        - 0.75 * failure,
        -1.7,
        1.1,
    )
    if choice["kind"] not in ("play", "pass", "tool"):
        effect = 0.12 if success else 0.0
    old = rec["value"]
    new = round((1 - p["rate"]) * old + p["rate"] * effect, 5)
    memory["age"] += 1
    memory["habits"][key] = dict(value=new, n=rec["n"] + 1, at=memory["age"])
    if failure or surprise:
        h = context(view)
        memory["failed"][h] = memory["failed"].get(h, 0) + 1
        memory["notes"] = (
            memory["notes"]
            + [
                {
                    "hypothesis": "复核损失预告",
                    "context": h,
                    "method": choice["method"],
                    "observed": loss,
                    "episode": memory["version"] + 1,
                }
            ]
        )[-6:]
    memory["recent"] = (memory["recent"] + [choice["method"]])[-5:]
    while len(memory["habits"]) > p["capacity"]:
        cold = min(memory["habits"], key=lambda k: (memory["habits"][k]["at"], k))
        del memory["habits"][cold]
    return {"key": key, "before": old, "after": new, "fresh": fresh}


def finish(memory, p):
    for a in memory["habits"].values():
        a["value"] = round(a["value"] * p["params"]["forget"], 5)
    memory["failed"] = {
        k: round(v * p["params"]["forget"], 4) for k, v in memory["failed"].items() if v > 0.07
    }
    memory["recent"] = []
    memory["version"] += 1


def repeat_probability(traits, episode):
    # Counterfactual appetite for another attempt. Never fitted to retention.
    return clamp(
        0.24
        + 0.54 * traits["patience"]
        + 0.12 * traits["curiosity"]
        + 0.13 * float(episode["status"] == "win")
        - 0.05 * episode["epoch"]
        - 0.07 * episode["unexpected_steps"],
        0.02,
        0.96,
    )
