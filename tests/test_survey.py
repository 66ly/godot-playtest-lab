"""Local-only anonymous collection. Examples are fabricated, never field data."""

import tempfile
import unittest
from pathlib import Path

from playtest.__main__ import arg_parser, invoke
from playtest.calibration import RATINGS, by_content, calibrate, read_feedback
from playtest.common import dump, load
from playtest.survey import SCHEMA


def run(*args):
    return invoke(arg_parser().parse_args(list(map(str, args))))


def reply(ticket, choice="first"):
    return dict(
        ticket=ticket,
        schema=SCHEMA,
        source="synthetic",
        choice=choice,
        first={k: 6 for k in RATINGS},
        second={k: None if k == "challenge" else 2 for k in RATINGS},
    )


class LocalForms(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="pt answers ")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.out = self.base / "intake.csv"

    def register(self, name, a, b, people, split="train"):
        names = self.base / (name + ".txt")
        names.write_text("\n".join(people), encoding="utf-8")
        p = self.base / name
        r = run("survey", "--a", a, "--b", b, "--people", names, "--split", split, "--out", p)
        self.assertEqual(r["forms"], len(people))
        self.assertEqual(r["source"], "synthetic")
        return p, load(p / "register.json")["plan"]["assignments"]

    def test_two_orders_and_no_feature_no_fit(self):
        names = ["case1", "case2", "case3", "case4"]
        folder, plan = self.register("forms", "site_A", "site_B", names)
        self.assertEqual(sorted(x["order"] for x in plan.values()), ["ab", "ab", "ba", "ba"])
        correct = {}
        for t, record in plan.items():
            p = (folder / "forms" / (t + ".html")).read_text(encoding="utf-8")
            for text in [
                "@@",
                "site_A",
                "site_B",
                record["person"],
                "fetch(",
                "localStorage",
                "navigator.",
            ]:
                self.assertNotIn(text, p)
            self.assertIn(t, p)
            self.assertIn("connect-src 'none'", p)
            dump(folder / "responses" / (t + ".json"), reply(t))
            correct[record["person"]] = record["order"][0]
        r = run("collect", "--survey", folder, "--out", self.out)
        self.assertEqual(r["counts"], dict(a=2, b=2))
        for row in read_feedback(self.out, True):
            side = correct[row["participant"]]
            other = "b" if side == "a" else "a"
            self.assertEqual(row["preference"], side)
            self.assertEqual(row["expectation_" + side], 6)
            self.assertEqual(row["frustration_" + other], 2)
            self.assertIsNone(row["challenge_" + other])
            self.assertIsNone(row["success_" + other])
        score = calibrate(self.out, synthetic=True)
        self.assertEqual(score["status"], "import_only")
        self.assertEqual(score["train_directional"], 0)
        with self.assertRaises(ValueError):
            calibrate(self.out)
        with self.assertRaises(ValueError):
            run("collect", "--survey", folder, "--out", self.out)
        g = score["descriptive_by_pair"][0]
        self.assertEqual(g["ratings"]["fun"]["paired_a_minus_b"]["mean"], 0)
        self.assertEqual(g["ratings"]["challenge"]["paired_a_minus_b"]["n"], 0)

    def test_reverse_content_ids_and_order_keep_answers_aligned(self):
        r = {k + "_" + s: x for k in RATINGS for s, x in [("a", 6), ("b", 2)]}
        r.update(content_a="one", content_b="two", preference="b", order="ba")
        second = dict(
            r,
            content_a="two",
            content_b="one",
            order="ba",
            preference="a",
            fun_a=1,
            fun_b=6,
            challenge_b=None,
        )
        g = by_content([r, second])[0]
        self.assertEqual(g["n"], 2)
        self.assertEqual(g["preference"], {"b": 2})
        self.assertEqual(g["by_order"], {"ab": {"b": 1}, "ba": {"b": 1}})
        self.assertEqual(g["ratings"]["fun"]["paired_a_minus_b"]["mean"], 4.5)
        self.assertEqual(g["ratings"]["challenge"]["paired_a_minus_b"]["n"], 1)

    def test_unanswered_tie_neither_and_predeclared_split(self):
        p, first = self.register("set1", "v1", "v2", ["p1", "p2", "p3"])
        q, second = self.register("set2", "v3", "v4", ["p4", "p5"], "validation")
        for k, answer in zip(first, ["neither", "tie"]):
            dump(p / "responses" / (k + ".json"), reply(k, answer))
        dump(q / "responses" / "answer.json", reply(next(iter(second)), "second"))
        r = run("collect", "--survey", p, q, "--out", self.out)
        self.assertEqual(
            [r[k] for k in ("scheduled", "received", "missing", "train", "validation")], [5, 3, 2, 2, 1]
        )
        self.assertEqual([r["counts"][k] for k in ("tie", "neither")], [1, 1])

    def test_refuses_tampering_duplicates_real_mode_and_invalid_fields(self):
        folder, plan = self.register("set1", "alpha", "beta", ["q1"])
        ticket = next(iter(plan))
        path = folder / "responses" / "one.json"
        first = reply(ticket)

        def reject(*extra):
            with self.assertRaises(ValueError):
                run("collect", "--survey", folder, "--out", self.out, *extra)
            self.assertFalse(self.out.exists())

        reject()
        dump(path, first)
        reject("--human")
        for patch in [
            dict(source="human"),
            dict(ticket="other"),
            dict(choice="left"),
            dict(extra="unwanted"),
            dict(first=dict(first["first"], fun=True)),
            dict(second=dict(first["second"], replay=0)),
            dict(second=dict(first["second"], fun=4.7)),
        ]:
            dump(path, dict(first, **patch))
            reject()
        dump(path, first)
        second = folder / "responses" / "second.json"
        dump(second, first)
        reject()
        record = load(folder / "register.json")
        record["plan"]["assignments"][ticket]["order"] = "XX"
        dump(folder / "register.json", record)
        reject("--responses", path)

    def test_split_leakage_even_before_reply(self):
        p, s = self.register("base", "a1", "b1", ["id1", "id2"])
        q, _ = self.register("leak", "a2", "b2", ["id2", "id3"], "validation")
        r, _ = self.register("alias", "b1", "c1", ["id4", "id5"], "validation")
        dump(p / "responses" / "one.json", reply(next(iter(s))))
        for f in [q, r]:
            with self.assertRaisesRegex(ValueError, "leakage"):
                run("collect", "--survey", p, f, "--out", self.out)

    def test_unsafe_names_and_game_output(self):
        for codes in [["real name"], ["=formula"], ["-invalid"], ["duplicate", "duplicate"]]:
            with self.assertRaises(ValueError):
                self.register("blocked", "v1", "v2", codes)
        game = self.base / "sample game"
        game.mkdir()
        (game / "project.godot").touch()
        with self.assertRaises(ValueError):
            run("survey", "--a", "one", "--b", "two", "--split", "train", "--out", game / "survey")
        self.assertFalse((game / "survey").exists())
