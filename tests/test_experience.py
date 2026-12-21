"""Keep the evidence, grades and missing-data rules consistent in every delivery."""

import csv
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from playtest import ROOT
from playtest.__main__ import arg_parser, invoke
from playtest.common import load, seed
from playtest.experience import FILES, audit_report, briefing, choices
from playtest.experience.estimate import DIMS, bounds, matched, points, single_measure, study_interval
from playtest.experience.observe import BASIS, _bursts, player_facts, timeline
from playtest.experience.pairs import _observations
from playtest.experience.render import export, standalone
from playtest.stats import estimate


def command(*args):
    with redirect_stderr(StringIO()):
        return invoke(arg_parser().parse_args(list(map(str, args))))


def table(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def case(delta, tested=True):
    return dict(delta=delta, left=int(delta > 0), right=int(delta < 0), tested=tested, round=1)


def episode(epoch, success=0, scene="gate", cause="wind", fresh=0):
    status = {1: "win", 0: "loss", None: "end"}[success]
    stage = {
        "success": success,
        "start": 1,
        "end": 1,
        "active": 1,
        "stop": status,
        "impact": 1,
        "scene": scene,
        "district": 1,
    }
    return dict(
        epoch=epoch,
        run=str(epoch),
        valid=True,
        status=status,
        stages=[stage],
        last_step=1,
        plays=1,
        stage_count=1,
        n_dominant=1,
        sum_dominant=0,
        dominant=0,
        success=success,
        tier=1,
        limit=1,
        max_stage=1,
        cause=cause,
        fresh=fresh,
        choices=2,
    )


def facts(rows, **kwargs):
    p = dict(id="runner", ability="basic", taste="careful", replica=1)
    return player_facts(
        None, p, rows, {"mastery": {}, "planning": {}}, dict(BASIS, **kwargs), timeline(len(rows))
    )


class Measurements(unittest.TestCase):
    def test_only_changed_pairs_are_scored_but_all_pairs_count_towards_net(self):
        def sample(deltas, tested=True, available=True):
            players = [
                dict(id=str(i), block=i, pairs={"planning": [case(d, tested)]})
                for i, d in enumerate(deltas)
            ]
            return matched(players, "planning", 4, available)

        diff = [1] * 7 + [-1] * 3 + [0] * 10
        row = sample(diff)
        self.assertEqual(
            (row["score"], row["net"], row["n"], row["denominator"], row["tied"]), (70, 0.2, 20, 10, 10)
        )
        self.assertEqual(sample([1] * 5 + [-1] * 5)["score"], 50)
        self.assertEqual(sample([-1] * 10)["score"], 0)
        self.assertIsNone(sample(diff[1:])["score"])
        self.assertIsNone(sample(diff, False)["score"])
        self.assertIsNone(sample([], available=False)["score"])
        self.assertIsNotNone(row["net_interval95"])

    def test_win_rate_interval_reuses_paired_study_protocol(self):
        players = [
            dict(
                id=str(i),
                ability="basic",
                taste="quick",
                block=i,
                pairs={"planning": [case(1 if i % 3 else -1), case(0)]},
            )
            for i in range(12)
        ]
        study = {"rounds": 2, "net_design": {"seed": 70, "draws": 850, "min_blocks": 4}, "missing": 0}
        expected = [
            dict(
                player_id=p["id"],
                replica=p["block"],
                ability=p["ability"],
                taste=p["taste"],
                success=q["delta"],
            )
            for p in players
            for q in p["pairs"]["planning"]
        ]
        for skill, stream in [(None, 70), ("basic", seed("exploratory", 70, "ability", "basic"))]:
            row = matched(players, "planning", 4, True)
            study_interval(row, players, "planning", study, skill, None)
            fit = estimate(expected, "success", stream, 4, 850)
            self.assertEqual(row["net_interval95"], fit["interval95"])
            self.assertEqual(row["net_design"]["seed"], stream)
        row = matched(players, "planning", 4, True)
        study_interval(row, players, "planning", dict(study, missing=1), None, None)
        self.assertNotIn("net_design", row)

    def test_intervals_use_map_blocks(self):
        self.assertIsNone(bounds([(1, 1)] * 50, 5))
        self.assertIsNone(bounds([(0, 1), (1, 1), (0, 0)], 3))
        blocks = [(i % 2, 1) for i in range(18)]
        self.assertEqual(bounds(blocks, 5), bounds([(a * 9, b * 9) for a, b in blocks], 5))
        self.assertEqual(points(0.2225), 22.3)

    def test_unmatched_or_swapped_results_rejected(self):
        one = dict(
            player_id="runner",
            policy_seed=1,
            game_seed=2,
            role="p",
            tier=1,
            carry=0,
            initial=0,
            ability="a",
            taste="t",
            replica=1,
            memory=1,
            status="win",
            evaluated=1,
        )
        row = dict(
            player_id="runner",
            contrast="planning",
            left="a",
            right="b",
            left_rate=1,
            right_rate=0,
            success=1,
        )
        for change in ({"game_seed": 5}, {"memory": 0}, {"status": "win"}):
            with self.assertRaises(ValueError):
                _observations(
                    [row], {"a": one, "b": dict(dict(one, status="loss"), **change)}, "planning"
                )
        self.assertFalse(_observations([row], {"a": one, "b": dict(one, status="end")}, "planning"))

    def test_equal_weight_per_profile_and_no_score_for_unobserved_outcomes(self):
        p = facts([episode(1), episode(2), episode(3)])
        q = facts([episode(1, 1)])
        z = facts([episode(1, None)])
        self.assertEqual(single_measure([p, q, z], "challenge", 5)["score"], 50)
        for k in ("challenge", "friction", "payoff", "discovery", "return"):
            self.assertIsNone(single_measure([z], k, 5)["score"])
        self.assertEqual(single_measure([q], "challenge", 5)["score"], 0)
        self.assertEqual(p["counts"]["friction"], [2, 2])

    def test_same_scene_and_cause_and_first_failure_return(self):
        rows = [
            episode(1),
            episode(2, scene="other"),
            episode(3, cause="glare"),
            episode(4),
            episode(5),
        ]
        p = facts(rows, last_scene="gate")
        self.assertEqual(p["counts"]["friction"], [2, 4])
        self.assertEqual(p["returns"], [1])
        rows[0] = episode(1, 1)
        self.assertEqual(facts(rows, last_scene="gate")["returns"], [])

    def test_no_credit_for_an_initial_run_or_missing_logs(self):
        rows = [episode(1, fresh=7), episode(2, fresh=2), episode(3), episode(4, fresh=4)]
        rows[3]["valid"] = False
        p = facts(rows)
        self.assertEqual(p["counts"]["discovery"], [1, 2])
        self.assertEqual(p["excluded"], 1)
        self.assertEqual(p["windows"][0]["eligible"], 0)
        self.assertEqual(timeline(1), [(1, 1)])
        self.assertEqual(timeline(12), [(1, 1), (2, 5), (6, 10), (11, 12)])
        for n in range(1, 45):
            self.assertEqual(
                [i for a, b in timeline(n) for i in range(a, b + 1)], list(range(1, n + 1))
            )

    def test_growth_requires_matching_stages_inside_one_attempt(self):
        rows = [episode(1), episode(2)]
        stages = rows[0]["stages"]
        stages.extend(
            [
                dict(stages[0], start=2, end=2, district=2, impact=3),
                dict(stages[0], start=3, end=3, district=2, impact=5),
            ]
        )
        self.assertEqual(facts(rows, first=1, last=2)["growth"], [[1, 4]])
        self.assertEqual(facts(rows, first=1, last=2, kind="other")["growth"], [])

    def test_burst_requires_evidence_in_the_same_action(self):
        def step(i, impact, targets, rules, chain=False):
            events = [{"event": {"type": "link"}}] if chain else []
            return dict(
                n=i,
                action={"kind": "play", "preview": 20},
                feedback=dict(impact=impact, targets=targets, rules=rules, events=events),
            )

        steps = [
            step(1, 0, 6, ["x"], True),
            step(2, 1, 3, []),
            step(3, 1, 1, ["x"], True),
            step(4, 2, 2, ["x"]),
        ]
        stage = dict(start=1, end=4, active=4)
        rules = dict(BASIS, mode="multi_rule", event="link")
        self.assertEqual(_bursts(dict(steps=steps), [stage], rules), [[2, 1, 4, 4]])
        steps[-1] = step(4, 2, 3, ["x"], True)
        self.assertEqual(_bursts(dict(steps=steps), [stage], rules), [[3, 3, 4, 4]])
        del steps[-1]["feedback"]["targets"]
        self.assertEqual(_bursts(dict(steps=steps), [stage], rules), [None])

    def test_replay_choices_are_simulated_not_human(self):
        data = {"mandatory": True, "retention": {"observed": {"continue": 3, "stop": 2}}}
        self.assertIsNone(choices(data))
        data["mandatory"] = False
        self.assertEqual(choices(data)["rate"], 0.6)
        self.assertIsNone(single_measure([], "return", 2)["score"])
        self.assertFalse(briefing(Path("."), {})["available"])


class NativeDelivery(unittest.TestCase):
    def test_all_formats_and_rebuild_from_saved_logs(self):
        with TemporaryDirectory(prefix="score report ") as tmp:
            folder = Path(tmp).resolve() / "run"
            result = command(
                "play",
                "--project",
                ROOT / "fixtures/relay",
                "--preset",
                "smoke",
                "--controls",
                "core",
                "--deep",
                "--workers",
                2,
                "--out",
                folder,
                "--id",
                "cards",
            )
            self.assertTrue(result["ok"] and result["audit"])
            brief = result["brief"]["experience"]
            self.assertTrue(brief["available"])
            self.assertFalse(brief["human_calibration"])
            self.assertEqual(brief["model"], "experience-2")
            self.assertEqual(brief["benchmark"]["status"], "insufficient")
            self.assertEqual(brief["predictions"]["status"], "unvalidated")
            self.assertEqual(brief["behavior"]["planning"]["unit"], "pp")
            self.assertIsNone(brief["behavior"]["return"]["value"])
            self.assertTrue(all(row["score"] is None for row in brief["scores"].values()))
            self.assertEqual(len(table(folder / FILES["validation"])), 4)
            self.assertNotIn("模拟得分", table(folder / FILES["scores"])[0])
            self.assertIn("额外规划的收益", brief["gaps"])
            self.assertIn("局内成长", brief["gaps"])
            for k, v in FILES.items():
                self.assertEqual(Path(brief["files"][k]), folder / v)
                self.assertTrue((folder / v).is_file())
            scores = load(folder / FILES["data"])
            self.assertEqual(scores["groups"][0]["scores"], brief["scores"])
            self.assertEqual(set(brief["scores"]), set(DIMS))
            self.assertIsNone(brief["scores"]["return"]["score"])
            self.assertIsNone(brief["scores"]["planning"]["score"])
            self.assertTrue(scores["studies"]["mastery"][0]["has_page"])
            self.assertEqual(len(table(folder / FILES["scores"])), 8)
            self.assertEqual(len(table(folder / FILES["groups"])), 35)
            self.assertEqual(len(table(folder / FILES["players"])), 24)
            self.assertEqual(len(table(folder / FILES["windows"])), 35 * scores["epochs"])
            self.assertTrue(all(p["advice"] for p in scores["players"].values()))
            overview = load(folder / "analysis/overview.json")
            self.assertEqual(audit_report(folder, overview)["groups"], 35)
            for item in ("index.html", "SUMMARY.md", "experience.html"):
                body = (folder / "report" / item).read_text()
                self.assertNotIn("模拟分", body)
                for heading in ("模拟行为", "同类游戏基准", "真人体验预测"):
                    self.assertIn(heading, body)
                for label in DIMS.values():
                    self.assertIn(label, body)
                self.assertIn(brief["findings"][0]["title"], body)
            previous = {p: p.stat().st_mtime_ns for p in folder.glob("runs/*/*.json.gz")}
            for damaged in (FILES["scores"], "report/data/experience.js", FILES["page"]):
                dest = folder / damaged
                before = dest.read_bytes()
                dest.write_bytes(before + b"changed")
                with self.assertRaises(ValueError):
                    audit_report(folder, overview)
                dest.write_bytes(before)
            (folder / FILES["windows"]).unlink()
            self.assertFalse(briefing(folder, overview)["available"])
            command("finish", "--experiment", folder)
            self.assertTrue((folder / FILES["windows"]).exists())
            (folder / FILES["page"]).unlink()
            command("finish", "--experiment", folder)
            self.assertTrue((folder / FILES["page"]).is_file())
            self.assertEqual(previous, {p: p.stat().st_mtime_ns for p in previous})
            person = next(iter(scores["players"]))
            command("report", "--experiment", folder, "--player", person)
            self.assertIn(
                "experience.html?player=" + person,
                (folder / ("report/players/" + person + ".html")).read_text(),
            )
            rep = command(
                "replicate",
                "--experiment",
                folder,
                "--name",
                "extra",
                "--rounds",
                1,
                "--suite",
                "both",
                "--workers",
                2,
            )
            self.assertTrue(rep["ok"])
            latter = load(folder / FILES["data"])
            self.assertEqual(latter["studies"]["mastery"][0]["name"], "extra")
            primary = latter["groups"][0]["scores"]["mastery"]
            spec = load(folder / "replicates/extra/plan.json")
            self.assertEqual(primary["net_design"]["draws"], spec["bootstrap"])
            self.assertEqual(
                primary["net_interval95"], rep["results"]["memory"]["success"]["effect"]["interval95"]
            )
            self.assertEqual(
                command("brief", "--experiment", folder)["experience"]["scores"],
                latter["groups"][0]["scores"],
            )
            scores["groups"][0]["label"] = "=1+1"
            scores["project"] = "<script>unexpected()</script>"
            self.assertNotIn(scores["project"], standalone(scores))
            export(folder, scores)
            self.assertEqual(table(folder / FILES["groups"])[0]["分组"], "'=1+1")

    def test_export_rules_reject_self_and_survive_a_rebuild(self):
        with TemporaryDirectory(prefix="bench ") as tmp:
            folder = Path(tmp).resolve() / "run"
            command(
                "play",
                "--project",
                ROOT / "fixtures/relay",
                "--preset",
                "smoke",
                "--controls",
                "none",
                "--deep",
                "--workers",
                2,
                "--out",
                folder,
                "--id",
                "peers",
            )
            ref = folder.parent / "one.json"
            scope = (
                "--experiment",
                folder,
                "--game",
                "example",
                "--genre",
                "timing",
                "--protocol",
                "cue-v1",
                "--content",
                "main",
            )
            command("reference", *scope, "--out", ref)
            content = ref.read_text()
            self.assertNotIn(str(folder), content)
            self.assertNotIn("player_id", content)
            self.assertNotIn("project", content)
            with self.assertRaises(ValueError):
                command("reference", *scope, "--out", ref)
            result = command("validate", *scope, "--peers", ref)
            self.assertEqual(result["benchmark"]["excluded"]["self"], 1)
            self.assertEqual(result["benchmark"]["eligible"], 0)
            command("report", "--experiment", folder, "--all")
            brief = command("brief", "--experiment", folder)
            self.assertEqual(brief["experience"]["benchmark"], result["benchmark"])
            self.assertTrue(command("audit", "--experiment", folder)["ok"])
            command("validate", "--experiment", folder, "--clear")
            self.assertEqual(
                command("brief", "--experiment", folder)["experience"]["benchmark"]["provided"], 0
            )
