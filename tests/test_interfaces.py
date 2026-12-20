"""The skill is callable from a game directory. Text search stays traceable."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

from playtest import ROOT
from playtest.archive import snapshot
from playtest.bridge import Godot, probe
from playtest.common import load
from playtest.compare import judge, panels
from playtest.engine import execute, manifest, run_path, verify_version
from playtest.events import examine, packets
from playtest.onboard import doctor, scaffold
from playtest.replay import replay_once
from playtest.report import build


class Connection(unittest.TestCase):
    def test_skill_entry_keeps_caller_directory(self):
        entry = ROOT / "skills/godot-playtest-lab/scripts/lab.py"
        base = ROOT / "fixtures/relay"
        env = dict(os.environ, GODOT_PLAYTEST_LAB=str(ROOT))

        def run(*args):
            return subprocess.check_output(
                [sys.executable, str(entry), *args], cwd=base, env=env, text=True
            )

        self.assertEqual(Path(run("--root").strip()), ROOT.resolve())
        x = json.loads(run("inspect", "--project", ".", "--brief"))
        self.assertEqual(x["adapter"], "relay")
        self.assertEqual(Path(x["project"]).resolve(), base.resolve())

    def test_draft_does_not_register_or_modify_game(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "new game"
            draft = Path(t) / "output"
            p.mkdir()
            f = p / "project.godot"
            data = 'config_version=5\n[application]\nconfig/name="Fresh"\n'
            f.write_text(data)
            a = Namespace(name="unique_test_draft", project=p, out=draft, godot=None)
            r = scaffold(a)
            self.assertFalse(r["registered"] or r["launched"])
            self.assertEqual(r["state"], "draft_only")
            self.assertTrue((draft / "pt_adapter.gd").is_file())
            self.assertIsNone(probe(p)["adapter"])
            self.assertEqual(list(p.iterdir()), [f])
            self.assertEqual(f.read_text(), data)
            with self.assertRaises(ValueError):
                scaffold(a)
            a.out = p / "modify"
            with self.assertRaises(ValueError):
                scaffold(a)
            a.out = ROOT / "adapters" / "modify"
            with self.assertRaises(ValueError):
                scaffold(a)
            a.out = Path(t) / "bad"
            a.name = "../game"
            with self.assertRaises(ValueError):
                scaffold(a)
            self.assertEqual(list(p.iterdir()), [f])

    def test_doctor_prefix_uses_native_reset(self):
        a = Namespace(
            project=ROOT / "fixtures/relay",
            godot=None,
            adapter="relay",
            steps=2,
            seed=9143,
            scenario="signal",
            config=None,
        )
        r = doctor(a)
        self.assertTrue(r["ok"])
        self.assertEqual((r["steps"], r["terminal"]), (2, "budget_steps"))
        self.assertIsNone(r["first_difference_reset"])
        self.assertIsNone(r["first_difference_restart"])

    def test_blind_vote_integrity(self):
        rows, key = panels([("X", {"value": 1}, {"value": 2})], 1491)
        ids = [v["panel"] for v in rows]
        left = [dict(panel=i, choice="left") for i in ids]
        self.assertEqual(judge(left, key)["cases"]["X"], "order_conflict")
        self.assertEqual(judge(left[:1], key)["cases"]["X"], "missing")
        with self.assertRaises(ValueError):
            judge(left + left[:1], key)
        with self.assertRaises(ValueError):
            judge([dict(panel="not-a-panel", choice="left")], key)

    def test_packets_are_data_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            target = p / "report/data/player.js"
            target.parent.mkdir(parents=True)
            index = dict(episodes=[{}])
            packet = b'window.TRACES=["abc"]'
            target.write_bytes(packet)
            index["reader_hash"] = hashlib.sha256(packet).hexdigest()
            self.assertEqual(packets(p, "player", index), ["abc"])
            target.write_bytes(packet + b";alert()")
            with self.assertRaises(ValueError):
                packets(p, "player", index)
            index["reader_hash"] = hashlib.sha256(target.read_bytes()).hexdigest()
            with self.assertRaises(ValueError):
                packets(p, "player", index)
            with self.assertRaises(ValueError):
                packets(p, "../anything", index)


class EventQueries(unittest.TestCase):
    """Build one real two-episode archive. No user projects or saved runs needed."""

    pid = "usual-arcade-001"

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name).resolve()
        cls.project = ROOT / "fixtures/relay"
        cls.path, cls.m = manifest(
            cls.project,
            exp="event-probe",
            out=cls.root / "batch",
            scenario="signal",
            filters={"id": cls.pid},
        )
        execute(cls.path, cls.m, 1, quiet=True)
        build(cls.path)
        cls.runs = [load(run_path(cls.path, cls.pid, ep)) for ep in (1, 2)]

    def events(self, **overrides):
        filters = dict(
            experiment=str(self.path),
            player=self.pid,
            epoch=None,
            scene=None,
            turn=None,
            taste=None,
            ability=None,
            text=None,
            action=None,
            event=None,
            limit=1,
        )
        return examine(Namespace(**{**filters, **overrides}))

    def test_event_identity_and_html_location(self):
        result = self.events(epoch=1, scene="relay", turn=2, event="gate")
        self.assertEqual(result["matched_events"], 1)
        example = result["examples"][0]
        step = self.runs[0]["steps"][1]
        recorded = step["feedback"]["events"][0]
        self.assertEqual(example["event_id"], recorded["id"])
        self.assertEqual(example["event"], recorded["event"])
        self.assertEqual(example["origin"], step["origin"])
        page, anchor = example["html"].rsplit("#", 1)
        self.assertTrue(Path(page).is_file())
        self.assertEqual(anchor, "e=1&d=2&ev=1")
        self.assertIn(example["run"], example["replay"])

    def test_example_limit_does_not_truncate_counts(self):
        result = self.events(event="gate")
        seen = sum(len(run["steps"]) for run in self.runs)
        self.assertEqual((result["matched_people"], result["matched_episodes"]), (1, 2))
        self.assertEqual(result["matched_decisions"], seen)
        self.assertEqual(result["matched_events"], seen)
        self.assertEqual(len(result["examples"]), 1)
        self.assertEqual(result["omitted"], seen - 1)

    def test_absent_event_differs_from_no_exposure(self):
        absent = self.events(event="not-a-gate")
        unseen = self.events(scene="never-visited")
        self.assertEqual((absent["observed_episodes"], unseen["observed_episodes"]), (2, 0))
        for result in (absent, unseen):
            self.assertEqual(result["matched_events"], 0)
            self.assertEqual(result["examples"], [])

    def test_text_and_action_filters_are_case_insensitive(self):
        step = self.runs[0]["steps"][0]
        text = step["feedback"]["events"][0]["event"]["text"]
        result = self.events(text=text.swapcase(), action=step["action"]["title"], turn=1, epoch=1)
        self.assertEqual(result["matched_events"], 1)
        self.assertEqual(self.events(action="not-present")["observed_episodes"], 0)

    def test_invalid_requested_slice_is_an_error(self):
        for change in (
            dict(epoch=0),
            dict(epoch=3),
            dict(limit=0),
            dict(limit=1001),
            dict(player="nobody"),
        ):
            with self.subTest(case=change), self.assertRaises(ValueError):
                self.events(**change)

    def test_archived_rules_reproduce_both_episodes(self):
        with patch("playtest.archive.ROOT", self.root), patch("playtest.engine.ROOT", self.root):
            archive = snapshot(self.project)
            self.assertEqual(archive["source_hash"], self.m["source"]["source_hash"])
            meta = verify_version(self.m, "@frozen")
            with Godot(meta) as g:
                for run in self.runs:
                    self.assertTrue(replay_once(g, self.m, run, repredict=True)["ok"])
            copied = Path(archive["folder"]) / "relay.gd"
            copied.write_text(copied.read_text() + "\n# changed\n")
            with self.assertRaises(ValueError):
                verify_version(self.m, "@frozen")


if __name__ == "__main__":
    unittest.main()
