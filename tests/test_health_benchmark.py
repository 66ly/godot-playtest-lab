"""Positive controls, negative controls, abstentions and intentionally broken detectors."""

import unittest
from unittest.mock import patch

from playtest.common import compact
from playtest.health import benchmark, signals, traces


class DetectorValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.output = benchmark.run()
        cls.lookup = {row["id"]: row for row in cls.output["cases"]}

    def test_balanced_fixed_suite_can_be_serialized_without_experiment_files(self):
        output = self.output
        compact(output)
        self.assertTrue(output["ok"] and output["synthetic"])
        self.assertTrue(any("合成" in text for text in output["limitations"]))
        self.assertEqual(len(self.lookup), len(output["cases"]))
        counts = output["counts"]
        self.assertEqual(counts["total"], counts["matched"])
        self.assertGreaterEqual(counts["positive"], 12)
        self.assertEqual(counts["positive"], counts["detected"])
        self.assertEqual(counts["negative"], counts["non_alerts"])
        self.assertGreaterEqual(counts["uncertain"], 5)
        for key in ("misses", "false_alarms", "overclaims", "unexpected"):
            self.assertEqual(counts[key], 0)
        self.assertEqual(
            [x["id"] for x in self.lookup.values() if x["blocked"]], ["lock-faults-observed"]
        )

    def test_auto_payoffs_and_unexecuted_planning_are_distinguishable(self):
        self.assertEqual(self.lookup["auto-payoff_strict-observed"]["value"], 100)
        self.assertEqual(self.lookup["auto-planning-observed"]["value"], 0)
        self.assertEqual(self.lookup["auto-planning-observed"]["actual"], "fail")
        self.assertEqual(self.lookup["auto-planning-interval"]["actual"], "unknown")
        self.assertIsNone(self.lookup["unused-planning-interval"]["value"])
        planning = self.lookup["baseline-planning-interval"]
        reverse = self.lookup["reversed-planning-interval"]
        self.assertEqual((planning["n"], planning["people"], planning["blocks"]), (48, 48, 12))
        self.assertEqual(planning["value"], 50)
        self.assertGreater(planning["interval95"][0], 0)
        self.assertEqual(reverse["value"], -50)
        self.assertLess(reverse["interval95"][1], 0)
        self.assertEqual(self.lookup["baseline-challenge-interval"]["actual"], "watch")

    def test_reversing_duplicate_detection_yields_false_alarm_and_miss(self):
        # Corrupt the mechanism detector, not the oracle or verdicts.
        original = traces.observe

        def broken(*args):
            trace = original(*args)
            counts = trace["counts"]
            counts["cosmetic"] = counts["multiple"] - counts.get("cosmetic", 0)
            return trace

        fixtures = [
            case
            for case in benchmark._suite()
            if case[2]["metric"] == "cosmetic" and case[0] in ("baseline", "aliases")
        ]
        with (
            patch.object(traces, "observe", broken),
            patch.object(benchmark, "_suite", return_value=fixtures),
        ):
            output = benchmark.run()
        self.assertFalse(output["ok"])
        counts = output["counts"]
        self.assertEqual((counts["false_alarms"], counts["misses"], counts["unexpected"]), (1, 1, 2))

    def test_numerical_errors_cannot_hide_behind_correct_classification(self):
        original = signals.collect

        def slightly_biased(*args):
            data = original(*args)
            data["cosmetic"]["value"] += 0.1
            return data

        fixtures = [
            case
            for case in benchmark._suite()
            if case[2]["metric"] == "cosmetic" and case[0] == "baseline"
        ]
        with (
            patch.object(signals, "collect", slightly_biased),
            patch.object(benchmark, "_suite", return_value=fixtures),
        ):
            output = benchmark.run()
        self.assertFalse(output["ok"])
        row = output["cases"][0]
        self.assertEqual(row["actual"], row["expected"])
        self.assertNotEqual(row["value"], row["expected_value"])
        self.assertEqual(output["counts"]["unexpected"], 1)
