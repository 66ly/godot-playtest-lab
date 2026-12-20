"""Persistent identity, interchangeable preference priors and frozen assignments."""

from pathlib import Path

from . import ROOT
from .common import clean_id, load, merge, seed, stream


def config(user=None):
    c = load(ROOT / "config" / "default.json")
    if user:
        c = merge(c, load(user) if isinstance(user, (str, Path)) else user)
    for k in ["abilities", "tastes"]:
        for name in c[k]:
            clean_id(name)
    for name, p in c["tastes"].items():
        if "mix" in p:
            mix = p["mix"]
            if not mix or any(v < 0 for v in mix.values()) or not sum(mix.values()):
                raise ValueError("bad mixture")
            p["weights"] = [
                sum(c["tastes"][k]["weights"][i] * x for k, x in mix.items()) / sum(mix.values())
                for i in range(6)
            ]
        if len(p["weights"]) != 6 or min(p["weights"]) < 0:
            raise ValueError("six nonnegative weights required")
    for key in ("step_cap", "wall_seconds", "workers", "softlock", "max_repeats"):
        if c[key] < 1:
            raise ValueError("positive limit required " + key)
    if c["log"] not in ("full", "compact"):
        raise ValueError("full or compact traces")
    return c


def players(c, spec, reps):
    data = []
    for i in range(reps):
        # Matched nuisance traits across the 24 conditions, independent replicas within a cell.
        rnd = stream("human", c["master"], i)
        traits = dict(
            risk=round(rnd.uniform(0.28, 0.77), 4),
            patience=round(rnd.uniform(0.38, 0.86), 4),
            curiosity=round(rnd.uniform(0.2, 0.9), 4),
            familiar=round(rnd.uniform(0.2, 0.82), 4),
        )
        jitter = [rnd.uniform(0.90, 1.1) for _ in range(6)]
        for ability, a in c["abilities"].items():
            for taste, b in c["tastes"].items():
                pid = clean_id(f"{ability}-{taste}-{i + 1:03}")
                vec = [x * j for x, j in zip(b["weights"], jitter)]
                values = [round(x * 2.9 / max(0.001, sum(vec)), 5) for x in vec]
                data.append(
                    dict(
                        id=pid,
                        replica=i,
                        ability=ability,
                        taste=taste,
                        params=dict(a),
                        traits=dict(traits),
                        weights=values,
                        hero=spec.get("roles", [""])[i % len(spec.get("roles", [""]))],
                        identity_seed=seed("human", c["master"], i),
                    )
                )
    if len({p["id"] for p in data}) != len(data):
        raise ValueError("duplicate ids")
    return data


def assignments(c, preset, reps, n, custom=None):
    # A seed block consists of an identity-replica across all cells.
    total = reps * n
    rng = stream("content", c["master"], preset)
    if total + 2 * reps > 97000:
        raise ValueError("provide a smaller seed block")
    series = rng.sample(range(1100, 99000), total + 2 * reps)
    if custom is not None:
        if len(custom) != total or any(not isinstance(k, int) or not (0 < k < 2**31) for k in custom):
            raise ValueError(f"expected {total} integer seeds, arranged by replica then episode")
        series[:total] = custom
    used = set(series[:total])
    for i in range(total, len(series)):
        while series[i] in used:
            series[i] = rng.randrange(1100, 99000)
        used.add(series[i])
    return [
        dict(
            seeds=series[i * n : (i + 1) * n],
            transfer=series[total + i],
            replication=series[total + reps + i],
            policy=[seed("policy", c["master"], preset, i, e) for e in range(1, n + 1)],
            control=seed("controls", c["master"], preset, i),
        )
        for i in range(reps)
    ]
