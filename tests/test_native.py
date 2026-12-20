"""Run with python3 -m unittest discover -s tests -v. Uses actual Godot workers."""

import argparse
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from playtest import ROOT, policy, profiles
from playtest.audit import audit
from playtest.bridge import AdapterError, Godot, probe
from playtest.common import dump, load
from playtest.compare import matching
from playtest.controls import run_controls
from playtest.engine import check_run, execute, integrity, manifest, plan_hash, run_one, run_path
from playtest.replay import do_branch, first_diff, replay_once
from playtest.report import build, query
from tools.bench import pair_tests

GAME = ROOT / "fixtures/relay"
C = profiles.config()
PEOPLE = {p["id"]: p for p in profiles.players(C, {"roles": ["pilot"]}, 1)}
P = PEOPLE["usual-arcade-001"]


def trial(g, scenario, settings=None, options=None):
    options = options or {}
    return run_one(
        g,
        P,
        policy.blank(),
        "",
        dict(C, **(settings or {})),
        dict(id=scenario, options=options),
        31911,
        1147,
        1,
        "trial__usual-arcade-001__0001",
    )


class Relay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta = probe(GAME)
        if cls.meta["blockers"]:
            raise ValueError(cls.meta["blockers"])

    def test_unreviewed_project_does_not_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "project.godot").write_text('config_version=5\n[application]\nconfig/name="New"\n')
            meta = probe(path)
            self.assertIsNone(meta["adapter"])
            with self.assertRaises(AdapterError):
                Godot(meta)
            with self.assertRaises(ValueError):
                manifest(path)
            # A known project with an unreviewed foreign side effect is also refused.
            for f in ("project.godot", "relay.gd", "relay.tscn"):
                (path / f).write_bytes((GAME / f).read_bytes())
            with (path / "relay.gd").open("a") as f:
                f.write("\n# Test only. HTTPRequest\n")
            meta = probe(path)
            self.assertIn("relay.gd", meta["blockers"])
            with self.assertRaises(AdapterError):
                Godot(meta)
            self.assertFalse((path / ".godot").exists())

    def test_visibility_and_tastes(self):
        with Godot(self.meta) as g:
            self.assertTrue(Path(g.hello["user"]).is_relative_to(g.path))
            out = pair_tests(g, PEOPLE, 128)
            self.assertTrue(out["hidden"]["passes"])
            self.assertEqual(out["single"]["economy"]["action_counts"], {"1": 128})
            self.assertGreater(out["dual"]["economy"]["action_counts"]["2"], 80)
            self.assertGreater(out["dual"]["arcade"]["action_counts"]["0"], 80)

    def test_determinism_sequential_reset_and_boundaries(self):
        with Godot(self.meta) as g:
            a = trial(g, "signal")
            self.assertTrue(integrity(a))
            for key, value in [
                ("lock", "softlock"),
                ("demo", "demo_end"),
                ("unfinished", "content_end"),
                ("free", "window_end"),
                ("invalid", "input_error"),
            ]:
                b = trial(g, key)
                self.assertEqual(b["status"], value, (key, b["error"]))
            self.assertEqual(trial(g, "signal", dict(step_cap=1))["status"], "budget_steps")
            with mock.patch("playtest.policy.choose", side_effect=ArithmeticError("injected")):
                self.assertEqual(trial(g, "signal")["status"], "policy_error")
            with mock.patch.object(g, "actions", side_effect=AdapterError("injected")):
                self.assertEqual(trial(g, "signal")["status"], "adapter_error")
            z = trial(g, "signal")
            self.assertIsNone(first_diff(a, z))
            self.assertEqual(z["signature"], a["signature"])
            self.assertTrue(replay_once(g, {"config": C}, a, repredict=True)["ok"])
            z["steps"][0]["feedback"]["impact"] += 1
            z["steps"][0]["checksum"] = "different"
            self.assertEqual(first_diff(a, z)["field"], "feedback")

    def test_time_and_process_failures(self):
        for scenario, code, seconds in [("hang", "budget_time", 0.18), ("crash", "game_crash", 5)]:
            with Godot(self.meta) as g:
                t = time.monotonic()
                r = trial(g, scenario, dict(wall_seconds=seconds))
                self.assertEqual(r["status"], code, r["error"])
                self.assertEqual(r["memory_out"], policy.blank())
                self.assertLess(time.monotonic() - t, seconds + 1)
            self.assertFalse(g.path.exists())
        with Godot(self.meta) as g:
            self.assertEqual(trial(g, "single")["status"], "win")

    def test_resume_no_gaps_and_ab_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            params = dict(
                project=GAME,
                preset="smoke",
                epochs=4,
                filters=dict(ability="usual", taste="arcade,economy"),
                scenario="dual",
            )
            dst, m = manifest(**params, out=tmp / "a", exp="resume")
            first = execute(dst, m, 1, through=2, quiet=True)
            self.assertEqual(first["total"], 4)
            self.assertEqual(first["pending"], 4)
            with self.assertRaises(RuntimeError):
                execute(dst, m, 2, start=4, quiet=True)
            done = execute(dst, m, 2, start=3, quiet=True)
            self.assertEqual((done["total"], done["reused"], done["pending"]), (8, 4, 0))
            other, n = manifest(**params, out=tmp / "b", exp="other")
            execute(other, n, 1, quiet=True)
            for p in m["players"]:
                mem = policy.blank()
                carry = ""
                for ep in range(1, 5):
                    a = load(run_path(dst, p["id"], ep))
                    b = load(run_path(other, p["id"], ep))
                    self.assertTrue(check_run(a, m, p, ep, mem, carry))
                    self.assertEqual(a["memory_out"], b["memory_out"])
                    self.assertEqual([s["state"] for s in a["steps"]], [s["state"] for s in b["steps"]])
                    self.assertEqual(a["end_memory"]["version"], ep)
                    mem = a["memory_out"]
                    carry = a["end_carry"]
            self.assertEqual(matching(m, n)[0], "replication")
            n["config"].update(softlock=10)
            n["plan_hash"] = plan_hash(n)
            with self.assertRaises(ValueError):
                matching(m, n)
            build(dst)
            self.assertTrue(audit(dst, True)["ok"])
            before = run_path(dst, m["players"][0]["id"], 1)
            altered = load(before)
            altered["steps"][0]["state"] = "mutated"
            dump(before, altered)
            with self.assertRaises(RuntimeError):
                execute(dst, m, 1, quiet=True)
            with self.assertRaises(ValueError):
                audit(dst, True)

    def test_branch_controls_and_report_do_not_write_main(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst, m = manifest(
                GAME, out=Path(tmp) / "study", exp="check", scenario="dual", filters=dict(id=P["id"])
            )
            execute(dst, m, 1, quiet=True)
            f = run_path(dst, P["id"], 1)
            old = f.read_bytes()
            result = do_branch(dst, m, load(f), 1, self.meta, "different", None, 2)
            self.assertTrue(result["ok"])
            self.assertEqual(result["valid"], 2)
            self.assertEqual(f.read_bytes(), old)
            args = argparse.Namespace(
                experiment=str(dst),
                name="test",
                suite="memory",
                godot=None,
                project=None,
                epoch=None,
                blocks=None,
                players=None,
                workers=1,
                no_report=True,
            )
            q = run_controls(args)
            self.assertEqual(q["summary"]["done"], 8)
            self.assertEqual(run_controls(args)["summary"]["reused"], 8)
            build(dst)
            self.assertTrue(audit(dst, True)["ok"])
            self.assertEqual(f.read_bytes(), old)
            out = query(
                argparse.Namespace(
                    experiment=str(dst),
                    player=P["id"],
                    scene="relay",
                    epoch=1,
                    taste=None,
                    ability=None,
                    limit=1,
                    issue=None,
                )
            )
            self.assertIn("--experiment", out["examples"][0]["replay"])
            self.assertFalse(build(dst, P["id"])["aggregate_refreshed"])

    def test_compact_and_abnormal_denominator(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst, m = manifest(
                GAME,
                out=Path(tmp) / "fault",
                exp="fault",
                scenario="lock",
                filters=dict(id=P["id"]),
                overrides=dict(log="compact"),
            )
            r = execute(dst, m, 1, quiet=True)
            self.assertEqual(r["status"], {"softlock": 2})
            build(dst)
            z = load(dst / "analysis/overview.json")
            self.assertEqual((z["summary"]["finished"], z["summary"]["exceptions"]), (0, 2))
            self.assertIsNone(z["metrics"]["success"]["estimate"])
            self.assertTrue(audit(dst, True)["ok"])


if __name__ == "__main__":
    unittest.main()
