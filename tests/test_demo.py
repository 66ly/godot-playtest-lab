"""Regression checks for the offline example and its reproducible public inputs."""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playtest import ROOT
from playtest.bridge import source_files
from playtest.common import files_hash, load
from tools.demo import FIXTURE, REFERENCE, SOURCE_HASH, check_trace, split_report, verify
from tools.window import matched_crossings


class ExternalResources(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in ("src", "href", "action", "srcset") and not (value or "").startswith(
                ("#", "data:")
            ):
                self.links.append(value)


class PublishedExample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = REFERENCE.read_text(encoding="utf-8")
        cls.data = json.loads(split_report(cls.html)[1])

    def test_report_source_is_the_bundled_game(self):
        spec = load(ROOT / "adapters/relay/adapter.json")
        self.assertEqual(files_hash(FIXTURE, source_files(FIXTURE, spec)), SOURCE_HASH)

    def test_numbers_can_be_recovered_without_godot(self):
        stats = verify(self.data)
        self.assertEqual((stats["pairs"], stats["people"], stats["blocks"]), (1440, 288, 12))
        self.assertEqual(stats["wins"], [36, 1278])
        self.assertAlmostEqual(stats["difference"], 0.8625)
        self.assertEqual([round(x * 100, 2) for x in stats["interval"]], [82.08, 90.42])
        missed = [
            gate for runs in self.data["records"] for _, _, run in runs for gate in run if not gate[6]
        ]
        self.assertEqual((len(missed), sum(row[2] == row[5] for row in missed)), (612, 270))

    def test_bundled_data_has_no_text_fields_or_network_dependencies(self):
        parser = ExternalResources()
        parser.feed(self.html)
        self.assertFalse(parser.links)
        self.assertNotRegex(self.html, r"(?i)https?://|@import|fetch\s*\(|xmlhttprequest")
        for sessions in self.data["records"]:
            for world, a, b in sessions:
                self.assertIs(type(world), int)
                self.assertTrue(all(type(x) is int for side in (a, b) for row in side for x in row))

    def test_hidden_gate_rejects_visible_information_and_non_numeric_fields(self):
        for col, value in [(5, 0), (0, "test"), (4, -2), (6, True)]:
            trace = [r.copy() for r in self.data["records"][0][0][1]]
            trace[0][col] = value
            with self.subTest(col=col), self.assertRaises(ValueError):
                check_trace(trace, False)

    def test_timing_comparison_holds_input_target_start_and_latency_equal(self):
        short = [0, 2, 2, 502, 1, 2, 0]
        long = [0, 2, 2, 502, 2, 2, 1]
        self.assertEqual(list(matched_crossings([short], [long])), [(1, (0, 1))])
        for col, value in [(0, 1), (2, 1), (3, 503), (5, 1)]:
            changed = long.copy()
            changed[col] = value
            self.assertFalse(list(matched_crossings([short], [changed])))

    def test_skill_link_finds_this_checkout_without_environment_overrides(self):
        with tempfile.TemporaryDirectory() as folder:
            link = Path(folder) / "example"
            link.symlink_to(ROOT / "skills/godot-playtest-lab", target_is_directory=True)
            env = os.environ.copy()
            env.pop("GODOT_PLAYTEST_LAB", None)
            result = subprocess.check_output(
                [sys.executable, str(link / "scripts/lab.py"), "--root"], cwd=folder, env=env, text=True
            )
            self.assertEqual(Path(result.strip()), ROOT)

    def test_internal_markdown_links(self):
        docs = list(ROOT.glob("*.md")) + list((ROOT / "docs").glob("*.md"))
        docs.extend((ROOT / "demo").glob("*.md"))
        docs.append(ROOT / "skills/godot-playtest-lab/SKILL.md")
        for source in docs:
            for target in re.findall(r"\]\(([^)\n ]+)\)", source.read_text(encoding="utf-8")):
                link = urlsplit(target)
                if link.scheme:
                    continue
                with self.subTest(document=source.name, target=target):
                    dest = (source.parent / unquote(link.path)).resolve() if link.path else source
                    self.assertTrue(dest.is_relative_to(ROOT))
                    self.assertTrue(dest.exists())
                    if link.fragment and dest.suffix == ".md":
                        headings = re.findall(r"(?m)^#{1,6} (.+)$", dest.read_text(encoding="utf-8"))
                        self.assertIn(
                            unquote(link.fragment), [h.lower().replace(" ", "-") for h in headings]
                        )


if __name__ == "__main__":
    unittest.main()
