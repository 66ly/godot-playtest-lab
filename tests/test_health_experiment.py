"""Known effects and guardrails, then a registered native switch and a deliberate no-op."""

import tempfile
import unittest
from contextlib import redirect_stderr
from copy import deepcopy
from io import StringIO
from pathlib import Path

from playtest import ROOT, engine, profiles
from playtest.__main__ import arg_parser, invoke
from playtest.bridge import godot
from playtest.common import digest, dump, load
from playtest.health import experiment
from playtest.health.intervention_data import effect


def call(*options):
    with redirect_stderr(StringIO()):
        return invoke(arg_parser().parse_args(["intervention", *[str(v) for v in options]]))


def condition(key, a, b):
    return {"a_" + key: a, "b_" + key: b, key: b - a}


class KnownEffects(unittest.TestCase):
    def setUp(self):
        self.m = dict(config=profiles.config(), players=[dict(ability="learn", taste="casual")])
        self.rows = []
        for block in range(10):
            for index in range(5):
                self.rows.append(
                    dict(
                        player_id=f"p{block}",
                        replica=block,
                        ability="learn",
                        taste="casual",
                        epoch=index + 1,
                        equal_start=index == 0,
                        first_difference=1,
                        **condition(
                            "success", 100 if index == 4 else 0, 100 if index < 2 + block % 2 else 0
                        ),
                        **condition("decisions", 2, 4 + block % 2),
                    )
                )

    def evaluate(self, guards, **overrides):
        design = dict(primary={"metric": "success", "min": 10}, guards=guards, **overrides)
        return experiment._evaluate(
            {"design": experiment._goals(design, self.m)}, self.m, self.rows, []
        )

    def test_ties_stay_in_denominator_and_pacing_guard_can_veto_a_win(self):
        result = self.evaluate([{"metric": "decisions", "max": 1}])
        z = result["effects"]["success"]
        self.assertEqual((z["people"], z["blocks"], z["n"]), (10, 10, 50))
        self.assertEqual((z["up"], z["down"], z["tie"]), (25, 10, 15))
        self.assertEqual((z["a"], z["b"], z["value"]), (20, 50, 30))
        self.assertEqual((result["different_start"], result["first"]["n"]), (40, 10))
        self.assertTrue(z["interval95"][0] > 10)
        self.assertEqual(result["checks"][0]["status"], "pass")
        self.assertTrue(result["blocked"])
        self.assertEqual(result["status"], "fail")
        self.assertEqual(self.evaluate([{"metric": "decisions", "max": 2.5}])["status"], "watch")
        self.assertEqual(self.evaluate([{"metric": "decisions", "max": 3}])["status"], "pass")
        self.assertEqual(self.evaluate([{"metric": "loss", "max": 1}])["status"], "unknown")
        self.assertEqual(self.evaluate([], scope="first")["planned"], 10)
        self.rows[0].pop("success")
        incomplete = self.evaluate([])
        self.assertEqual(incomplete["effects"]["success"]["n"], 49)
        self.assertEqual(incomplete["status"], "unknown")

    def test_planning_effect_is_a_difference_of_paired_differences(self):
        rows = [
            dict(
                x,
                **condition("planning", x["a_success"], x["b_success"] - 100),
                a_tested=True,
                b_tested=True,
            )
            for x in self.rows
        ]
        delta = effect(rows, "planning", self.m["config"])
        self.assertEqual((delta["a"], delta["b"], delta["value"]), (20, -50, -70))
        for x in rows:
            x["a_tested"] = False
        self.assertIsNone(effect(rows, "planning", self.m["config"])["value"])

    def test_invalid_design_does_not_silently_relax_the_hypothesis(self):
        valid = {"metric": "success", "min": 3}
        for bad in [
            {},
            {"primary": {"metric": "fun", "min": 1}},
            {"primary": dict(valid, max=2)},
            {"primary": dict(valid, taste="missing")},
            {"primary": dict(valid, min=True)},
            {"primary": dict(valid, min=-101)},
            {"primary": valid, "guards": [valid]},
            {"primary": valid, "score": 100},
            {"primary": dict(valid, metric="planning"), "scope": "first"},
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                experiment._goals(bad, self.m)


class NativeExperiment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            godot()
        except ValueError as exc:
            raise unittest.SkipTest(str(exc)) from exc
        tmp = tempfile.TemporaryDirectory(prefix="native switch ")
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name).resolve()
        cls.output = cls.root / "study"
        cls.options = (
            "--project",
            ROOT / "fixtures/relay",
            "--config-a",
            ROOT / "config/relay-a.json",
            "--config-b",
            ROOT / "config/relay-b.json",
            "--preset",
            "smoke",
        )
        plan = call(*cls.options, "--out", cls.output, "--plan-only")
        cls.before = plan["registered"]
        cls.empty = not any(cls.output.glob("*/runs/*/*.json.gz"))
        cls.result = call("--out", cls.output, "--workers", 2)
        cls.a, cls.b = cls.output / "a", cls.output / "b"

    def test_preregister_then_resume_verify_and_attach_on_both_arms(self):
        self.assertTrue(self.empty)
        a, b = [
            load(ROOT / "config" / name)["scenario_options"]["warning"]
            for name in ("relay-a.json", "relay-b.json")
        ]
        self.assertNotEqual(a, b)
        self.assertEqual(self.before["factor"], dict(field="scenario_options.warning", a=a, b=b))
        result = self.result
        self.assertEqual(result["summary"]["registration"], digest(self.before))
        self.assertEqual(result["summary"]["planned"], 48)
        self.assertEqual(result["summary"]["first"]["n"], 24)
        self.assertEqual(result["card"]["status"], "unknown")  # one seed block
        self.assertIsNone(result["summary"]["effects"]["choices"]["value"])
        self.assertTrue(call("--out", self.output, "--verify")["verified"])
        for path in self.a, self.b:
            snap = experiment.snapshot(self.output, load(path / "manifest.json"))
            self.assertIn("lab.py replay", snap["markdown"])
            self.assertEqual(snap["card"]["fingerprint"], result["card"]["fingerprint"])
        design = self.root / "first.json"
        dump(design, dict(name="只看首局", scope="first", primary=dict(metric="success", min=3)))
        first = call("--a", self.b, "--b", self.a, "--design", design, "--out", self.root / "reverse")
        self.assertEqual(first["summary"]["planned"], 24)
        self.assertEqual(first["card"]["effect"], -result["summary"]["first"]["value"])
        with self.assertRaisesRegex(ValueError, "different design"):
            call("--out", self.output, "--design", design)
        with self.assertRaises(ValueError):
            call("--a", self.a, "--b", self.b, "--out", self.a / "should-not-exist")
        self.assertFalse((self.a / "should-not-exist").exists())

    def test_reject_multiple_switches_source_changes_and_mismatched_assignments(self):
        baseline, variant = [load(folder / "manifest.json") for folder in (self.a, self.b)]
        for case in ("extra", "source", "seed", "budget", "config", "roster"):
            other = deepcopy(variant)
            if case == "extra":
                other["config"]["scenario_options"]["duration"] += 1
                other["scenario"]["options"]["duration"] += 1
            elif case == "source":
                other["source"]["source_hash"] = "other"
            elif case == "seed":
                other["assignments"][0]["seeds"][0] += 1
            elif case == "budget":
                other["config"]["step_cap"] += 1
            elif case == "config":
                other["config"]["thresholds"]["competitive"] = 0
            else:
                other["players"][0]["id"] = other["players"][1]["id"]
            if case != "config":
                other["config_hash"] = digest(other["config"])
            other["plan_hash"] = engine.plan_hash(other)
            with self.subTest(case=case), self.assertRaises(ValueError):
                experiment._factor(baseline, other, None)
        version = deepcopy(baseline)
        version["source"]["source_hash"] = "v2"
        version["plan_hash"] = engine.plan_hash(version)
        with self.assertRaisesRegex(ValueError, "source mismatch"):
            experiment._factor(baseline, version, None)
        self.assertEqual(
            experiment._factor(baseline, version, "检查版本差异")["field"], "source_version"
        )
        with self.assertRaisesRegex(ValueError, "unrelated"):
            experiment.snapshot(self.output, version)

    def test_changed_raw_logs_and_changed_bundles_fail_checks(self):
        target = next(self.a.glob("runs/*/*.json.gz"))
        previous = target.read_bytes()
        try:
            run = load(target)
            run["steps"][0]["actions"][0]["sal"] += 0.01
            dump(target, run)
            with self.assertRaises(ValueError):
                call("--out", self.output, "--verify")
        finally:
            target.write_bytes(previous)
        manifest = load(self.a / "manifest.json")
        for name in "plan.json", "summary.json", "INTERVENTION.md", "paired.csv", "planning.csv":
            file = self.output / name
            before = file.read_bytes()
            try:
                file.write_bytes(before + b" ")
                with self.subTest(name=name), self.assertRaises(ValueError):
                    experiment.for_report(self.output, manifest)
            finally:
                file.write_bytes(before)

    def test_no_op_setting_keeps_planning_ties_and_cannot_claim_impact(self):
        out = self.root / "placebo"
        configs = []
        for side in [0, 1]:
            f = self.root / f"unused-{side}.json"
            # Snake deliberately ignores this knob. Both histories must remain identical.
            dump(f, dict(scenario_options=dict(inert=side), presets=dict(quick=[1, 1])))
            configs.append(f)
        result = call(
            "--project",
            ROOT / "fixtures/snake",
            "--config-a",
            configs[0],
            "--config-b",
            configs[1],
            "--out",
            out,
            "--preset",
            "quick",
            "--planning",
            "--workers",
            2,
        )
        self.assertEqual(result["summary"]["different_observation_or_input"], 0)
        self.assertEqual(result["summary"]["effects"]["planning"]["tie"], 24)
        self.assertEqual(result["summary"]["effects"]["planning"]["value"], 0)
        self.assertEqual(result["card"]["status"], "unknown")
        self.assertTrue(call("--out", out, "--verify")["verified"])
        control = next((out / "b").glob("controls/*/runs/*/deep.json.gz"))
        r = load(control)
        r["policy_seed"] += 1
        dump(control, r)
        with self.assertRaises(ValueError):
            call("--out", out, "--verify")


if __name__ == "__main__":
    unittest.main()
