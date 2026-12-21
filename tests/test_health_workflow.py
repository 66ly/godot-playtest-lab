"""Public diagnosis, configuration, identity, trace and native tool contracts."""

import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from playtest import ROOT, profiles
from playtest.__main__ import arg_parser, invoke
from playtest.bridge import godot
from playtest.common import digest, dump, load
from playtest.health import goals, overlapping_seeds, signals, traces
from playtest.health.cli import settings


def cli(*args):
    with redirect_stderr(StringIO()):
        return invoke(arg_parser().parse_args(list(map(str, args))))


def profile(*checks):
    return dict(
        version=goals.SCHEMA,
        name="Test plan",
        description="An example, not a norm.",
        checks=list(checks),
    )


def point(value=10, ci=(8, 12), **other):
    return dict(
        dict(
            name="rate",
            n=45,
            blocks=8,
            people=24,
            unit="%",
            interval95=ci,
            value=value,
            limitation="sample",
        ),
        **other,
    )


class Targets(unittest.TestCase):
    def test_boundary_is_inclusive_and_one_sided_miss_requires_entire_interval(self):
        for rule, expected in [
            (goals.goal("challenge", "%", 8, 12), "pass"),
            (goals.goal("challenge", "%", 12, 17), "watch"),
            (goals.goal("challenge", "%", 13, 17), "fail"),
            (goals.goal("challenge", "%", None, 7.99999), "fail"),
            (goals.goal("challenge", "%", None, 9.99999), "watch"),
            (goals.goal("challenge", "%", None, 9.99999, scope="observed"), "fail"),
        ]:
            with self.subTest(rule=rule):
                self.assertEqual(goals.assess(rule, point())[0], expected)

    def test_incomplete_and_below_minimum_have_no_pass(self):
        target = goals.goal("challenge", minimum=0)
        for measured in [
            point(n=29),
            point(blocks=5),
            point(ci=None),
            point(0, ci=None),
            point(n=0),
            point(None, ci=None),
            point(low_information=True),
            point(partial=True),
            point(correlated=True),
        ]:
            self.assertEqual(goals.assess(target, measured)[0], "unknown")
        self.assertEqual(goals.assess(target, point(), pending=True)[0], "unknown")
        with self.assertRaises(ValueError):
            goals.assess(target, point(float("nan")))
        with self.assertRaises(ValueError):
            goals.assess(target, point(ci=[10, 9]))

    def test_hard_miss_first_and_no_missing_score_bonus(self):
        rules = profile(
            goals.goal("planning", "pp", minimum=10),
            goals.goal("challenge", minimum=9),
            goals.goal("cosmetic", maximum=1),
            goals.goal("faults", maximum=0, scope="observed", critical=True),
            goals.goal("no_play", maximum=10),
            goals.goal("archetype_top", maximum=30),
        )
        rows = goals.classify(
            rules,
            dict(
                planning=point(16, [12, 18], unit="pp"),
                challenge=point(),
                cosmetic=point(),
                faults=point(1, None, n=1, blocks=1),
                no_play=point(None, None),
            ),
        )
        self.assertEqual(goals.rank(rows), ["faults", "cosmetic", "challenge"])
        overall = goals.summarize(rows)
        self.assertEqual(
            (overall["attainment"], overall["coverage"], overall["blocked"]), (16.7, 66.7, True)
        )
        self.assertIsNone(goals.summarize(rows[-2:])["attainment"])
        self.assertIsNone(goals.summarize([rows[1]])["attainment"])

    def test_preflight_checks_units_and_adapter_keys(self):
        config = profiles.config()
        target = goals.goal("custom", maximum=90)
        with self.assertRaises(ValueError):
            goals.validate_for(profile(target), config)
        extension = SimpleNamespace(UNITS=dict(custom="%"))
        goals.validate_for(
            profile(target, goals.goal("turns_boss", "回合", maximum=6)), config, extension
        )
        for bad in (
            dict(target, unit="pp"),
            dict(target, unit=[]),
            dict(target, min=91),
            dict(target, max=101),
            dict(target, max=None),
            dict(target, max=float("inf")),
            dict(target, max=True),
            dict(target, name="a\nb"),
            dict(target, min_blocks=0),
            dict(target, scope="all"),
            dict(target, score=True),
            dict(target, metric="planning_wrong"),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                goals.validate_for(profile(bad), config, extension)
        goals.validate_for(profile(goals.goal("discovery_taste_draft", minimum=10)), config)
        hard = goals.goal("faults", maximum=0, critical=True, scope="observed")
        self.assertEqual(goals.assess(hard, point(0.1), pending=True)[0], "fail")
        self.assertEqual(goals.assess(hard, point(0), pending=True)[0], "unknown")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            goals.validate(profile(target, target))
        with self.assertRaises(ValueError):
            settings({"health_targets": profile(target)}, SimpleNamespace(targets="unused"))

    def test_shared_maps_across_blocks_are_not_independent(self):
        table = profiles.assignments(profiles.config(), "pilot", 2, 2, [100, 200, 100, 300])
        self.assertTrue(overlapping_seeds({"assignments": table}))
        table[1]["seeds"][0] = 400
        self.assertFalse(overlapping_seeds({"assignments": table}))


class Opportunities(unittest.TestCase):
    def test_repeated_buttons_and_unknowns_are_separate(self):
        def action(kind, effect):
            return dict(kind=kind, effect=effect, method=effect)

        def step(n, *args):
            return dict(n=n, actions=list(args), action=args[0])

        hit = action("play", "hit")
        build = action("build", "upgrade")
        trace = traces.observe(
            dict(
                steps=[
                    step(1, hit, hit),
                    step(2, hit, action("play", "slow")),
                    step(3, action("pass", "pass")),
                    step(4, action("tool", None)),
                    step(5, build, build, action("build", "other")),
                ]
            )
        )
        row = dict(valid=True, replica=0, player_id="p", epoch=1, trace=trace)
        measures = signals.options([row], 6)
        self.assertEqual(measures["no_play"]["value"], 50)
        self.assertEqual(measures["cosmetic"]["value"], 50)
        self.assertEqual(measures["one_effect"]["n"], 3)
        self.assertEqual(measures["one_effect"]["details"]["numerator"], 2)
        self.assertEqual(
            [(v["method"], v["shown"], v["taken"]) for v in signals.offer_table([row])],
            [("other", 1, 0), ("upgrade", 1, 1)],
        )

    def test_price_boundaries_exclude_missing_and_single_item_shelves(self):
        shops = []
        row = dict(
            valid=True,
            replica=0,
            player_id="p",
            epoch=1,
            decisions=4,
            trace=dict(adapter=dict(shops=shops)),
        )
        self.assertIsNone(signals.economy([row], 6)["shelf_all"]["value"])
        shops.extend(
            [
                dict(step=1, cash=1, prices=[2, 3]),
                dict(step=2, cash=5, prices=[2, 3]),
                dict(step=3, cash=2, prices=[2, 3]),
                dict(step=4, cash=8, prices=[8]),
            ]
        )
        m = signals.economy([row], 6)
        self.assertEqual(m["shelf_all"]["n"], 3)
        self.assertAlmostEqual(m["shelf_all"]["value"], 100 / 3)
        self.assertEqual(m["shelf_none"]["value"], 25)
        self.assertEqual(m["shelf_all"]["proof"], ["p", 1, 2])
        for bad in (dict(cash=-1), dict(prices=[]), dict(step=5), dict(prices=[0])):
            shops.append(dict(dict(step=1, cash=2, prices=[1]), **bad))
            with self.assertRaises(ValueError):
                signals.economy([row], 6)
            shops.pop()


class NativeWorkflow(unittest.TestCase):
    def setUp(self):
        try:
            godot()
        except ValueError as exc:
            raise unittest.SkipTest(str(exc)) from exc
        folder = TemporaryDirectory(prefix="goals with spaces ")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.study = self.root / "study"
        self.file = self.root / "goals.json"
        self.launch = [
            "--project",
            ROOT / "fixtures/relay",
            "--id",
            "check-design",
            "--preset",
            "smoke",
            "--targets",
            self.file,
            "--workers",
            2,
            "--out",
            self.study,
        ]
        self.review = ["health", "--experiment", self.study]

    def test_never_launch_for_bad_configuration(self):
        dump(self.file, profile(goals.goal("planning", "%", minimum=30)))
        for cmd in ("run", "play"):
            with (
                self.subTest(cmd=cmd),
                patch("playtest.engine.run_one", side_effect=AssertionError),
                self.assertRaisesRegex(ValueError, "Wrong unit"),
            ):
                cli(cmd, *self.launch)
            self.assertFalse(self.study.exists())

    def test_reassessment_keeps_registration_and_checks_integrity(self):
        original = profile(goals.goal("faults", maximum=0, critical=True, scope="observed"))
        dump(self.file, original)
        result = cli("play", *self.launch, "--controls", "none")
        report = result["brief"]["health"]
        self.assertTrue(report["available"])
        self.assertEqual(len(report["cohorts"]), 10)
        self.assertEqual(
            [r["code"] for r in report["cohorts"][:4]], ["learn", "usual", "tactic", "expert"]
        )
        self.assertTrue(all(p["metrics"]["challenge"]["descriptive_only"] for p in report["cohorts"]))
        self.assertEqual(sum(p["people"] for p in report["cohorts"] if p["kind"] == "taste"), 24)
        self.assertEqual(report["profile"]["mode"], "registered")
        self.assertEqual(report["overall"]["passed"], 1)
        self.assertTrue(all(Path(v).is_file() for v in report["files"].values()))
        self.assertEqual(cli(*self.review, "--catalog")["planning"]["unit"], "pp")
        before = {p: p.read_bytes() for p in (self.study / "runs").glob("*/*.gz")}
        self.assertEqual(len(before), 48)
        dump(
            self.file,
            profile(goals.goal("challenge", maximum=95), goals.goal("turns_boss", "回合", maximum=10)),
        )
        changed = cli(*self.review, "--targets", self.file)
        self.assertEqual(changed["profile"]["mode"], "review")
        self.assertEqual(changed["overall"]["unknown"], 2)
        # A revised design should also be visible on the ordinary entry points.
        for page in ("index.html", "experience.html", "SUMMARY.md"):
            body = (self.study / "report" / page).read_text(encoding="utf-8")
            self.assertIn("2 项设计指标", body)
            self.assertIn("health.html#goal-turns_boss", body)
            self.assertIn("health.html#goal-challenge", body)
            if page.endswith(".html"):
                self.assertEqual(body.count('id="design-metrics"'), 1)
                self.assertEqual(body.count('data-metric="'), 2)
                self.assertIn('href="#design-metrics"', body)
        cli("report", "--experiment", self.study, "--all")
        self.assertEqual(cli(*self.review, "--full")["profile"], changed["profile"])
        self.assertEqual(load(self.study / "manifest.json")["config"]["health_targets"], original)
        self.assertTrue(cli(*self.review, "--verify")["ok"])
        dump(self.file, profile(goals.goal("typo", minimum=0)))
        with self.assertRaisesRegex(ValueError, "Unknown health metric"):
            cli(*self.review, "--targets", self.file)
        self.assertEqual(cli(*self.review, "--defaults")["profile"], report["profile"])
        self.assertEqual(before, {p: p.read_bytes() for p in before})
        f = Path(report["files"]["csv"])
        f.write_bytes(f.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "artifacts mismatch"):
            cli(*self.review, "--verify")
        cli("report", "--experiment", self.study, "--all")
        self.assertTrue(cli("audit", "--experiment", self.study, "--deep")["ok"])
        f = next((self.study / "analysis/health-cache").glob("*.gz"))
        record = load(f)
        next(iter(record["data"].values()))["counts"]["inputs"] = 1000
        record["checksum"] = digest(record["data"])
        dump(f, record)
        with self.assertRaisesRegex(ValueError, "Health evidence"):
            cli("audit", "--experiment", self.study, "--deep")
        cli("report", "--experiment", self.study, "--all", "--refresh")
        self.assertTrue(cli("audit", "--experiment", self.study, "--deep")["ok"])

    def test_empty_memory_experiment_can_attach_and_detach(self):
        batch = self.root / "mechanism"
        result = cli(
            "intervention",
            "--project",
            ROOT / "fixtures/relay",
            "--config-a",
            ROOT / "config/relay-a.json",
            "--config-b",
            ROOT / "config/relay-b.json",
            "--fresh-planning",
            "--preset",
            "smoke",
            "--workers",
            2,
            "--out",
            batch,
        )
        self.assertEqual(result["summary"]["planning_different_start"], 0)
        # This fixture cannot evaluate future states. Empty budgets are not
        # evidence of zero effect, even though all four conditions were played.
        self.assertEqual(result["summary"]["effects"]["planning"]["n"], 0)
        self.assertEqual(result["summary"]["effects"]["planning"]["planned"], 24)
        self.assertTrue(cli("intervention", "--out", batch, "--verify")["verified"])
        options = ["health", "--experiment", batch / "b"]
        view = cli(*options, "--intervention", batch)
        self.assertEqual(view["experiments"][0]["kind"], "intervention")
        self.assertTrue(cli(*options, "--verify")["ok"])
        cli("report", "--experiment", batch / "b", "--all")
        self.assertEqual(view["experiments"], cli(*options)["experiments"])
        self.assertFalse(cli(*options, "--clear-interventions")["experiments"])
        self.assertTrue((batch / "bundle.json").is_file())

    def test_fresh_planning_on_native_lookahead_fixture(self):
        for i in [0, 1]:
            dump(
                self.root / f"side{i}.json",
                dict(scenario_options={"inactive": i}, presets={"tiny": [1, 2]}),
            )
        batch = self.root / "fresh"
        opts = ["intervention", "--out", batch]
        result = cli(
            *opts,
            "--project",
            ROOT / "fixtures/snake",
            "--config-a",
            self.root / "side0.json",
            "--config-b",
            self.root / "side1.json",
            "--fresh-planning",
            "--preset",
            "tiny",
            "--workers",
            2,
        )
        m = result["summary"]
        self.assertEqual(m["planning_different_start"], 0)
        self.assertEqual(m["effects"]["planning"]["n"], 24)
        self.assertEqual(m["effects"]["planning"]["tie"], 24)
        self.assertEqual(result["card"]["status"], "unknown")
        self.assertTrue(cli(*opts, "--verify")["verified"])
        for side in ("a", "b"):
            arm = batch / side
            control = load(arm / "controls/intervention/plan.json")
            self.assertEqual(control["cases"]["fresh_deep"][:2], ["fixed", False])
            self.assertEqual(control["cases"]["fresh_shallow"][:2], ["fixed", False])
            self.assertEqual(control["epoch"], 2)
