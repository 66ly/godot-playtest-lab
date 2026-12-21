"""No private fixture, questionnaire response, or game asset is needed."""

import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from playtest.calibration import COLUMNS, FEATURES
from playtest.common import digest, dump
from playtest.experience.behavior import measure
from playtest.experience.estimate import matched
from playtest.experience.observe import BASIS, stage_facts, strict_choices
from playtest.experience.ratings import baseline, evaluate, fit, predict
from playtest.experience.reference import KEYS, SCHEMA, compare, read_record
from playtest.experience.validation import previous, verify


def record(i, value=0.5, **changes):
    r = dict(
        schema=SCHEMA,
        game=f"game{i}",
        genre="turns",
        protocol="one",
        content=f"c{i}",
        build=digest(["game", i]),
        version=digest(["build", i]),
        design=digest("design"),
        features_method=digest("features"),
        features=dict.fromkeys(FEATURES, 0.5),
        definitions={k: digest(k) for k in KEYS},
        values=dict.fromkeys(KEYS, value),
    )
    r.update(changes)
    return dict(r, checksum=digest(r))


class Behavior(unittest.TestCase):
    def test_ties_do_not_disappear(self):
        cases = [
            dict(delta=d, left=int(d > 0), right=int(d < 0), round=1, tested=True)
            for d in [1] * 9 + [-1] + [0] * 62
        ]
        p = dict(id="one", block=1, pairs={"planning": cases})
        row = matched([p], "planning", 6, True)
        b = measure("planning", "net", row)
        self.assertEqual(
            (b["value"], b["unit"], b["pooled_numerator"], b["pooled_denominator"]),
            (11.11, "pp", 8, 72),
        )
        self.assertEqual(row["score"], 90)  # legacy conditional ratio, never the headline
        self.assertIsNone(b["interval95"])
        row["tested"] = 0
        self.assertIsNone(measure("planning", "net", row)["value"])

    def test_goals_twenty_steps_apart_are_not_adjacent_actions(self):
        obj = dict(adjacent=0, proof={}, multi=[0] * 5)
        for end in (35, 14):
            row = dict(epoch=3, run="game", stages=[dict(success=1, end=t) for t in (13, end)])
            stage_facts(row, BASIS, {}, obj)
        self.assertEqual(obj["multi"][1], 2)
        self.assertEqual(obj["adjacent"], 1)

    def test_stricter_choice_definition_preserves_denominator(self):
        def step(key, second, kind="play"):
            return {
                "action": {"kind": kind},
                "actions": [dict(effect="a", reference=2), dict(effect=key, reference=second)],
            }

        run = {"steps": [step("a", 2), step("b", 2), step("b", 1), step("b", 2, "build")]}
        self.assertEqual(strict_choices(run, dict(temperature=1.4, competitive=1.6)), [1, 3])


class Comparisons(unittest.TestCase):
    def test_public_rank_requires_different_games_and_matching_measurements(self):
        peers = [record(i, i / 10) for i in range(10)]
        target = record(50)
        result = compare(target, peers)
        self.assertEqual(result["status"], "available")
        self.assertEqual(result["metrics"]["agency"]["percentile"], 55)
        self.assertEqual(result["metrics"]["agency"]["tied"], 1)
        self.assertAlmostEqual(result["metrics"]["agency"]["median"], 0.45)
        peers[0]["definitions"]["planning"] = "different controls"
        self.assertIsNone(compare(target, peers)["metrics"]["planning"]["percentile"])
        peers += [
            record(10, game="GAME50"),
            record(12, build=target["build"]),
            record(13, genre="other"),
            record(14, protocol="other"),
            record(15, design="other"),
            record(16, game="GAME1"),
        ]
        result = compare(target, peers)
        self.assertEqual(result["status"], "insufficient")
        self.assertEqual(result["eligible"], 9)
        self.assertEqual(result["excluded"], {"self": 2, "duplicates": 2, "protocol": 3})

    def test_record_and_receipt_tampering(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            ref = record(1)
            file = path / "sample.json"
            dump(file, ref)
            self.assertEqual(read_record(file), ref)
            ref["values"]["payoff"] = 0.99
            dump(file, ref)
            with self.assertRaises(ValueError):
                read_record(file)
            view = dict(
                validation=dict(target="key", inputs={"target": "x"}, digest="broken"),
                predictions=baseline(),
                benchmark={},
            )
            dump(path / "analysis/overview.json", dict(experience=view))
            self.assertEqual(previous(path, "updated"), "stale")
            with self.assertRaises(ValueError):
                previous(path, "key")
            with self.assertRaises(ValueError):
                verify(
                    dict(view, plan=1, measurement=1, source=1, version=1, generator=1, behavior={}),
                    dict(metrics={k: dict(estimate=0) for k in FEATURES}),
                )


def artificial_study():
    # Generated in memory only. Never label these rows as real participants.
    people, stimuli = [], []
    for split, size in (("train", 16), ("validation", 10)):
        for i in range(size // 2):
            pair = []
            for v in (-1, 1):
                n = len(stimuli)
                stimuli.append(
                    record(
                        n,
                        game="example",
                        features=dict(success=0.5, novelty=0.5 + 0.3 * v, choices=2, unexpected=0.2),
                    )
                )
                pair.append(f"c{n}")
            for j in range(8):
                people.append(
                    dict(
                        source="synthetic",
                        split=split,
                        participant=split + str(j),
                        content_a=pair[0],
                        content_b=pair[1],
                        preference="tie",
                        order="ab",
                        fun_a=2,
                        fun_b=6,
                        challenge_a=3,
                        challenge_b=3,
                    )
                )
    target = record(
        300, game="example", features=dict(success=0.5, novelty=0.65, choices=2, unexpected=0.2)
    )
    return people, stimuli, target


class Questionnaires(unittest.TestCase):
    def test_a_true_signal_must_outperform_both_controls(self):
        rows, stimuli, target = artificial_study()
        vectors = {r["content"]: list(r["features"].values()) for r in stimuli}
        x = list(target["features"].values())
        a, b = [[r for r in rows if r["split"] == name] for name in ("train", "validation")]
        out = evaluate(a, b, vectors, x, "fun", False)
        self.assertEqual(out["status"], "validated")
        self.assertAlmostEqual(out["estimate"], 4.94, places=2)
        self.assertGreater(out["mae"]["constant"], out["mae"]["model"])
        self.assertEqual(out["wins"], 10)
        self.assertIsNone(evaluate(a, b, vectors, x, "challenge", False)["estimate"])
        self.assertIsNone(evaluate(a, b[:8], vectors, x, "fun", False)["estimate"])
        self.assertIsNone(evaluate(a, b, vectors, [1, 0.65, 2, 0.2], "fun", False)["estimate"])
        self.assertIsNone(evaluate(a, b, vectors, x, "fun", True)["estimate"])
        # A constant feature and a repeated feature are safe.
        self.assertAlmostEqual(fit([[0, 0], [0, 0]], [3, 5])([0, 0]), 4)
        self.assertEqual(fit([[0], [1]], [1, 10], upper=10)([10]), 10)

    def test_synthetic_labels_leaks_and_mismatched_features(self):
        rows, stimuli, target = artificial_study()
        with TemporaryDirectory() as td:
            file = Path(td) / "ratings.csv"

            def write():
                with file.open("w", newline="") as stream:
                    writer = csv.DictWriter(stream, COLUMNS)
                    writer.writeheader()
                    writer.writerows(rows)

            write()
            out = predict(target, stimuli, file, True)
            self.assertNotIn("train0", json.dumps(out))
            self.assertEqual(out["status"], "synthetic")
            self.assertIsNone(out["questions"]["fun"]["estimate"])
            self.assertEqual(out["questions"]["fun"]["test"]["contents"], 10)
            self.assertIsNone(out["questions"]["replay"]["estimate"])
            with self.assertRaises(ValueError):
                predict(target, stimuli, file, False)
            with self.assertRaises(ValueError):
                predict(dict(target, version=stimuli[0]["version"]), stimuli, file, True)
            with self.assertRaises(ValueError):
                predict(dict(target, game="different"), stimuli, file, True)
            with self.assertRaises(ValueError):
                predict(target, stimuli[:-1], file, True)
            rows[-1]["success_a"] = 0.3
            write()
            with self.assertRaises(ValueError):
                predict(target, stimuli, file, True)
            rows[-1]["participant"] = "train0"
            write()
            with self.assertRaisesRegex(ValueError, "participant leakage"):
                predict(target, stimuli, file, True)
