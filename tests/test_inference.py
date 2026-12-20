import unittest
from copy import deepcopy

from playtest.agent import intake
from playtest.compart import split
from playtest.controls import paired
from playtest.judgement import infer
from playtest.stats import estimate


def case(lo, hi, probed=1):
    return dict(success=dict(estimate=(lo + hi) / 2, interval95=[lo, hi]), pairs=48, testable=probed)


def summary(**pairs):
    return infer([dict(contrasts=pairs)])


class Inference(unittest.TestCase):
    def test_map_recall_does_not_establish_transfer(self):
        a = summary(old=case(0.21, 0.42), first=case(0.01, 0.02), transfer=case(-0.02, 0.42))
        self.assertEqual("seen_only", a["memory"])
        self.assertEqual("unobserved", summary()["memory"])

    def test_rewards_and_two_seeds_are_not_enough_without_frozen_save(self):
        a = dict(transfer=case(0.04, 0.21), hold_transfer=case(0.03, 0.32))
        self.assertEqual("limited", summary(**a)["memory"])
        self.assertEqual("limited", summary(fixed=case(-0.1, 0.1), **a)["memory"])
        self.assertEqual("replicated", summary(fixed=case(0.01, 0.09), **a)["memory"])
        self.assertEqual(
            "harm", summary(transfer=case(-0.2, -0.1), hold_transfer=case(-0.1, -0.01))["memory"]
        )

    def test_empty_planner_is_not_positive(self):
        self.assertEqual("absent", summary(planning=case(0.11, 0.2, 0))["planning"])
        self.assertEqual(
            "replicated", summary(planning=case(0.01, 0.04), hold_plan=case(0.11, 0.2))["planning"]
        )

    def test_real_time_only_delays_and_counterfactual_observation(self):
        x = dict(
            initial="a",
            game_seed=1,
            policy_seed=2,
            player_id="p",
            start_carry="",
            steps=[
                dict(view=dict(cue=1), decision=dict(lag_ms=12), action=dict(id="left")),
                dict(view=dict(cue=2), decision=dict(lag_ms=16), action=dict(id="right")),
            ],
        )
        y = deepcopy(x)
        y["steps"][0]["decision"]["lag_ms"] = 32
        self.assertIsNotNone(split(x, y))
        self.assertIsNone(split(x, y, False))
        y["steps"][1]["action"]["id"] = "left"
        self.assertEqual("right", split(x, y, False)[0]["action"]["id"])
        y["steps"][1]["view"]["cue"] = 3
        self.assertIsNone(split(x, y, False))
        y["start_carry"] = "another"
        with self.assertRaises(ValueError):
            split(x, y)

    def test_pair_integrity_and_exclusions(self):
        a = dict(
            case="A",
            status="win",
            initial="zero",
            game_seed=2,
            policy_seed=4,
            carry="",
            tier=1,
            role="hero",
            player_id="p1",
            ability="a",
            taste="b",
            replica=0,
            log="a.gz",
            success=1,
            evaluated=3,
            signed="one",
            progress=1,
            fee=1,
            loss=1,
            burst=0,
            impact=0,
            decisions=10,
            unexpected=0,
            looked=0,
            actions=0,
        )
        b = dict(a, case="B", status="loss", log="b.gz", success=0)
        self.assertEqual(paired([a, b], "A", "B")[0]["success"], 1)
        for key in [
            "initial",
            "game_seed",
            "policy_seed",
            "carry",
            "tier",
            "role",
            "ability",
            "taste",
            "replica",
        ]:
            with self.assertRaisesRegex(ValueError, key):
                paired([a, dict(b, **{key: "changed"})], "A", "B")
        with self.assertRaises(ValueError):
            paired([a, b, b], "A", "B")
        self.assertEqual([], paired([a, dict(b, status="timeout")], "A", "B"))

    def test_no_materialized_infinite_precision(self):
        rows = [dict(ability="a", taste="b", replica=i, player_id="p" + str(i), x=3) for i in range(9)]
        self.assertIsNone(estimate(rows, "x", 123)["interval95"])
        self.assertIsNone(estimate(rows, "absent", 123)["estimate"])

    def test_unrecognized_projects_return_actionable_static_intake(self):
        meta = dict(
            project="unknown",
            name="Game",
            adapter=None,
            engine_version="4",
            main="game",
            language=[".gd"],
            autoload=[],
            loops=[],
            tests=[],
            rng=[],
            telemetry_candidates=[],
            external_candidates=[],
            scenarios={},
        )
        data = intake(meta)
        self.assertFalse(data["ok"] or data["launched"])
        self.assertIn("new_adapter_required", data["blockers"])
        self.assertFalse(intake(dict(meta, adapter="new", blockers=["transport"]))["ok"])
        self.assertTrue(intake(dict(meta, adapter="new"))["ok"])


if __name__ == "__main__":
    unittest.main()
