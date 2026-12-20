"""Paired, identity-disjoint and content-disjoint feedback calibration.

Only the A/B label is the target. Raw post-play scales are described separately,
never used as predictors. No human data or fitted score enters agent reports.
"""

import csv
import math
import re
from collections import Counter, defaultdict

from .common import as_path, digest, dump
from .stats import dist, mean, ratio

FEATURES = ("success", "novelty", "choices", "unexpected")
RATINGS = ("expectation", "fun", "challenge", "frustration", "replay")
COLUMNS = ["source", "participant", "content_a", "content_b", "split", "order", "preference"] + [
    f"{metric}_{key}" for key in "ab" for metric in RATINGS + FEATURES
]


def anonymous(value):
    return bool(re.fullmatch("[A-Za-z0-9_-]{1,64}", value))


def read_feedback(file, synthetic=False):
    data = []
    seen = set()
    with as_path(file).open(encoding="utf-8-sig", newline="") as f:
        r = csv.DictReader(f)
        if not r.fieldnames or set(r.fieldnames) != set(COLUMNS) or len(r.fieldnames) != len(COLUMNS):
            raise ValueError("Use templates/human_feedback.csv. Unknown or duplicate columns refused.")
        for line, row in enumerate(r, 2):
            if None in row or any(v is None for v in row.values()):
                raise ValueError(f"invalid width row {line}")
            item = {k: v.strip() for k, v in row.items()}
            if item["source"] != ("synthetic" if synthetic else "human"):
                raise ValueError(f"source and --synthetic disagree at row {line}")
            if not all(anonymous(item[k]) for k in ("participant", "content_a", "content_b")):
                raise ValueError(f"use opaque anonymous IDs at row {line}")
            if item["preference"] not in ("a", "b", "tie", "neither") or item["order"] not in (
                "ab",
                "ba",
            ):
                raise ValueError(f"invalid preference or display order at row {line}")
            if item["split"] not in ("", "train", "validation"):
                raise ValueError("split must be blank, train or validation")
            if item["content_a"] == item["content_b"]:
                raise ValueError(f"same stimulus twice at row {line}")
            key = item["participant"], *sorted((item["content_a"], item["content_b"]))
            if key in seen:
                raise ValueError(f"repeated person/content pair at row {line}")
            seen.add(key)
            for side in "ab":
                for metric in RATINGS + FEATURES:
                    name = f"{metric}_{side}"
                    if item[name] == "":
                        item[name] = None
                        continue
                    value = float(item[name])
                    low, high = (
                        (1, 7)
                        if metric in RATINGS
                        else ((0, 1) if metric in ("success", "unexpected") else (0, 1e5))
                    )
                    if not low <= value <= high:
                        raise ValueError(f"value outside scale {name} at row {line}")
                    item[name] = value
            data.append(item)
    return data


def disjoint(data):
    if not data:
        return [], [], []
    if any(x["split"] for x in data):
        if not all(x["split"] for x in data):
            raise ValueError("supply every split or none")
        parts = (
            [x for x in data if x["split"] == "train"],
            [x for x in data if x["split"] == "validation"],
            [],
        )
    else:
        # Precommitted hash order, unrelated to outcomes. Drop mixed edges.
        def test(s, kind):
            return int(digest(["holdout-v1", kind, s])[:8], 16) % 10 < 4

        train = []
        testset = []
        mixed = []
        for row in data:
            hold = [
                test(row["participant"], "id"),
                test(row["content_a"], "level"),
                test(row["content_b"], "level"),
            ]
            (testset if all(hold) else train if not any(hold) else mixed).append(row)
        parts = train, testset, mixed
    a, b, _ = parts

    def names(xs, k):
        return {x[k] for x in xs}

    if names(a, "participant") & names(b, "participant"):
        raise ValueError("participant leakage")

    def content(xs):
        return names(xs, "content_a") | names(xs, "content_b")

    if content(a) & content(b):
        raise ValueError("content leakage")
    return parts


def examples(data):
    xs = []
    for r in data:
        if r["preference"] not in ("a", "b"):
            continue
        if not all(r.get(f"{k}_{s}") is not None for k in FEATURES for s in "ab"):
            continue
        x = [r[f"{k}_a"] - r[f"{k}_b"] for k in FEATURES]
        x.append(1 if r["order"] == "ab" else -1)
        xs.append((x, int(r["preference"] == "a"), r["participant"]))
    return xs


def probability(x, w):
    z = max(-36, min(36, sum(a * b for a, b in zip(x, w))))
    return 1 / (1 + math.exp(-z))


def fit(train):
    # Logistic Bradley–Terry difference model. No intercept. A/B relabelling
    # and flipping presentation order must complement the prediction.
    m = len(train[0][0])
    scale = [max(0.001, math.sqrt(mean(x[i] ** 2 for x, y, pid in train))) for i in range(m)]
    people = Counter(pid for x, y, pid in train)
    xs = [
        ([k / s for k, s in zip(x, scale)], y, 1 / (len(people) * people[pid])) for x, y, pid in train
    ]
    w = [0.0] * m
    strength = 0.08
    step = 1 / (0.25 * sum(weight * sum(a * a for a in x) for x, y, weight in xs) + strength)
    for _ in range(600):
        g = [strength * t for t in w]
        for x, y, weight in xs:
            err = (probability(x, w) - y) * weight
            for i in range(m):
                g[i] += err * x[i]
        if max(map(abs, g)) < 1e-9:
            break
        w = [v - step * d for v, d in zip(w, g)]
    return [v / s for v, s in zip(w, scale)], scale


def evaluate(pairs):
    bins = []
    for i in range(5):
        subset = [(p, y) for p, y in pairs if min(4, int(p * 5)) == i]
        if subset:
            bins.append(
                dict(
                    lower=i * 0.2,
                    n=len(subset),
                    p=mean(p for p, y in subset),
                    observed=mean(y for p, y in subset),
                )
            )
    return dict(
        n=len(pairs),
        brier=mean((p - y) ** 2 for p, y in pairs),
        log_loss=mean(-math.log(max(1e-15, p if y else 1 - p)) for p, y in pairs),
        ece=ratio(sum(abs(b["p"] - b["observed"]) * b["n"] for b in bins), len(pairs)),
        bins=bins,
    )


def by_content(rows):
    """Descriptive contrasts only. Never use ratings as predictors.

    Normalize a reversed content pair to its first registered orientation.
    A tie and no preference count separately even when ratings are absent.
    """
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(sorted((row["content_a"], row["content_b"])))].append(row)
    result = []
    for block in groups.values():
        first = block[0]["content_a"]
        cells = {"ab": Counter(), "ba": Counter()}
        scores = {k: {"a": [], "b": [], "diff": []} for k in RATINGS}
        for row in block:
            sides = "ab" if row["content_a"] == first else "ba"
            label = row["preference"]
            key = ("a" if label == sides[0] else "b") if label in ("a", "b") else label
            order = "ab" if row["order"] == sides else "ba"
            cells[order][key] += 1
            for name, values in scores.items():
                a, b = (row[name + "_" + side] for side in sides)
                if a is not None:
                    values["a"].append(a)
                if b is not None:
                    values["b"].append(b)
                if a is not None and b is not None:
                    values["diff"].append(a - b)
        result.append(
            dict(
                content_a=first,
                content_b=block[0]["content_b"],
                n=len(block),
                preference=dict(cells["ab"] + cells["ba"]),
                by_order={k: dict(w) for k, w in cells.items()},
                ratings={
                    k: dict(a=dist(w["a"]), b=dist(w["b"]), paired_a_minus_b=dist(w["diff"]))
                    for k, w in scores.items()
                },
            )
        )
    return result


def calibrate(file, out=None, synthetic=False):
    rows = read_feedback(file, synthetic)
    train, val, discarded = disjoint(rows)
    result = dict(
        source="synthetic" if synthetic else "human",
        pairs=len(rows),
        counts=dict(Counter(r["preference"] for r in rows)),
        anonymized_ids=len({r["participant"] for r in rows}),
        excluded_crossings=len(discarded),
        train_rows=len(train),
        validation_rows=len(val),
        labels={k: dist(r[f"{k}_{s}"] for r in rows for s in "ab") for k in RATINGS},
        model="regularized paired logistic, L2=0.08, inverse participant count, fixed 5 bins",
        caveat="仅为合成管线验收，不能解释为真人预测。"
        if synthetic
        else "仅供验证。平局和无偏好保留计数，不转为负例。未向任何游戏报告发布评分。",
    )
    result["descriptive_by_pair"] = by_content(rows)
    X = examples(train)
    Y = examples(val)
    result.update(
        train_directional=len(X),
        validation_directional=len(Y),
        train_people=len(set(p for _, _, p in X)),
        validation_people=len(set(p for _, _, p in Y)),
    )
    if (
        min(len(X), len(Y)) < 8
        or min(result["train_people"], result["validation_people"]) < 3
        or len(set(y for _, y, _ in X)) < 2
    ):
        result.update(status="import_only", reason="有效方向标签或独立人群与内容不足。暂不拟合。")
    else:
        coef, scale = fit(X)
        result.update(
            status="synthetic_check" if synthetic else "validation_only",
            weights=dict(zip(FEATURES + ("order",), coef)),
            training_scale=scale,
            validation=evaluate([(probability(x, coef), y) for x, y, pid in Y]),
            no_information=evaluate([(0.5, y) for x, y, pid in Y]),
            label_frequency=evaluate([(mean(z for _, z, p in X), y) for x, y, pid in Y]),
        )
    if out:
        f = as_path(out)
        if f == as_path(file) or f.exists():
            raise ValueError("choose a new calibration output path")
        dump(f, result)
    return result
