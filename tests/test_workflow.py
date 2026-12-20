"""Exercise the actual native game after pausing an automated workflow."""

import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from playtest import ROOT, agent
from playtest.__main__ import arg_parser, invoke
from playtest.common import dump, load
from playtest.workflow import design

GAME = ROOT / "fixtures/relay"


def command(*args):
    with redirect_stderr(StringIO()):
        return invoke(arg_parser().parse_args(list(map(str, args))))


class Workflow(unittest.TestCase):
    def test_controls_and_report_resume_without_duplicate_trials(self):
        with TemporaryDirectory(prefix="interrupted job ") as tmp:
            folder = Path(tmp) / "new study"
            invoke_control = agent.run_controls
            attempted = []

            def stop_on_second(a):
                attempted.append(a.suite)
                if len(attempted) == 2:
                    raise KeyboardInterrupt()
                return invoke_control(a)

            with patch.object(agent, "run_controls", stop_on_second):
                with self.assertRaises(KeyboardInterrupt):
                    command(
                        "play",
                        "--project",
                        GAME,
                        "--id",
                        "transfer",
                        "--out",
                        folder,
                        "--deep",
                        "--controls",
                        "core",
                        "--preset",
                        "smoke",
                        "--workers",
                        2,
                        "--episodes",
                        1,
                    )
            self.assertEqual(attempted, ["memory", "planning"])
            checkpoint = command("status", "--experiment", folder)["workflow"]
            self.assertEqual(
                (checkpoint["phase"], checkpoint["interrupted_at"]),
                ("interrupted", "controls/planning"),
            )
            files = list((folder / "runs").glob("*/*.json.gz")) + list(
                (folder / "controls/agent-memory/runs").glob("*/*.json.gz")
            )
            self.assertEqual(len(files), 24 + 192)
            previous = [p.read_bytes() for p in files]
            result = command("finish", "--experiment", folder, "--workers", 1)
            self.assertEqual(result["workflow"]["attempt"], 2)
            self.assertEqual(result["workflow"]["phase"], "completed")
            self.assertTrue(result["ok"] and result["audit"])
            self.assertEqual(load(folder / "status.json")["reused"], 24)
            self.assertEqual(result["controls"]["memory"]["reused"], 192)
            self.assertEqual(previous, [p.read_bytes() for p in files])
            self.assertEqual(sum(x["done"] for x in result["controls"].values()), 312)
            self.assertEqual(len(result["brief"]["additional_studies"]), 3)
            self.assertTrue(
                all(Path(s["viewer"]).exists() for s in result["brief"]["additional_studies"])
            )
            status = (folder / "status.json").read_bytes()
            checked = command("finish", "--experiment", folder)
            self.assertTrue(checked["previously_complete"] and checked["audit"])
            self.assertEqual(status, (folder / "status.json").read_bytes())
            record = folder / "workflow/request.json"
            changed = load(record)
            changed["plan"]["controls"] = "none"
            dump(record, changed)
            with self.assertRaisesRegex(ValueError, "changed"):
                command("finish", "--experiment", folder)

    def test_main_prefix_resumes_and_recorded_seeds_do_not_change(self):
        with TemporaryDirectory(prefix="native prefix ") as tmp:
            folder = Path(tmp) / "main"
            original = agent.execute

            def pause(path, m, workers, **opts):
                original(path, m, workers, through=1, **opts)
                raise InterruptedError("intentionally paused after one epoch")

            with patch.object(agent, "execute", pause):
                with self.assertRaisesRegex(InterruptedError, "intentionally"):
                    command(
                        "play",
                        "--project",
                        GAME,
                        "--id",
                        "prefix",
                        "--out",
                        folder,
                        "--controls",
                        "none",
                        "--preset",
                        "smoke",
                        "--workers",
                        2,
                    )
            h = command("status", "--experiment", folder)
            self.assertEqual(
                (h["total"], h["pending"], h["workflow"]["interrupted_at"]), (24, 24, "main")
            )
            registry = (folder / "manifest.json").read_bytes()
            a = command("finish", "--experiment", folder, "--workers", 3)
            self.assertEqual(a["brief"]["main"]["episodes"], 48)
            h = command("status", "--experiment", folder)
            self.assertEqual((h["reused"], h["pending"], h["workflow"]["phase"]), (24, 0, "completed"))
            self.assertEqual((folder / "manifest.json").read_bytes(), registry)

    def test_deliberate_budget_change_is_not_continuation(self):
        m = {"plan_hash": "test"}
        self.assertNotEqual(design(m, "memory", True), design(m, "core", True))
        self.assertNotEqual(design(m, "all", True), design(m, "all", False))
        with TemporaryDirectory() as tmp:
            f = Path(tmp) / "explicit"
            f.mkdir()
            dump(f / "manifest.json", m)
            with self.assertRaisesRegex(ValueError, "manually registered"):
                command("finish", "--experiment", f)
