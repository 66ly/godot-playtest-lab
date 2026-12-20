"""Transparent, seeded estimators. Missing means unknown, never an observed zero."""

import csv
import io
import math
from collections import Counter, defaultdict

from .common import atomic, compact, stream


def valid(values):
    return [x for x in values if isinstance(x, (bool, int, float)) and math.isfinite(x)]


def mean(values):
    x = valid(values)
    return math.fsum(x) / len(x) if x else None


def ratio(a, b):
    return a / b if b is not None and b > 0 else None


def share(values):
    c = Counter(v for v in values if v is not None)
    return ratio(max(c.values(), default=0), sum(c.values()))


def percentile(values, p):
    v = sorted(valid(values))
    if not v:
        return None
    idx = max(0, min((len(v) - 1) * p, len(v) - 1))
    a = int(idx)
    return v[a] + (v[min(a + 1, len(v) - 1)] - v[a]) * (idx - a)


def dist(values):
    v = valid(values)
    return dict(
        n=len(v), mean=mean(v), p10=percentile(v, 0.1), p50=percentile(v, 0.5), p90=percentile(v, 0.9)
    )


def group(items, key):
    out = defaultdict(list)
    for x in items:
        out[key(x)].append(x)
    return dict(out)


def slope(pairs):
    z = [(i, x) for i, x in pairs if x is not None]
    if len(z) < 3:
        return None
    mx = mean(i for i, x in z)
    my = mean(x for i, x in z)
    return ratio(sum((i - mx) * (x - my) for i, x in z), sum((i - mx) ** 2 for i, x in z))


def gain(values):
    xs = valid(values)
    half = min(3, len(xs) // 2)
    if half == 0:
        return None
    return 100 * (mean(xs[-half:]) - mean(xs[:half]))


def estimate(rows, metric, key, min_blocks=6, samples=1200):
    """Collapse episodes to identities, then weight all observed ability×taste cells equally.

    Each sampled block carries the whole trajectory of its identities, across
    *all* cohorts sharing a seed list. No resampling of decisions or episodes.
    """
    by_player = defaultdict(list)
    for row in rows:
        v = row.get(metric)
        if v is None:
            continue
        by_player[(row["ability"], row["taste"], row["replica"], row["player_id"])].append(v)
    table = defaultdict(dict)
    for (ability, taste, block, pid), xs in by_player.items():
        table[(ability, taste)].setdefault(block, []).append(mean(xs))
    groups = [{b: mean(x) for b, x in group.items()} for group in table.values()]
    blocks = sorted({b for d in groups for b in d})
    value = mean(mean(d.values()) for d in groups)
    out = dict(
        estimate=value,
        people=len(by_player),
        groups=len(groups),
        blocks=len(blocks),
        observations=sum(map(len, by_player.values())),
        interval95=None,
    )
    if samples <= 0 or len(blocks) < min_blocks:
        out["reason"] = "独立种子块不足或只作描述"
        return out
    rng = stream("paired-bootstrap", key, metric)
    draws = []
    if all(len(d) == len(blocks) for d in groups):
        blockmeans = [mean(d[b] for d in groups) for b in blocks]
        for _ in range(samples):
            draws.append(sum(rng.choices(blockmeans, k=len(blocks))) / len(blocks))
    else:
        for _ in range(samples):
            pick = rng.choices(blocks, k=len(blocks))
            means = [mean(d[b] for b in pick if b in d) for d in groups]
            if None not in means:
                draws.append(sum(means) / len(means))
    out["draws"] = len(draws)
    if len(draws) < samples * 0.8:
        out["reason"] = "缺失配对过多"
    elif max(draws) - min(draws) < 1e-12:
        out["reason"] = "块间没有可估方差"
    else:
        out["interval95"] = [percentile(draws, 0.025), percentile(draws, 0.975)]
    return out


def equal(rows, key):
    return estimate(rows, key, 0, samples=0)["estimate"]


def write_csv(path, rows, columns=None):
    rows = list(rows)
    names = columns or list(dict.fromkeys(k for r in rows for k in r))
    handle = io.StringIO(newline="")
    writer = csv.DictWriter(handle, names, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        values = {}
        for k in names:
            v = row.get(k)
            if isinstance(v, (list, dict, tuple)):
                v = compact(v)
            if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r", "\n"):
                v = "'" + v
            values[k] = v
        writer.writerow(values)
    atomic(path, "\ufeff" + handle.getvalue())
