"""Regression checks for the reusable replication and paired-view commands."""

import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from playtest import ROOT
from playtest.__main__ import arg_parser, invoke
from playtest.catalog import extras, scan
from playtest.common import dump, load
from playtest.engine import execute, manifest, run_path
from playtest.pairs import reversal
from playtest.replicate import aggregate, design
from playtest.report import build

GAME = ROOT / "fixtures/relay"


def command(*args):
    with redirect_stderr(StringIO()):
        return invoke(arg_parser().parse_args(list(map(str, args))))


class Design(unittest.TestCase):
    def test_fixed_horizon_and_fresh_block_seeds(self):
        m = dict(
            assignments=[dict(seeds=[42, 1234], transfer=7700, replication=8888)],
            epochs=2,
            players=[{}, {}],
            plan_hash="xx",
        )
        first = design(m, "check", 8, "both", 1234, 2, [])
        self.assertEqual(first, design(m, "check", 8, "both", 1234, 2, []))
        seeds = {x[0]["transfer"] for x in first["assignments"]}
        self.assertEqual(len(seeds), 8)
        self.assertFalse(seeds.intersection({42, 1234, 7700, 8888}))
        next_plan = design(m, "check", 8, "memory", 1234, 2, list(seeds))
        self.assertFalse(seeds.intersection({x[0]["transfer"] for x in next_plan["assignments"]}))
        self.assertEqual(first["scheduled"], 2 * 8 * 4)
        self.assertEqual(next_plan["scheduled"], 2 * 8 * 2)
        for spec in ((0, 2, []), (1, 3, []), (1, 1, [None])):
            with self.assertRaises(ValueError):
                design(m, "check", spec[0], "memory", 2, spec[1], spec[2])

    def test_replicates_not_extra_people(self):
        def one(i, k, value):
            return dict(
                player_id=str(i),
                replica=i,
                ability="a",
                taste="t",
                round=k,
                differed=True,
                success=value,
                direction=value,
                left_rate=int(value == 1),
                right_rate=int(value == -1),
                contrast="memory",
                progress=value * 0.5,
            )

        rows = [one(1, 1, 1), one(1, 2, -1), one(2, 1, 1), one(2, 2, 1)]
        cfg = dict(min_blocks=6, bootstrap=220, rounds=2)
        effect = aggregate(rows, cfg, 66)
        self.assertEqual(effect["people"], 2)
        self.assertEqual(effect["pairs"], 4)
        self.assertEqual(effect["success"]["mixed"], 1)
        self.assertEqual(effect["success"]["effect"]["estimate"], 0.5)
        self.assertIsNone(effect["success"]["effect"]["interval95"])
        self.assertEqual(effect["success"]["by_round"], [1, 0])
        reversal(rows)
        self.assertEqual([r["both"] for r in rows], [True, True, False, False])
        for r in rows:
            r["left_rate"] = r["right_rate"] = r["success"] = None
        q = aggregate(rows, cfg, 66)
        self.assertEqual(q["success"]["eligible_mixed"], 0)
        self.assertIsNone(q["success"]["effect"]["estimate"])
        self.assertEqual(q["progress"]["effect"]["estimate"], 0.25)

    def test_catalog_is_read_only_and_separates_bad_entry(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertFalse(scan(root)["count"])
            with self.assertRaises(ValueError):
                scan(root, exact=True)
            dump(root / "bad/manifest.json", {"id": "bad"})
            state = scan(root)
            self.assertEqual(state["count"], 0)
            self.assertEqual(len(state["invalid"]), 1)
            self.assertFalse(list(root.glob("**/runs")))


class FreshMaps(unittest.TestCase):
    def test_two_maps_verify_resume_replay_and_index(self):
        with TemporaryDirectory(prefix="agent study ") as temp:
            folder, m = manifest(
                GAME,
                exp="paired",
                out=Path(temp) / "my runs",
                scenario="dual",
                preset="smoke",
                filters={"id": "usual-arcade-001,usual-economy-001"},
            )
            execute(folder, m, workers=1, quiet=True)
            with redirect_stderr(StringIO()):
                build(folder)
            pid = m["players"][0]["id"]
            raw = run_path(folder, pid, 2)
            old = raw.read_bytes()
            base = ["replicate", "--experiment", folder, "--project", GAME, "--name", "rt"]
            plan = command(*base, "--plan-only", "--rounds", "2", "--suite", "both")
            self.assertEqual(plan["scheduled"], 16)
            self.assertFalse((folder / "replicates/rt/runs").exists())
            full = command(*base, "--workers", "2")
            self.assertEqual(full["plan"], plan["hash"])
            self.assertTrue(full["ok"])
            self.assertEqual(full["results"]["memory"]["success"]["effect"]["people"], 2)
            self.assertEqual(full["results"]["memory"]["success"]["effect"]["observations"], 4)
            verified = command(*base, "--verify", "--workers", "1")
            self.assertTrue(verified["verified"])
            self.assertEqual(verified["checksums"], full["checksums"])
            rerun = command(*base, "--workers", 1)
            self.assertEqual(rerun["checksums"], full["checksums"])
            self.assertEqual(load(folder / "replicates/rt/status.json")["reused"], 16)
            with self.assertRaises(ValueError):
                command(*base, "--seed", 100)
            with self.assertRaises(ValueError):
                command(*base, "--rounds", 1)
            args = ["pairs", "--experiment", folder, "--source", "replicates", "--name", "rt"]
            listed = command(*args, "--build")
            self.assertEqual(listed["pairs"], 8)
            entry = Path(listed["entry"])
            self.assertTrue(entry.is_file())
            self.assertTrue(
                all((entry.parent / k).is_file() for k in ("pairs.js", "pairs.css", "cases.js"))
            )
            data = command(*args, "--contrast", "memory", "--player", pid, "--round", 1)
            self.assertEqual(data["matched"], 1)
            row = data["examples"][0]
            self.assertEqual(row["player_id"], pid)
            self.assertIn("'", row["left"]["replay"])
            raw2 = folder / row["left"]["log"]
            answer = command("replay", "--run", raw2, "--project", GAME, "--repredict")
            self.assertTrue(answer["ok"])
            self.assertEqual(raw.read_bytes(), old)
            self.assertEqual(scan(temp, exact=True, project=GAME)["count"], 1)
            self.assertEqual(extras(folder, m)[0]["viewer"], str(entry))
            # Local edits to the chosen action or its evidence must not pass as recorded evidence.
            record = load(raw2)
            record["steps"][0]["action"]["id"] = "invented"
            dump(raw2, record)
            with self.assertRaises(ValueError):
                command(*args, "--contrast", "memory", "--player", pid, "--round", 1)
            with self.assertRaises(ValueError):
                command(*base, "--verify")
            self.assertEqual(raw.read_bytes(), old)
