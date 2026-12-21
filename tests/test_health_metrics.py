"""Known answers for the health observables. No engine or private adapter required."""

import math
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

from playtest import profiles
from playtest.common import compact
from playtest.experience import assemble
from playtest.health.metrics import _builds, _gap, archetypes, collect


def run(pid="a", epoch=1, block=0, ability="usual", **changes):
    base = dict(
        player_id=pid,
        epoch=epoch,
        replica=block,
        ability=ability,
        taste="casual",
        run=f"{pid}-run-{epoch}",
        valid=True,
        status="win",
        success=1,
        first_action=1,
        last_step=4,
        inputs=4,
        plays=4,
        n_dominant=4,
        sum_dominant=0,
        dominant=0,
        choices=2,
        fresh=0,
        tier=1,
        limit=3,
        max_stage=2,
        stage_count=2,
        stages=[stage(1, 2), stage(2, 4)],
    )
    return dict(base, **changes)


def stage(district, end, **changes):
    base = dict(
        district=district,
        kind="regular",
        turns=2,
        start=end - 1,
        end=end,
        scene="gate",
        active=2,
        success=1,
        stop="win",
        impact=2,
    )
    return dict(base, **changes)


def player(r):
    return dict(id=r["player_id"], replica=r["replica"], taste=r["taste"], ability=r["ability"])


def case(delta, nth=1, tested=True):
    return dict(round=nth, tested=tested, left=int(delta == 1), right=int(delta == -1), delta=delta)


def table(rows, plan=None, rules=None, strict=None, epochs=None, minimum=6):
    ids = {r["player_id"]: player(r) for r in rows} or {"a": player(run())}
    m = dict(
        config=profiles.config({"thresholds": {"interval_clusters": minimum}}),
        players=list(ids.values()),
        id="test",
        epochs=epochs or max((r["epoch"] for r in rows), default=1),
        preset="pilot",
        plan_hash="test",
    )
    z = dict(mandatory=True, measurement_hash="hash", source_hash="source", project="demo", summary={})
    adapter = SimpleNamespace(experience_rules=lambda manifest: rules or {})
    pairs = dict(planning=plan or {}, mastery={})
    study = dict(
        basis="controls",
        contrast="planning",
        name="test",
        missing=0,
        rounds=1,
        has_page=True,
        net_design=dict(seed=42, min_blocks=minimum, draws=600),
    )
    info = dict(planning=[study] if plan else [], mastery=[])

    def actions(path, person, episodes, *args):
        return (strict or {}).get(person["id"], ({}, {}))

    with (
        patch("playtest.experience.studies", return_value=(pairs, info)),
        patch("playtest.experience.observe.action_data", side_effect=actions),
        patch("playtest.experience.validation.attach"),
    ):
        report = assemble(None, m, z, rows, adapter)
    original = deepcopy(report)
    observed = collect(m, z, rows, report)
    assert original == report
    compact(observed)
    return observed


class Conditions(unittest.TestCase):
    def test_missing_is_not_a_measured_zero_and_unscorable_is_not_forced(self):
        for item in table([]).values():
            self.assertIsNone(item["value"])
            self.assertTrue(item["limitation"])
            self.assertEqual((item["n"], item["people"], item["blocks"]), (0, 0, 0))

        unscored = run(n_dominant=0, sum_dominant=None, dominant=None, n_wait=4, sum_wait=0)
        failed = run("b", valid=False, status="game_crash", last_step=2)
        result = table([unscored, failed])
        self.assertEqual(result["faults"]["value"], 50)
        self.assertEqual(result["faults"]["proof"], ["b", 1, 2])
        self.assertEqual(result["no_decision"]["value"], 100)
        self.assertIsNone(result["no_choice"]["value"])
        self.assertIsNone(result["agency"]["value"])
        self.assertIsNone(result["warning"]["value"])
        self.assertEqual(result["forced"]["value"], 0)
        self.assertEqual(result["challenge"]["n"], 1)
        self.assertEqual(result["challenge"]["value"], 0)
        self.assertIsNone(result["mastery"]["value"])

    def test_pooled_attacks_forced_inputs_and_paid_moves_have_distinct_denominators(self):
        a = run(n_hazard=3, sum_hazard=1, hazard_step=2, n_wait=2, sum_wait=1)
        b = run("b", n_hazard=1, sum_hazard=1, n_self_cost=3, sum_self_cost=1, fee_step=4)
        c = run("c", n_wait=4, sum_wait=1, n_dominant=1, sum_dominant=1, dominant=1)
        result = table([a, b, c])
        self.assertEqual(result["warning"]["value"], 50)
        self.assertEqual(result["warning"]["proof"], ["a", 1, 2])
        self.assertEqual(result["self_cost"]["proof"], ["b", 1, 4])
        for key, n in (("self_cost", 3), ("forced", 6), ("no_choice", 3)):
            self.assertAlmostEqual(result[key]["value"], 100 / 3)
            self.assertEqual(result[key]["n"], n)

    def test_paired_contrast_uses_ties_and_whole_original_blocks(self):
        deltas = [1] * 9 + [-1] + [0] * 62
        config = profiles.config()
        roster = profiles.players(config, {}, 3)
        rows = [
            run(str(i), block=p["replica"], ability=p["ability"], taste=p["taste"])
            for i, p in enumerate(roster)
        ]
        pairs = {str(i): [case(d)] for i, d in enumerate(deltas)}
        item = table(rows, pairs)["planning"]
        self.assertEqual(item["unit"], "pp")
        self.assertFalse(item["low_information"])
        self.assertFalse(item["partial"])
        self.assertEqual(item["details"], dict(gain=9, reverse=1, tied=62, tested=72))
        self.assertAlmostEqual(item["value"], 100 * 8 / 72)
        self.assertEqual((item["n"], item["people"], item["blocks"]), (72, 72, 3))
        self.assertIsNone(item["interval95"])
        self.assertIn("pairs/index.html#contrast=planning", item["link"])
        empty = {"a": [case(1, tested=False)]}
        self.assertIsNone(table([run()], empty)["planning"]["value"])

    def test_gap_matches_taste_block_round_and_requires_actual_planning(self):
        def person(ability, block, taste, cases):
            return dict(
                ability=ability,
                block=block,
                taste=taste,
                id=f"{ability}{block}{taste}",
                pairs=dict(planning=cases),
            )

        rows = [
            person("expert", 1, "a", [case(1), case(-1, 2)]),
            person("usual", 1, "a", [case(0), case(1, 3)]),
            person("expert", 2, "b", [case(1)]),
            person("usual", 2, "b", [case(1)]),
            person("expert", 3, "a", [case(1)]),
            person("usual", 3, "b", [case(-1)]),
        ]
        item = _gap(rows, 2)
        self.assertEqual(item["value"], 50)
        self.assertTrue(item["partial"])
        self.assertTrue(item["low_information"])
        self.assertEqual(item["interval95"], [0, 100])
        self.assertEqual((item["n"], item["people"], item["blocks"]), (2, 4, 2))
        self.assertIsNone(_gap(rows[4:], 2)["value"])
        rows[1]["pairs"]["planning"][0]["tested"] = False
        self.assertIsNone(_gap(rows[:2], 2)["value"])

    def test_payoff_and_choice_keep_identity_weights_and_distinct_strict_definitions(self):
        rows = [run(), run(epoch=2), run("b")]
        rows[1]["stages"][1].update(start=3, end=3)
        rows[0]["stages"][1].update(start=4, end=4)
        rows[2]["stages"][1].update(start=4, end=4)
        strict = {
            "a": ({}, {"a-run-1": [4, 4], "a-run-2": [0, 4]}),
            "b": ({}, {"b-run-1": [0, 4]}),
        }
        result = table(rows, strict=strict)
        self.assertEqual(result["payoff"]["value"], 100)
        self.assertEqual(result["payoff_strict"]["value"], 25)
        self.assertEqual(result["payoff_strict"]["details"]["pooled_numerator"], 1)
        self.assertEqual(result["agency_strict"]["value"], 25)
        self.assertEqual(result["agency_strict"]["n"], 12)
        game = [run()]
        actions = {"a": ({"a-run-1": [[2, 2, 1, 3], [2, 1, 3, 4]]}, {})}
        linked = table(game, strict=actions, rules=dict(mode="multi_rule", event="combo"))
        self.assertEqual(linked["payoff_strict"]["value"], 50)
        triple = table(game, strict=actions, rules=dict(mode="multi"))
        self.assertEqual(triple["payoff_strict"]["value"], 0)

    def test_window_drop_compares_same_people_only_and_prefix_does_not_shift(self):
        rows = [
            run(fresh=9, pair_count=1, familiar=0),
            run(epoch=2, fresh=1, pair_count=2, familiar=0.5),
            run(epoch=3, pair_count=1, familiar=1),
            run("b", fresh=4),
            run("b", epoch=2),
        ]
        result = table(rows)
        self.assertEqual(result["discovery_early"]["value"], 50)
        self.assertEqual(result["discovery_late"]["value"], 0)
        self.assertEqual(result["discovery_change"]["value"], -100)
        self.assertEqual(result["discovery_change"]["n"], 1)
        self.assertAlmostEqual(result["familiar"]["value"], 200 / 3)
        self.assertEqual(result["familiar_late"]["value"], 100)
        for half in (table(rows, epochs=5), table(rows[:2])):
            for key in ("discovery_late", "discovery_change", "familiar_late"):
                self.assertIsNone(half[key]["value"])

    def test_growth_survivors_repeated_loss_and_stage_mix(self):
        a = run(status="loss", cause="spike", success=0)
        b = run(epoch=2, status="loss", cause="spike", success=0)
        a["stages"][1].update(impact=5, turns=3)
        b["stages"][1].update(kind="boss", turns=8, impact=10)
        b["stages"].append(stage(3, 5, success=None, turns=20))
        result = table([a, b], rules=dict(first=1, last=2, kind="regular"))
        self.assertEqual((result["growth"]["value"], result["growth"]["n"]), (100, 1))
        self.assertEqual(result["growth"]["proof"], ["a", 1, 3])
        self.assertEqual((result["friction"]["value"], result["friction"]["n"]), (100, 1))
        self.assertEqual(result["friction"]["proof"], ["a", 2, 4])
        self.assertEqual(result["turns"]["n"], 4)
        self.assertAlmostEqual(result["turns_regular"]["value"], 7 / 3)
        self.assertEqual(result["turns_boss"]["value"], 8)
        self.assertEqual(result["turns_boss"]["proof"], ["a", 2, 3])

    def test_build_entropy_tracks_choices_not_wins(self):
        items = ["a"] * 8 + ["b", "c"]
        one = _builds([run(builds=items)], 6)
        top = one["build_top"]
        self.assertEqual(top["value"], 80)
        self.assertIsNone(top["interval95"])
        self.assertEqual(top["details"]["distribution"][0], dict(method="a", count=8, share=80))
        exact = math.exp(-0.8 * math.log(0.8) - 0.2 * math.log(0.1))
        self.assertAlmostEqual(one["build_effective"]["value"], exact)
        for count in (1, 4, 10):
            uniform = _builds([run(builds=list("abcdefghij"[:count]))], 6)
            self.assertAlmostEqual(uniform["build_effective"]["value"], count)
        self.assertIsNone(_builds([run(build=0.5), run("b", builds=["x"])], 6)["build_top"]["value"])
        diverse = [run(str(i), block=i, builds=["a"] * (i + 1) + ["b"]) for i in range(8)]
        bands = _builds(diverse, 6)
        self.assertEqual(bands, _builds(list(reversed(diverse)), 6))
        self.assertTrue(bands["build_top"]["interval95"])
        self.assertTrue(bands["build_effective"]["interval95"])

    def test_terminal_archetype_exposure_is_classified_per_valid_run(self):
        rows = [
            run(builds=["x"] * 3, deck="one"),
            run(epoch=2, status="stop", success=None, deck="one"),
            run("b", status="loss", success=0, deck="two"),
            run("c"),
            run("d", valid=False, deck="unsupported"),
        ]
        result = archetypes(rows, 6, lambda r: r.get("deck"))
        item = result["archetype_top"]
        self.assertEqual((item["n"], item["people"]), (3, 2))
        self.assertAlmostEqual(item["value"], 200 / 3)
        self.assertEqual(
            item["details"]["distribution"][0],
            dict(method="one", count=2, share=200 / 3, wins=1, finished=1),
        )
        self.assertEqual(
            item["details"]["distribution"][1],
            dict(method="two", count=1, share=100 / 3, wins=0, finished=1),
        )
        self.assertEqual(item["proof"], ["a", 1, 4])
        for metric in result.values():
            d = metric["details"]
            self.assertEqual((d["eligible"], d["total"], d["coverage"]), (3, 4, 75))
        self.assertIsNone(archetypes(rows, 6, lambda r: None)["archetype_effective"]["value"])
        for malformed in ("", [], ["two", "one"]):
            with self.assertRaises(ValueError):
                archetypes(rows, 6, lambda r: malformed)

    def test_sparse_build_labels_do_not_generate_misleading_intervals(self):
        # Every map forces a different label. Standard percentile resamples
        # cannot recreate the fully diverse observed batch reliably.
        rows = [run(str(i), block=i, builds=[str(i)]) for i in range(20)]
        result = _builds(rows, 6)
        self.assertEqual(result["build_effective"]["value"], 20)
        self.assertEqual(result["build_top"]["value"], 5)
        for metric in result.values():
            self.assertIsNone(metric["interval95"])
            self.assertIn("仅保留描述", metric["limitation"])
