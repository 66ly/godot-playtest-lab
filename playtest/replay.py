"""Prefix replay, evidence queries, and paired interventions on public actions."""

import statistics
import time
from copy import deepcopy

from . import policy
from .bridge import Godot
from .common import digest, dump, load, seed, writer
from .engine import (
    COMPLETED,
    NATURAL,
    event_values,
    integrity,
    locate,
    run_one,
    verify_version,
)


def actual_step(r, n):
    steps = r["steps"]
    if not steps:
        raise ValueError("no completed input, inspect the run fault instead")
    n = len(steps) if n is None else int(n)
    if not 1 <= n <= len(steps):
        raise ValueError(f"decision must be in 1..{len(steps)}")
    return steps[n - 1]


def evidence(run, n=None, verbose=False):
    result = {
        k: run[k]
        for k in (
            "id",
            "player_id",
            "epoch",
            "game_seed",
            "policy_seed",
            "scenario",
            "arm",
            "profile",
            "initial",
            "status",
            "progress",
            "start_memory",
            "end_memory",
            "final_meta",
            "error",
            "signature",
        )
    }
    result["decisions"] = len(run["steps"])
    if not run["steps"]:
        return result
    s = actual_step(run, n)
    selected = s["decision"]["chosen"]
    if verbose:
        result["step"] = s
    else:
        result["step"] = {
            k: s[k]
            for k in ("n", "view", "action", "feedback", "update", "origin", "state", "checksum")
        }
        d = s["decision"]
        top = sorted(d["scores"], key=lambda a: -a["q"])[:5]
        result["step"]["decision"] = dict(
            d, scores=top + [a for a in d["scores"] if a["id"] == selected and a not in top]
        )
        result["step"]["available"] = len(s["actions"])
    result["score_note"] = (
        "原始 reason 中的预期推进为基础评分，实际的预览量见 decision.expected.hit。比较结果请看 feedback.impact 和 loss。"
    )
    return result


def first_diff(x, y):
    if x["initial"] != y["initial"]:
        return {"decision": 0, "field": "initial"}
    for s, t in zip(x["steps"], y["steps"]):
        if s["checksum"] == t["checksum"]:
            continue
        for k in (
            "view",
            "option_hash",
            "choice_hash",
            "action",
            "feedback",
            "state",
            "update",
            "origin",
        ):
            if s[k] != t[k]:
                return {
                    "decision": s["n"],
                    "field": k,
                    "registered": digest(s[k]),
                    "replayed": digest(t[k]),
                }
        return {"decision": s["n"], "field": "checksum"}
    if len(x["steps"]) != len(y["steps"]):
        return {"decision": 1 + min(len(x["steps"]), len(y["steps"])), "field": "length"}
    if x["signature"] != y["signature"]:
        return {"decision": len(x["steps"]), "field": "terminal or memory"}
    return None


def replay_once(g, m, r, n=None, repredict=False):
    """Replay the command stream, verifying both public and private post-state."""
    c = m["config"]
    until = len(r["steps"]) if n is None else n
    if n is not None:
        actual_step(r, n)
    g.deadline = time.monotonic() + max(15, c["wall_seconds"])
    reset = g.reset(
        r["scenario"], r["game_seed"], {"hero": r["profile"]["hero"], "carry": r["start_carry"]}
    )

    def fail(k, field, x, y):
        return dict(ok=False, decision=k, field=field, registered=digest(x), replayed=digest(y))

    if reset != r["initial"]:
        return fail(0, "initial", r["initial"], reset)
    mem = deepcopy(r["memory_in"])
    info = {}
    for s in r["steps"][:until]:
        k = s["n"]
        view = g.observe(r["player_id"])
        if view != s["view"]:
            return fail(k, "view", s["view"], view)
        actions = g.actions(view)
        if digest(actions) != s["option_hash"]:
            return fail(k, "options", s["option_hash"], digest(actions))
        choice = s["action"]
        if choice not in actions:
            return fail(k, "command", choice, actions)
        y = g.step(choice["id"], dict(lag_ms=s["decision"]["lag_ms"], step=k))
        if y != event_values(s["feedback"]):
            return fail(k, "feedback", event_values(s["feedback"]), y)
        info = g.diagnostics()
        for field in ("origin", "state"):
            if info[field] != s[field]:
                return fail(k, field, s[field], info[field])
        public = {f: y[f] for f in ("impact", "status", "stage_result", "loss", "rules") if f in y}
        learned = policy.observe(mem, r["profile"], view, choice, s["decision"], public)
        if learned != s["update"]:
            return fail(k, "update", s["update"], learned)
    result = dict(ok=True, decision=until, state=info.get("state"), scope="已执行动作前缀")
    if until == len(r["steps"]) and r["status"] in COMPLETED:
        if until and y["status"] != r["status"]:
            return fail(until, "status", r["status"], y["status"])
        if info.get("progress", {}) != r["final_meta"]:
            return fail(until, "meta", r["final_meta"], info.get("progress", {}))
        policy.finish(mem, r["profile"])
        if mem != r["memory_out"]:
            return fail(until, "memory", r["end_memory"], policy.brief(mem))
        if not c["freeze"] and info.get("carry", "") != r["end_carry"]:
            return fail(until, "progress checkpoint", r["end_carry"], info.get("carry", ""))
        result["scope"] = "全部动作、原生结算和记忆"
    if repredict:
        if any(s["decision"].get("intervention") for s in r["steps"]):
            raise ValueError("intervention episodes support action replay only")
        y = run_one(
            g,
            r["profile"],
            r["memory_in"],
            r["start_carry"],
            c,
            r["scenario"],
            r["game_seed"],
            r["policy_seed"],
            r["epoch"],
            r["id"],
            r["arm"],
        )
        diff = first_diff(r, y)
        result.update(ok=diff is None, recomputed=y["signature"], first_divergence=diff)
    return result


def alternative(s, criterion="loss", specific=None):
    chosen = s["action"]
    pool = [a for a in s["actions"] if a["id"] != chosen["id"]]
    if specific:
        return next((a for a in pool if a["id"] == specific), None)
    if criterion == "fee":
        paid = s.get("cost_audit", {}).get("amounts", {})
        if not paid:
            return None
        pool = [a for a in pool if a["kind"] == chosen["kind"] and paid.get(a["id"]) == 0]
        return min(pool, key=lambda a: (-(a.get("reference") or 0), a["id"]), default=None)
    if criterion == "different":
        pool = [a for a in pool if a["method"] != chosen["method"]]
    elif criterion in ("loss", "fee"):
        if chosen.get(criterion) is None:
            return None
        pool = [a for a in pool if a.get(criterion) is not None and a[criterion] < chosen[criterion]]
        if criterion == "fee":
            pool = [a for a in pool if a["kind"] == chosen["kind"]]
    elif criterion == "reference":
        pool = [a for a in pool if a.get("reference") is not None]
    if not pool:
        return None
    return min(
        pool,
        key=lambda a: (
            a.get(criterion, 0) if criterion in ("fee", "loss") else 0,
            -a.get("reference", 0),
            a.get("loss", 0),
            a["id"],
        ),
    )


def do_branch(path, m, r, n, meta, criterion="loss", specific=None, repeats=4):
    """Both arms force one action, share reaction time and future policy draws.

    The anchor input is intentionally forced even in the keep arm. This matches
    execution awareness in the two continuations. The realized game RNG remains
    native. Different actions can consume different numbers of random draws.
    """
    s = actual_step(r, n)
    alt = alternative(s, criterion, specific)
    if not alt:
        return dict(ok=False, reason="当前预算内未找到符合要求的公开备选", run=r["id"], decision=n)
    matched = s["action"]
    token = digest([r["signature"], n, alt["id"], repeats])[:16]
    output = path / "branches" / token
    output.mkdir(parents=True, exist_ok=True)
    with writer(output):
        if (output / "result.json").is_file():
            return load(output / "result.json")
        c = dict(m["config"], log="full")
        pairs = []
        with Godot(meta) as g:
            proof = replay_once(g, m, r, n)
            if not proof["ok"]:
                return proof
            for i in range(repeats):
                policy_seed = (
                    r["policy_seed"] if i == 0 else seed("branch", c["stats_seed"], r["id"], n, i)
                )
                pair = dict(replica=i + 1, policy_seed=policy_seed)
                for arm, candidate in [("keep", matched), ("change", alt)]:
                    rid = f"{r['id']}-D{n}-{token}-{i}-{arm}"
                    f = output / f"{arm}-{i}.json.gz"
                    if f.exists():
                        branch = load(f)
                        if not integrity(branch) or branch["id"] != rid:
                            raise ValueError("branch has changed")
                    else:
                        branch = run_one(
                            g,
                            r["profile"],
                            r["memory_in"],
                            r["start_carry"],
                            c,
                            r["scenario"],
                            r["game_seed"],
                            policy_seed,
                            r["epoch"],
                            rid,
                            r["arm"],
                            prefix=r["steps"][: n - 1],
                            override=candidate["id"],
                        )
                        dump(f, branch)
                    if len(branch["steps"]) < n:
                        raise ValueError(f"branch stopped early: {branch.get('error')}")
                    at = branch["steps"][n - 1]
                    if at["view"] != s["view"] or at["option_hash"] != s["option_hash"]:
                        raise ValueError("intervention before diverging state")
                    if (
                        arm == "keep"
                        and i == 0
                        and (
                            at["state"] != s["state"]
                            or event_values(at["feedback"]) != event_values(s["feedback"])
                        )
                    ):
                        raise ValueError("unmodified decision did not reproduce")
                    fb = at["feedback"]
                    pair[arm] = dict(
                        status=branch["status"],
                        progress=branch["progress"],
                        impact=fb.get("impact"),
                        fee=fb.get("fee"),
                        loss=fb.get("loss"),
                        lag=at["decision"]["lag_ms"],
                        state=at["state"],
                        steps=len(branch["steps"]),
                        log=str(f.relative_to(path)),
                    )
                if pair["keep"]["lag"] != pair["change"]["lag"]:
                    raise ValueError("unmatched timing")
                pairs.append(pair)
        valid = [p for p in pairs if all(p[k]["status"] in NATURAL for k in ("keep", "change"))]

        def delta(key):
            values = [
                p["change"][key] - p["keep"][key]
                for p in valid
                if all(p[k][key] is not None for k in ("keep", "change"))
            ]
            return statistics.mean(values) if values else None

        rescues = sum(p["change"]["status"] == "win" and p["keep"]["status"] == "loss" for p in valid)
        reversals = sum(p["change"]["status"] == "loss" and p["keep"]["status"] == "win" for p in valid)
        result = dict(
            ok=True,
            token=token,
            run=r["id"],
            player=r["player_id"],
            epoch=r["epoch"],
            scene=s["view"]["scene"],
            decision=n,
            criterion=criterion,
            before=matched["title"],
            after=alt["title"],
            action=alt["id"],
            visible_to_policy=any(alt["id"] == q["id"] for q in s["decision"]["scores"]),
            pairs=pairs,
            valid=len(valid),
            rescued=rescues,
            reversed=reversals,
            proof=proof,
            delta={k: delta(k) for k in ["loss", "impact", "progress", "fee"]},
            interpretation="同一游戏种子，首对沿用原策略流，随后更换策略随机流。两侧都强制选中这一步。只能检验策略延续敏感性，不能排除环境随机性。",
        )
        dump(output / "result.json", result)
        return result


def handle(a):
    path, f = locate(a.run, a.experiment)
    m = load(path / "manifest.json")
    r = load(f)
    if not integrity(r):
        raise ValueError("episode checksum mismatch")
    from .capture import extension

    plugin = extension(m)
    if plugin and hasattr(plugin, "sidecar"):
        info = plugin.sidecar(path, m, r["player_id"])
        if info:
            plugin.annotate(r, info)
    if a.cmd == "evidence":
        out = evidence(r, a.decision, a.all)
        if r["steps"] and actual_step(r, a.decision).get("cost_audit"):
            out["cost_audit"] = actual_step(r, a.decision)["cost_audit"]
        return out
    if not 1 <= a.repeat <= 100:
        raise ValueError("1..100 repeats required")
    meta = verify_version(m, a.project, a.godot)
    if a.cmd == "branch":
        return do_branch(path, m, r, a.decision, meta, a.criterion, a.alternative, a.repeat)
    checks = []
    for i in range(a.repeat):
        with Godot(meta) as g:
            checks.append(replay_once(g, m, r, a.decision, a.repredict))
    out = dict(
        ok=all(t["ok"] for t in checks),
        run=r["id"],
        signature=r["signature"],
        checks=checks,
        consistency=sum(t["ok"] for t in checks) / len(checks),
    )
    if r["steps"] and out["ok"]:
        step = actual_step(r, a.decision)
        out["evidence"] = dict(
            scene=step["view"]["scene"],
            turn=step["view"]["turn"],
            action=step["action"]["title"],
            origin=step["origin"],
            reason=step["decision"]["reason"]
            .replace("预期推进 ", "基础评分 ")
            .replace("风险扣 ", "风险扣分 "),
            events=step["feedback"]["events"][:4],
            log=str(f.relative_to(path)),
        )
    return out
