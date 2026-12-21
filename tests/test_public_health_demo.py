"""The public example is a closed, aggregate-only report about the fixture."""

import re
import unittest
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory

from playtest import ROOT
from playtest.common import digest, dump, load
from tools.health_demo import DEST, TARGETS, public_example


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.links = []
        self.sources = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "id" in values:
            self.ids.add(values["id"])
        if "href" in values:
            self.links.append(values["href"])
        if "src" in values:
            self.sources.append(values["src"])


class Example(unittest.TestCase):
    def test_aggregate_example_is_standalone(self):
        doc = DEST.read_text(encoding="utf-8")
        links = Links()
        links.feed(doc)
        self.assertFalse(links.sources)
        self.assertIn("#cohorts", links.links)
        for link in links.links:
            self.assertTrue(link.startswith("#") and link[1:] in links.ids)
        for expected in (
            "1,440",
            "87.5%",
            "单局失败率 87.5%",
            "+6.25 个百分点",
            "试验组独赢 33 对，对照组独赢 15 对，另有 240 对结果相同",
            "16.67%",
        ):
            self.assertIn(expected, doc)
        self.assertEqual(len(re.findall('class="cohort"', doc)), 10)
        self.assertNotRegex(doc, r"(?:file:|@\w+\.|[a-z]+-[a-z]+-\d{3}\b)")
        profile = load(ROOT / "templates/snake-health.json")
        self.assertEqual(digest(profile), TARGETS)
        self.assertEqual(
            {i for i in links.ids if i.startswith("goal-")},
            {"goal-" + g["metric"] for g in profile["checks"]},
        )

    def test_example_tool_refuses_other_projects_before_loading_observations(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            dump(folder / "manifest.json", {"source": {"adapter": "other"}})
            with self.assertRaisesRegex(ValueError, "Only the registered public Snake"):
                public_example(folder)
