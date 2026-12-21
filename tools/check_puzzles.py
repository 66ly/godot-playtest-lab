"""A small, descriptive benchmark on the public Sokoban study. Python 3.9+.

Independent re-analysis of Chu et al., CogSci 2025, Study 2.
Source https://github.com/cogtoolslab/fun-puzzles_cogsci25
No game files, personal identifiers or per-participant records are exported.
"""

import argparse
import csv
import hashlib
import io
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from urllib.request import urlopen

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from playtest.experience.ratings import fit

COMMIT = "53500c83ca9dada22de3f6031d74771a4800a0cc"
BASE = f"https://raw.githubusercontent.com/cogtoolslab/fun-puzzles_cogsci25/{COMMIT}/"
FILES = {
    "trials.csv": (
        "data/study2/production2_testTrials.csv",
        "930cab3231ed79648a74e087ff90aa66c3223860f4995bbada948d6655f437f8",
    ),
    "exclude.csv": (
        "data/study2/production2_exclusions.csv",
        "160f4df2a8644599c2b3e058aa8a0b3657334e02c2dadd4e8a45451691f74093",
    ),
    "summary.csv": (
        "results/csv/study2/production2_puzzle-summary.csv",
        "3feadfa1180dca5f397ee67fab2ad53f11b6c699c3a2dcbe358fd4b668e3a12f",
    ),
}


def read(name, root):
    rel, expected = FILES[name]
    if root is None:
        with urlopen(BASE + rel, timeout=30) as response:
            buf = response.read(2_000_000)
    else:
        path = root / rel if (root / rel).is_file() else root / name
        buf = path.read_bytes()
    if hashlib.sha256(buf).hexdigest() != expected:
        raise ValueError(f"Expected the published version at {COMMIT} for {rel}")
    return list(csv.DictReader(io.StringIO(buf.decode("utf-8-sig"))))


def rating(r):
    return float(r["rate_response"])


def summary(rows):
    vals = [rating(r) for r in rows]
    return dict(trials=len(vals), mean=round(mean(vals), 5))


def benchmark(rows):
    # A rating is observed AFTER a play. This tests association with a
    # logged result, not a prediction available before someone plays.
    valid = [r for r in rows if r["boxesSolved"] != ""]
    sets = sorted({r["stimuli_set"] for r in valid})
    check(sets == ["A", "B", "C"])
    out = {}
    for label, feature in [
        ("training_mean", lambda r: 0),
        ("at_least_two_boxes", lambda r: int(r["boxesSolved"]) >= 2),
        ("solved", lambda r: r["solved"]),
        ("box_count", lambda r: r["boxesSolved"]),
    ]:
        losses, folds = [], {}
        for k in sets:
            tr = [r for r in valid if r["stimuli_set"] != k]
            val = [r for r in valid if r["stimuli_set"] == k]
            for column in ("gameID", "layout"):
                check({r[column] for r in tr}.isdisjoint({r[column] for r in val}))
            by_value = defaultdict(list)
            for r in tr:
                by_value[feature(r)].append(rating(r))
            # The category mean is computed using training data only.
            estimates = {v: mean(values) for v, values in by_value.items()}
            residuals = [rating(r) - estimates[feature(r)] for r in val]
            losses.extend(residuals)
            folds[k] = dict(
                n=len(val),
                players=len({r["gameID"] for r in val}),
                layouts=len({r["layout"] for r in val}),
                mae=round(mean(map(abs, residuals)), 5),
            )
        check(len(losses) == len(valid))
        out[label] = dict(
            n=len(losses),
            mae=round(mean(map(abs, losses)), 5),
            rmse=round(mean(x * x for x in losses) ** 0.5, 5),
            folds=folds,
        )
    return out


def profile(rows):
    solved = [r for r in rows if r["solved"] == "1"]
    partial = [r for r in rows if r["solved"] == "0" and r["boxesSolved"] == "2"]
    within = defaultdict(lambda: [[], []])
    for r in solved + partial:
        within[r["gameID"]][int(r["solved"])].append(rating(r))
    diffs = [mean(s) - mean(p) for p, s in within.values() if p and s]
    return dict(
        trials=len(rows),
        players=len({r["gameID"] for r in rows}),
        missing_boxes=sum(not r["boxesSolved"] for r in rows),
        unsolved_with_two=summary(partial),
        solved=summary(solved),
        unsolved_all=summary([r for r in rows if r["solved"] == "0"]),
        within_player=dict(
            eligible=len(diffs),
            mean_difference=round(mean(diffs), 5),
            higher_if_solved=sum(x > 0 for x in diffs),
        ),
        holdout=benchmark(rows),
    )


def cross_cohort(rows, label):
    """Predict one cohort's puzzle means using only the OTHER cohort's play.

    Each puzzle has one vote. No ratings are used to construct features.
    Validation uses eight unseen layouts and unseen participants per fold.
    This checks human behavior as an input, not simulator fidelity.
    """
    cases = []
    assignments = defaultdict(set)
    groups = defaultdict(list)
    for r in rows:
        assignments[r["gameID"]].add((r["stimuli_set"], r["condition"]))
        groups[r["layout"]].append(r)
    check(all(len(values) == 1 for values in assignments.values()))
    for layout in sorted(groups):
        part = groups[layout]
        check(len({r["stimuli_set"] for r in part}) == 1)
        observed = [r for r in part if r["condition"] != label and r["boxesSolved"] != ""]
        target = [rating(r) for r in part if r["condition"] == label]
        check(observed and target)
        xs = [
            mean(int(r["solved"]) for r in observed),
            mean(int(r["boxesSolved"]) >= 2 for r in observed),
        ]
        cases.append((part[0]["stimuli_set"], xs, mean(target)))
    results = {}
    for feat, index in (
        ("training_mean", []),
        ("solved", [0]),
        ("at_least_two_boxes", [1]),
        ("solved_and_two_boxes", [0, 1]),
    ):
        errs = []
        folds = {}
        for test_set in ("A", "B", "C"):
            train = [([x[i] for i in index], y) for k, x, y in cases if k != test_set]
            validation = [([x[i] for i in index], y) for k, x, y in cases if k == test_set]
            check(len(train) == 16 and len(validation) == 8)
            xs, ys = zip(*train)
            predict = fit(xs, ys, upper=10)
            error = [abs(predict(x) - y) for x, y in validation]
            folds[test_set] = round(mean(error), 5)
            errs += error
        results[feat] = dict(layouts=len(cases), mae=round(mean(errs), 5), fold_mae=folds)
    return results


def check(ok):
    if not ok:
        raise ValueError("Study data, independence or published summary check failed")


def verify(root):
    trials = read("trials.csv", root)
    excluded = {r["gameID"] for r in read("exclude.csv", root)}
    keep = [r for r in trials if r["gameID"] not in excluded]
    counts = Counter(r["gameID"] for r in keep)
    check(len(counts) == 250 and set(counts.values()) == {8})
    check(len({r["layout"] for r in keep}) == 24)
    empirical = defaultdict(list)
    for r in keep:
        num = r["collection_name"][:7] + " " + r["level_name"]
        empirical[num, r["condition"]].append(rating(r))
    published = read("summary.csv", root)
    check(len(empirical) == len(published) == 48)
    for r in published:
        scores = empirical[r["puzzle_id"], r["condition"]]
        # In the author's 01_make_results_dataframes.Rmd rating_meanBoot
        # is the empirical statistic. rating_mean is the bootstrap mean.
        check(len(scores) == int(r["n"]))
        check(abs(mean(scores) - float(r["rating_meanBoot"])) < 1e-10)
    return dict(
        source=BASE,
        empirical_cells_checked=len(empirical),
        players=len(counts),
        trials=len(keep),
        puzzle_count=24,
        cross_cohort={cond: cross_cohort(keep, cond) for cond in ("enjoyable", "difficult")},
        cohorts={
            cond: profile([r for r in keep if r["condition"] == cond])
            for cond in ("enjoyable", "difficult")
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--download", action="store_true", help="Read three pinned public CSVs in memory.")
    src.add_argument(
        "--local", type=Path, help="Directory containing the original project or three CSVs."
    )
    args = parser.parse_args()
    print(json.dumps(verify(args.local), indent=2))


if __name__ == "__main__":
    main()
