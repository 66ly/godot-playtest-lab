"""Independent motor task, same-goal preference contrast, & invisible-state audit."""

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from playtest import ROOT, policy, profiles
from playtest.bridge import Godot, probe
from playtest.common import digest, dump, seed
from playtest.engine import integrity, run_one
from playtest.stats import group, mean, write_csv


def sample(p, v, actions, n, memory=None):
    return [
        policy.choose(p, memory or policy.blank(), v, actions, seed("probe", k), 1) for k in range(n)
    ]


def trials(g, params, kind="dual", extra=None):
    start = g.reset({"id": kind, "options": extra or {}}, 82210, dict(hero="pilot", carry=""))
    v = g.observe(params["id"])
    return start, v, g.actions(v)


def pair_tests(g, roster, n=256):
    out = {}
    dims = ["arcade", "economy"]
    players = {q: roster["usual-" + q + "-001"] for q in dims}
    for kind in ("dual", "single"):
        arms = {}
        for k, p in players.items():
            start, v, actions = trials(g, p, kind)
            assert all(a["hit"] == 1 and a["loss"] == 0 for a in actions)
            res = sample(p, v, actions, n)
            arms[k] = dict(
                n=n,
                action_counts=dict(Counter(s["chosen"] for s in res)),
                candidate_titles=[a["title"] for a in actions],
                hash=digest([v, actions]),
                mean_probability={
                    a["id"]: mean(
                        next(entry["p"] for entry in s["scores"] if entry["id"] == a["id"]) for s in res
                    )
                    for a in actions
                },
                example=res[0],
            )
        assert arms[dims[0]]["hash"] == arms[dims[1]]["hash"]
        assert (
            players[dims[0]]["traits"] == players[dims[1]]["traits"]
            and players[dims[0]]["params"] == players[dims[1]]["params"]
        )
        if kind == "dual":
            assert arms["arcade"]["action_counts"]["0"] > n * 0.7
            assert arms["economy"]["action_counts"]["2"] > n * 0.7
        else:
            assert arms["arcade"]["action_counts"] == arms["economy"]["action_counts"] == {"1": n}
        out[kind] = arms
    left = []
    right = []
    p = players["arcade"]
    for secret, store in [(1, left), (773, right)]:
        start, v, acts = trials(g, p, "signal", dict(hidden=secret, warning=False))
        store.extend([start["hash"], digest([v, acts]), digest(sample(p, v, acts, n))])
    assert left[0] != right[0] and left[1:] == right[1:]
    out["hidden"] = dict(n=n, first=left, second=right, passes=True)
    start, v, acts = trials(g, p, "dual")
    baseline = sample(p, v, acts, n)
    memory = policy.blank()
    for i in range(5):
        dec = policy.choose(p, memory, v, acts, seed("learn", i), i)
        policy.observe(
            memory,
            p,
            v,
            acts[0],
            dec,
            dict(impact=0, loss=1, rules=[], status="loss", stage_result="loss"),
        )
        policy.finish(memory, p)
    modified = sample(p, v, acts, n, memory)
    target = acts[0]["id"]

    def freq(decisions):
        return mean(next(v["p"] for v in s["scores"] if v["id"] == target) for s in decisions)

    out["memory_synthetic"] = dict(
        n=n,
        action=target,
        initial=freq(baseline),
        learned=freq(modified),
        example_memory=policy.brief(memory),
        scope="合成反馈，只验证固定可见状态下的记忆通路。真实迁移只读独立保留图。",
    )
    assert freq(modified) < freq(baseline)
    return out


def motor(g, c, roster, folder, blocks=32):
    # Same sequence and taste across levels, no progress or habit carried between trials.
    levels = list(c["abilities"])
    rows = []
    for duration in (18, 24, 30, 38, 50):
        for idx in range(blocks):
            world = 302019 + idx
            stream = seed("motor-only", idx)
            for k in levels:
                p = roster[k + "-arcade-001"]
                scenario = {"id": "signal", "options": dict(duration=duration, warning=True)}
                rid = "motor-" + str(duration) + "-" + str(idx) + "-" + k
                t = run_one(g, p, policy.blank(), "", c, scenario, world, stream, 1, rid)
                if t["status"] not in ("win", "loss"):
                    raise ValueError(t["error"])
                assert integrity(t)
                assert all(s["feedback"]["game_ticks"] == duration for s in t["steps"])
                rows.append(
                    dict(
                        ability=k,
                        duration=duration,
                        block=idx,
                        game_seed=world,
                        policy_seed=stream,
                        signature=t["signature"],
                        win=int(t["status"] == "win"),
                        collected=sum(s["feedback"]["impact"] for s in t["steps"]),
                        progress=t["progress"],
                        n=len(t["steps"]),
                        lag=mean(s["decision"]["lag_ms"] for s in t["steps"]),
                    )
                )
                if idx == 0:
                    dump(folder / "traces" / (rid + ".json.gz"), t)
        print("validated duration", duration, len(rows), flush=True)
    write_csv(folder / "motor.csv", rows)
    rates = {
        k: dict(
            n=len(r),
            success=mean(x["win"] for x in r),
            mean_lag=mean(x["lag"] for x in r),
            mean_points=mean(x["collected"] for x in r),
            by_ticks={
                str(i): mean(x["win"] for x in z) for i, z in group(r, lambda x: x["duration"]).items()
            },
        )
        for k, r in group(rows, lambda x: x["ability"]).items()
    }
    return dict(
        conditions=levels,
        blocks=blocks,
        episodes=len(rows),
        rates=rates,
        strict_ranking=all(
            rates[a]["success"] < rates[b]["success"] for a, b in zip(levels, levels[1:])
        ),
        scope="32 条未用过的物理关序列，各重复五种时限。每次重置。技能档在固定偏好下变化，不能据此验证其他游戏的水平。",
    )


def main():
    folder = ROOT / "verification/independent"
    cfg = profiles.config()
    roster = {p["id"]: p for p in profiles.players(cfg, dict(roles=["pilot"]), 1)}
    meta = probe(ROOT / "fixtures/relay")
    with Godot(meta) as g:
        pairs = pair_tests(g, roster)
        dump(folder / "pairs.json", pairs)
        result = motor(g, cfg, roster, folder)
        dump(folder / "motor.json", result)
    print(result)
    if not result["strict_ranking"]:
        raise RuntimeError("independent task did not distinguish budgets")


if __name__ == "__main__":
    main()
