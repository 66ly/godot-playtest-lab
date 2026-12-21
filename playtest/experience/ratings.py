"""Predict a content's mean questionnaire response, never an individual's feelings.

Pre-specified ridge regression, no tuning on validation data. The existing paired
preference calibration is a different task. We never use its labels or coefficients.
"""

from collections import defaultdict
from math import isclose, sqrt

from ..calibration import FEATURES, disjoint, read_feedback
from ..common import clamp
from ..stats import mean, percentile

QUESTIONS = {
    "fun": "游玩乐趣",
    "challenge": "感到的挑战",
    "frustration": "挫败程度",
    "replay": "当下再玩意愿",
}
# Operational minimums, not psychometric norms or a power calculation.
MIN_RATERS = 3
MIN_TRAIN = 16
MIN_TEST = 10
MIN_PEOPLE = 8


def fit(xs, ys, upper=7):
    """Standardize on training contents. Ridge penalty 1 with a free intercept."""
    columns = list(zip(*xs))
    centers = [mean(col) for col in columns]
    scales = [sqrt(mean((v - mu) ** 2 for v in col)) or 1.0 for col, mu in zip(columns, centers)]
    intercept = mean(ys)

    def standardized(row):
        return [(x - m) / s for x, m, s in zip(row, centers, scales)]

    features = list(zip(*(standardized(x) for x in xs)))
    # X'X + I is positive definite; at most four columns.
    matrix = [
        [sum(a * b for a, b in zip(col, other)) + (i == j) for j, other in enumerate(features)]
        + [sum(x * (y - intercept) for x, y in zip(col, ys))]
        for i, col in enumerate(features)
    ]
    for i in range(len(matrix)):
        pivot = matrix[i][i]
        matrix[i] = [x / pivot for x in matrix[i]]
        for j in range(len(matrix)):
            if i != j:
                matrix[j] = [x - matrix[j][i] * y for x, y in zip(matrix[j], matrix[i])]
    weights = [row[-1] for row in matrix]

    def predict(row):
        return clamp(intercept + sum(w * x for w, x in zip(weights, standardized(row))), 1, upper)

    return predict


def observations(rows, label, features):
    # One vote per rater and content. Repeated ratings of A in A/B and A/C
    # do not silently increase either that rater's weight or the sample size.
    cells = defaultdict(lambda: defaultdict(list))
    for row in rows:
        for side in "ab":
            value = row[f"{label}_{side}"]
            if value is not None:
                cells[row["content_" + side]][row["participant"]].append(value)
    ratings, people = [], set()
    for code, votes in sorted(cells.items()):
        if len(votes) >= MIN_RATERS:
            people.update(votes)
            ratings.append((features[code], mean(mean(v) for v in votes.values())))
    return ratings, {
        "contents": len(ratings),
        "people": len(people),
        "excluded": len(cells) - len(ratings),
    }


def evaluate(train, test, features, target, label, synthetic):
    result = dict(label=QUESTIONS[label], status="unvalidated", estimate=None)
    tr, result["train"] = observations(train, label, features)
    val, result["test"] = observations(test, label, features)
    if (
        len(tr) < MIN_TRAIN
        or len(val) < MIN_TEST
        or min(result[k]["people"] for k in ("train", "test")) < MIN_PEOPLE
    ):
        return dict(result, reason="独立评分样本不足")
    xs, ys = zip(*tr)
    fitted = fit(xs, ys)
    simple = fit([x[:1] for x in xs], ys)
    center = mean(ys)
    errors = [abs(fitted(x) - y) for x, y in val]
    constant = [abs(center - y) for _, y in val]
    success = [abs(simple(x[:1]) - y) for x, y in val]
    # Keep validation losses even when the forecast is withheld.
    result["mae"] = dict(model=mean(errors), constant=mean(constant), success=mean(success))
    result["error90"] = percentile(errors, 0.90)
    result["wins"] = sum(a + 1e-10 < min(b, c) for a, b, c in zip(errors, constant, success))
    if synthetic:
        return dict(result, status="synthetic", reason="合成数据仅用于检查流程")
    if mean(errors) + 1e-10 >= min(mean(constant), mean(success)) or result["wins"] * 2 <= len(val):
        return dict(result, reason="未稳定超过均值和仅通关率两个基准")
    if any(v < min(col) - 1e-10 or v > max(col) + 1e-10 for v, col in zip(target, zip(*xs))):
        return dict(result, reason="当前内容的输入超出训练范围")
    return dict(result, status="validated", estimate=fitted(target), reason=None)


def baseline(reason="尚无与当前内容匹配的独立真人评分。"):
    return dict(
        status="unvalidated",
        reason=reason,
        scale=[1, 7],
        questions={
            key: dict(label=name, estimate=None, status="unvalidated", reason=reason)
            for key, name in QUESTIONS.items()
        },
    )


def predict(target, stimuli, file, synthetic=False):
    rows = read_feedback(file, synthetic)
    train, test, mixed = disjoint(rows)
    if not rows:
        return baseline("问卷中没有回答。")
    anchors = {r["content_" + s] for r in rows for s in "ab"}
    features = {}
    versions = {target["version"]}
    for item in stimuli:
        key = item["content"]
        if any(
            item[k] != target[k] for k in ("game", "genre", "protocol", "design", "features_method")
        ):
            raise ValueError("Questionnaire and forecast require the same game and protocol")
        if key in features or key == target["content"] or item["version"] in versions:
            raise ValueError("Repeated content, duplicate build/scenario, or target leakage")
        versions.add(item["version"])
        features[key] = [item["features"][k] for k in FEATURES]
    if set(features) != anchors:
        raise ValueError("Supply one reference per questionnaire content code")
    target_x = [target["features"][k] for k in FEATURES]
    if any(v is None for xs in [target_x, *features.values()] for v in xs):
        return baseline("缺少可比的模拟输入。")
    for row in rows:
        for side in "ab":
            for key, number in zip(FEATURES, features[row["content_" + side]]):
                supplied = row[f"{key}_{side}"]
                if supplied is not None and not isclose(supplied, number, rel_tol=1e-7, abs_tol=1e-8):
                    raise ValueError("Questionnaire features differ from audited content")
    results = {k: evaluate(train, test, features, target_x, k, synthetic) for k in QUESTIONS}
    passed = sum(q["estimate"] is not None for q in results.values())
    reason = (
        f"{passed} 项通过独立验证。预测对象是同一游戏新内容的平均问卷回答。"
        if passed
        else "没有题项通过独立验证。"
    )
    if synthetic:
        reason = "合成问卷仅用于测试，不能给出真人预测。"
    return dict(
        status="synthetic" if synthetic else "validated" if passed else "unvalidated",
        reason=reason,
        scale=[1, 7],
        questions=results,
        mixed=len(mixed),
        model="ridge-1-content-v1",
        features=list(FEATURES),
    )
