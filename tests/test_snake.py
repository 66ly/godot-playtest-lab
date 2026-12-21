"""Replay the public Snake example through the same Godot worker as the CLI."""

import unittest

from playtest import ROOT
from playtest.bridge import Godot, probe


class Snake(unittest.TestCase):
    def test_lookahead_cannot_see_the_next_spawn(self):
        with Godot(probe(ROOT / "fixtures/snake")) as g:
            observations, fruit = [], []
            for seed in (117, 185):
                g.reset({"id": "orchard"}, seed, {})
                view = g.observe("player")
                options = g.actions(view)
                plans = g.plan([a["id"] for a in options], 8)
                observations.append((view, options, plans))
                self.assertEqual(g.step("ahead", {})["impact"], 1)
                next_view = g.observe("player")
                self.assertEqual(len(next_view["body"]), 5)
                fruit.append(next_view["fruit"])
            self.assertEqual(*observations)
            self.assertNotEqual(*fruit)

    def test_move_29_and_last_turn_forecast(self):
        # Pilot, usual-strategy-002, run 5. Reuse the recorded first 28 inputs.
        keys = {"R": "right", "A": "ahead", "L": "left"}
        with Godot(probe(ROOT / "fixtures/snake")) as g:
            for turn in ("ahead", "right"):
                g.reset({"id": "orchard"}, 94528, {})
                for key in "RARAARRALRRLAALAAALLARRLLRRA":
                    self.assertEqual(g.step(keys[key], {})["status"], "")
                self.assertEqual(g.observe("player")["turn"], 29)
                outcome = g.step(turn, {})
                if turn == "ahead":
                    self.assertEqual(outcome["cause"], "撞墙")
            self.assertEqual(outcome["after"]["score"], 4)
            view = g.observe("player")
            self.assertEqual((view["fruit"], view["moves_left"]), ([2, 6], 7))
            self.assertEqual([a["id"] for a in g.actions(view) if not a["loss"]], ["ahead"])
            for key in "ARAAAA":
                result = g.step(keys[key], {})
                self.assertEqual(result["status"], "")
            self.assertTrue(all(a["loss"] for a in g.actions(g.observe("player"))))
            self.assertEqual(g.step("ahead", {})["cause"], "步数用尽")
