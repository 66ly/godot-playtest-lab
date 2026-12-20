import csv
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from playtest import ROOT, policy, profiles
from playtest.analysis import retry_issue
from playtest.calibration import calibrate, disjoint, examples, read_feedback
from playtest.common import clean_id, compact, load, stream
from playtest.compare import judge, panels
from playtest.controls import arms, intervention
from playtest.diagnosis import diagnose, evaluate
from playtest.engine import record_events
from playtest.metrics import (
    History,
    competition,
    facts,
    metrics,
    person_metrics,
    semantic_rules,
    signature,
)
from playtest.present import json_script
from playtest.stats import estimate, gain, mean, ratio, slope, write_csv

CFG = profiles.config()
T = CFG["thresholds"]
P = profiles.players(CFG, dict(roles=["pilot"]), 1)[0]


def synthetic_step(title="Blue", effect="keep", warned=True, free=False):
    a = {
        "method": "lift",
        "title": title,
        "kind": "play",
        "id": "open",
        "effect": effect,
        "reference": 0.5,
        "hit": 1,
        "loss": 0,
        "fee": 1,
    }
    u = {
        "phase": "play",
        "stage": 1,
        "turn": 1,
        "scene": "room-" + title,
        "hp": 5,
        "cap": 10,
        "threat": 1,
    }
    d = {
        "memory": 0,
        "chosen": "open",
        "intended": "open",
        "looked": True,
        "expected": dict(loss=int(warned), hit=1),
        "lag_ms": 240,
    }
    y = dict(
        impact=1,
        loss=1,
        attack=1,
        warned=int(warned),
        targets=1,
        rules=["open"],
        stage_result="loss",
        status="loss",
        fee=1,
        forced=not free,
        events=record_events("id", 1, [dict(type="hurt", text="HP −1")]),
    )
    options = [a, dict(a, id="dodge", method="dodge", effect="shield", loss=0)] if free else [a]
    if free:
        a["loss"] = 1
    return dict(action=a, actions=options, decision=d, feedback=y, view=u, origin="Game::example", n=1)


def mock_run(steps, status="win", progress=1.0):
    return dict(
        id="artificial__lab__0001",
        epoch=1,
        scenario={"id": "lab"},
        game_seed=1,
        profile=P,
        steps=steps,
        initial={"stage_limit": 1},
        start_memory=policy.brief(policy.blank()),
        end_memory=policy.brief(policy.blank()),
        status=status,
        progress=progress,
        signature="mock",
        elapsed_ms=1,
        final_meta={},
        error=None,
    )


class Profiles(unittest.TestCase):
    def test_crossing_mixed_traits_and_preregistered_seeds(self):
        p = profiles.players(CFG, {}, 3)
        self.assertEqual(len({x["id"] for x in p}), 72)
        self.assertEqual(len({compact(x["traits"]) for x in p}), 3)
        for x in p:
            self.assertEqual(x["params"], CFG["abilities"][x["ability"]])
        mix = profiles.config(
            {"tastes": {"hybrid": {"mix": {"arcade": 2, "economy": 3}, "label": "混合"}}}
        )
        self.assertEqual(len(profiles.players(mix, {}, 1)), 28)
        self.assertAlmostEqual(
            mix["tastes"]["hybrid"]["weights"][0],
            sum(CFG["tastes"][k]["weights"][0] * t for k, t in [("arcade", 0.4), ("economy", 0.6)]),
        )
        with self.assertRaises(ValueError):
            profiles.config({"tastes": {"x": {"mix": {"casual": -1}}}})
        a = profiles.assignments(CFG, "full", 20, 25)
        self.assertEqual(a, profiles.assignments(CFG, "full", 20, 25))
        values = [i for b in a for i in b["seeds"] + [b["transfer"], b["replication"]]]
        self.assertEqual(len(values), len(set(values)))
        self.assertTrue(set(values).isdisjoint({s for b in a for s in b["policy"]}))
        stream("stats", 1).random()
        self.assertEqual(a, profiles.assignments(CFG, "full", 20, 25))

    def test_clone_and_transfer(self):
        mem = policy.blank()
        first = dict(game_seed=33, start_carry="")
        mem.update(version=7, notes=["test"])
        old = dict(game_seed=55, start_carry="upgraded", memory_out=mem)
        b = dict(transfer=77, replication=88, control=1, seeds=[33, 55])
        forks = {k: intervention(v, old, first, P, b, 2) for k, v in arms("all").items()}
        self.assertEqual(forks["new_keep"]["carry"], forks["new_clear"]["carry"])
        self.assertEqual(forks["new_keep"]["memory"], mem)
        self.assertEqual(forks["new_clear"]["memory"], policy.blank())
        self.assertEqual(forks["new_keep"]["game_seed"], 77)
        self.assertEqual(forks["old_keep"]["game_seed"], 55)
        self.assertEqual(forks["fixed_keep"]["carry"], "")
        self.assertEqual(forks["fixed_clear"]["memory"], policy.blank())
        self.assertEqual(forks["first_keep"]["game_seed"], 33)
        self.assertEqual(forks["hold_keep"]["game_seed"], 88)
        for k in ["new_keep", "new_clear", "deep", "shallow", "attend_3", "attend_16"]:
            self.assertEqual(forks[k]["policy_seed"], forks["deep"]["policy_seed"])
        forks["new_keep"]["memory"]["notes"][0] = "changed"
        self.assertEqual(mem["notes"], ["test"])
        self.assertEqual(forks["old_keep"]["memory"]["notes"], ["test"])
        with self.assertRaises(ValueError):
            intervention(arms("memory")["new_keep"], old, first, P, dict(b, transfer=55), 2)

    def test_competition_and_cosmetic_novelty(self):
        a = synthetic_step()
        v = a["action"]
        b = dict(v, id="duplicate", title="Gold")
        c = dict(v, id="other", effect="other")
        self.assertIsNone(competition([{"effect": "?"}], T))
        self.assertEqual(competition([v], T), competition([v, b], T))
        self.assertAlmostEqual(competition([v, b, c], T)["choices"], 2)
        self.assertEqual(competition([v, dict(c, reference=-100)], T)["choices"], 1)
        f = synthetic_step("Gold")
        self.assertEqual(signature(v, a["feedback"], a["view"]), signature(b, f["feedback"], f["view"]))
        self.assertEqual(semantic_rules(v, a["feedback"]), semantic_rules(b, f["feedback"]))
        h = History()
        z = metrics(mock_run([a]), T, h)[0]
        q = metrics(mock_run([f]), T, h)[0]
        self.assertGreater(z["novelty"], 0)
        self.assertEqual(q["novelty"], 0)
        self.assertNotEqual(
            signature(v, a["feedback"], a["view"]), signature(b, dict(f["feedback"], loss=0), f["view"])
        )

    def test_automatic_win_has_no_skill(self):
        rows = [metrics(mock_run([]), T, History())[0] for _ in range(10)]
        z = person_metrics(rows)
        self.assertEqual(z["success"], 1)
        for k in ["gain", "slope", "gain10", "slope10", "choices", "novelty", "recovery"]:
            self.assertIsNone(z[k], k)
        self.assertFalse(any(x["trigger"] for x in diagnose(rows, P, {}, T, False).values()))

    def test_equal_failures_distinct_cues_and_recovery(self):
        safe = facts(synthetic_step(warned=True, free=True), T)
        blind = facts(synthetic_step(warned=False, free=False), T)
        self.assertEqual(safe["stop"], blind["stop"])
        self.assertEqual(
            (safe["hazard"], safe["unexpected"], safe["avoid"], safe["wait"]), (1, 0, 1, 0)
        )
        self.assertEqual(
            (blind["hazard"], blind["unexpected"], blind["avoid"], blind["wait"]), (0, 1, 0, 1)
        )
        s = synthetic_step(free=True)
        self.assertIsNone(facts(s, T)["self_cost"])
        s["cost_audit"] = dict(amounts=dict(open=1, dodge=1))
        self.assertEqual(facts(s, T)["self_cost"], 0)
        s["cost_audit"]["amounts"]["dodge"] = 0
        self.assertEqual(facts(s, T)["self_cost"], 1)

    def test_no_leakage_from_utility_to_evaluation(self):
        a = synthetic_step()
        b = deepcopy(a)
        b["decision"]["scores"] = [dict(id="open", q=100000, p=0.95)]
        b["decision"]["reason"] = "I must be fun"
        self.assertEqual(facts(a, T), facts(b, T))


class RiskRules(unittest.TestCase):
    def setUp(self):
        self.signals = dict(
            episodes=10,
            plays=45,
            protected=False,
            progress_gain=0,
            novelty_drop=0.4,
            late_choices=1.0,
            late_wait=0.4,
            early_wait=0.1,
            likes_routine=False,
            repeat=0.75,
            pattern_share=0.8,
            scenes=3,
            same_effect=3,
            simple=0.95,
            cost=0.1,
            plan=0.01,
            paired=20,
            errors_seen=5,
            success=0.9,
            loss_rate=0.8,
            cause_share=0.8,
            failed_progress=0.75,
            unexpected=0.55,
            no_cue=0.55,
            avoid=0.2,
            losses=8,
            warning_evidence=0.5,
        )

    def test_conjunction_and_rejection(self):
        # Synthetic positive inputs are checked per diagnostic, never pooled as measured players.
        off = {
            "boredom": [
                dict(likes_routine=True),
                dict(late_wait=0),
                dict(progress_gain=28),
                dict(late_choices=3),
            ],
            "repetition": [
                dict(same_effect=1),
                dict(repeat=0.05),
                dict(scenes=1),
                dict(late_choices=4),
            ],
            "easy": [
                dict(simple=0),
                dict(automatic=True),
                dict(errors_seen=0),
                dict(plan=0.4),
                dict(success=0),
            ],
            "frustration": [
                dict(unexpected=0.01, no_cue=0.01),
                dict(known_fix=True),
                dict(avoid=0.9),
                dict(losses=1),
            ],
        }
        for k, negatives in off.items():
            self.assertTrue(evaluate(self.signals, T)[k]["trigger"], k)
            for d in negatives + [dict(episodes=1), dict(fault=True), dict(protected=True)]:
                self.assertFalse(evaluate(dict(self.signals, **d), T)[k]["trigger"], (k, d))
        self.assertFalse(evaluate(dict(self.signals, plan=None), T)["easy"]["eligible"])
        self.assertFalse(
            evaluate(dict(self.signals, warning_evidence=None), T)["frustration"]["eligible"]
        )

    def test_holdout_not_allowed_to_pick_candidates(self):
        reg = load(ROOT / "config/exploration.json")
        rows = [
            dict(
                tier=2,
                replica=idx % 10 + 10,
                epoch=1,
                limit=8,
                player_id=str(idx),
                status="loss",
                last_step=5,
                stages=[dict(scene="deep", stage=7, success=0, end=5)],
            )
            for idx in range(360)
        ]
        self.assertEqual(retry_issue(rows, reg, ["strategy"]), [])


class Statistics(unittest.TestCase):
    def test_hierarchical_weighting(self):
        r = dict(player_id="p", ability="A", taste="T", replica=0, v=1)
        x = (
            [r] * 500
            + [dict(r, v=0, replica=1, player_id="new")]
            + [dict(r, ability="B", v=0, player_id="q")]
        )
        t = estimate(x, "v", 123)
        self.assertEqual(
            (t["estimate"], t["people"], t["groups"], t["observations"]), (0.25, 3, 2, 502)
        )
        self.assertIsNone(t["interval95"])
        self.assertIsNone(mean([None]))
        self.assertIsNone(ratio(8, 0))
        self.assertIsNone(slope([(1, 0), (2, 1)]))
        self.assertEqual(gain([0.25, 0.5, 0.75, 1]), 50)
        x = [dict(r, replica=i, player_id=str(i), v=int(i % 2 == 0)) for i in range(12)]
        self.assertIsNotNone(estimate(x, "v", 123)["interval95"])
        self.assertEqual(estimate(x, "v", 123), estimate(x, "v", 123))

    def test_blinding_order_and_tie(self):
        panels_list, key = panels([("first", 1, 2), ("second", 3, 4), ("third", 5, 6)], 17)
        self.assertEqual(len(panels_list), 6)
        for k in ("first", "second", "third"):
            self.assertEqual({v["left_is"] for v in key.values() if v["case"] == k}, {"a", "b"})
        result = judge(
            [
                dict(
                    panel=k,
                    choice=(
                        "left"
                        if r["case"] == "second"
                        else "tie"
                        if r["case"] == "third"
                        else ("left" if r["left_is"] == "b" else "right")
                    ),
                )
                for k, r in key.items()
            ],
            key,
        )
        self.assertEqual(result["cases"], dict(first="b", second="order_conflict", third="tie"))

    def test_human_calibration(self):
        f = ROOT / "tests/synthetic.csv"
        with self.assertRaises(ValueError):
            read_feedback(f)
        rows = read_feedback(f, True)
        self.assertEqual(len(rows), 48)
        self.assertLess(len(examples(rows)), 48)
        a = calibrate(f, synthetic=True)
        self.assertEqual(a["status"], "synthetic_check")
        for y in ("participant", "content_a", "content_b"):
            records = [dict(rows[0], split="train"), dict(rows[-1], split="validation")]
            records[-1][y] = records[0][y]
            with self.assertRaises(ValueError):
                disjoint(records)
        self.assertEqual(
            examples([dict(rows[0], preference="tie"), dict(rows[0], preference="neither")]), []
        )
        a = deepcopy(rows)
        for v in a:
            v["fun_a"] = 1
            v["fun_b"] = 7
        self.assertEqual(examples(rows), examples(a))

    def test_offline_embeds_and_exports(self):
        self.assertNotIn("<", json_script({"action": "</script><script>payload</script>"}))
        for x in ["../dir", "a:b", "/dir", "-name"]:
            with self.assertRaises(ValueError):
                clean_id(x)
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "data.csv"
            write_csv(f, [{"step": "=foo()", "value": -1}])
            with f.open(encoding="utf-8-sig") as z:
                row = next(csv.DictReader(z))
            self.assertEqual(row, {"step": "'=foo()", "value": "-1"})


if __name__ == "__main__":
    unittest.main()
