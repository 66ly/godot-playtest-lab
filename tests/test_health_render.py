"""The offline page, text report and spreadsheet should explain the same goals."""

import base64
import csv
import hashlib
import re
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

from playtest.health.render import COLUMNS, local_link, range_plot, save


def sample_report():
    checks = []
    for k, (name, metric, status, value, interval, unit, low, high, target) in enumerate(
        [
            (
                "提前规划能提高获胜机会吗？",
                "前瞻带来的胜率差",
                "fail",
                -1.23,
                [-2, 0],
                "pp",
                3,
                None,
                "至少 3 个百分点",
            ),
            ("胜负是否过于集中？", "单局失败率", "watch", 48, [45, 55], "%", 33, 50, "33% 到 50%"),
            (
                "是否经历了足够多的挑战？",
                "阶段平均回合数",
                "pass",
                3.4,
                [3.1, 4.2],
                "回合",
                3,
                5,
                "3 到 5 回合",
            ),
            (
                "熟悉规则后还有新互动吗？",
                "末段重玩的新互动占比",
                "unknown",
                None,
                None,
                "%",
                40,
                None,
                "至少 40%",
            ),
        ]
    ):
        checks.append(
            dict(
                id=f"test-{k}",
                name=name,
                dimension=["策略深度", "挑战曲线", "挑战曲线", "内容寿命"][k],
                audience="普通组" if k == 0 else "全部玩家",
                status=status,
                critical=k == 0,
                priority=["P0", "P1", "", ""][k],
                metric=dict(
                    name=metric,
                    value=value,
                    interval95=interval,
                    unit=unit,
                    people=24,
                    n=96,
                    blocks=7,
                    proof=["sample_1", 3, 7] if k == 1 else None,
                    basis="保留所有配对中的同胜同败。" if k == 0 else "按种子块重采样。",
                    limitation="只有第一局，没有重玩记录。" if k == 3 else "不含真人试玩。",
                ),
                min=low,
                max=high,
                target=target,
                reason="区间完全低于设计目标。" if k == 0 else "参考指标构成。",
                alternative="难度也会影响结果。",
                action="只调整预览提示，再对比相同开局。",
                verify="检查各组的胜率变化。",
            )
        )
    checks[0]["metric"]["link"] = (
        "../controls/main/pairs/index.html#contrast=planning&player=sample_1&round=1"
    )
    checks[2]["metric"]["details"] = dict(quantiles={"p10": 1, "p50": 3, "p90": 5})
    return dict(
        version="health-1",
        id="demo",
        project="果园",
        preset="small",
        source="0123456789abcdef",
        summary=dict(players=24, runs=96),
        profile=dict(
            name="回合制解谜", description="测试解谜和规划的机会。", origin="暂定目标，允许调整。"
        ),
        overall=dict(
            status="fail",
            coverage=75,
            attainment=25,
            measured=3,
            total=4,
            passed=1,
            failed=1,
            watch=1,
            unknown=1,
            blocked=True,
        ),
        checks=checks,
        priorities=["test-0", "test-1"],
        gaps=["需要更多重玩记录。"],
        context=["固定局数不代表真人偏好。"],
        experiments=[
            dict(
                name="预览范围",
                summary="只提前显示一个目标。",
                limitation="仅覆盖第一关。",
                action="加入新的地图。",
                link="players/sample_1.html#e=3&d=7",
            )
        ],
        files=dict(
            page="report/health.html",
            markdown="report/HEALTH.md",
            csv="analysis/health.csv",
            data="analysis/health.json",
            targets="analysis/health-targets.json",
        ),
    )


class PageAudit(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []
        self.tags = []
        self.ids = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        for key, value in attrs:
            if key == "href":
                self.hrefs.append(value)
            if key == "id":
                self.ids.append(value)
            if key == "src" or key.startswith("on"):
                raise AssertionError((key, value))


class Dashboard(unittest.TestCase):
    def make(self, report):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            save(folder, report)
            html = (folder / "report/health.html").read_text(encoding="utf-8")
            md = (folder / "report/HEALTH.md").read_text(encoding="utf-8")
            with (folder / "analysis/health.csv").open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
        audit = PageAudit()
        audit.feed(html)
        self.assertEqual(len(audit.ids), len(set(audit.ids)))
        self.assertEqual(audit.tags.count("script"), 1)
        script = re.search(r"<script>(.*?)</script>", html, re.S)[1]
        self.assertIn(
            "sha256-" + base64.b64encode(hashlib.sha256(script.encode()).digest()).decode(), html
        )
        self.assertTrue(all(uri.startswith("#") or local_link(uri) for uri in audit.hrefs))
        return html, md, rows, audit

    def test_all_goals_count_and_evidence_works(self):
        report = sample_report()
        html, md, rows, audit = self.make(report)
        for output in html, md:
            for phrase in (
                "25%",
                "75%",
                "硬性目标未达标",
                "-1.23 个百分点",
                "需要更多重玩记录。",
                "只提前显示一个目标。",
                "只有第一局，没有重玩记录。",
                "../analysis/health-targets.json",
            ):
                self.assertIn(phrase, output)
        self.assertIn("players/sample_1.html#e=3&d=7", audit.hrefs)
        self.assertIn(report["checks"][0]["metric"]["link"], audit.hrefs)
        self.assertTrue(all(x[1:] in audit.ids for x in audit.hrefs if x.startswith("#")))
        self.assertIn("中位数 3", html)
        self.assertEqual(audit.tags.count("details"), 4)
        self.assertEqual(len(rows), 4)
        self.assertEqual(list(rows[0]), list(COLUMNS))
        self.assertEqual(rows[0]["数值"], "-1.23")
        self.assertEqual(rows[0]["优先级"], "P0")
        self.assertEqual(rows[3]["数值"], "")
        self.assertEqual(rows[3]["判断"], "证据不足")
        self.assertIn("players/sample_1.html#e=3&d=7", rows[1][COLUMNS[-1]])

    def test_inconclusive_is_not_zero(self):
        report = sample_report()
        report.update(priorities=[], checks=report["checks"][-1:], experiments=[])
        report["overall"].update(
            status="unknown",
            blocked=False,
            attainment=None,
            coverage=0,
            total=1,
            passed=0,
            failed=0,
            watch=0,
            unknown=1,
            measured=0,
        )
        html, md, rows, _ = self.make(report)
        for out in html, md:
            self.assertIn("暂时无法判断", out)
            self.assertNotIn("先看这几项", out)
            self.assertNotIn("None", out)
            self.assertIn("—", out)
        self.assertIn("目标达成度　—", html)
        self.assertEqual(len(rows), 1)

    def test_low_coverage_is_prominent_and_unassigned_metrics_remain_descriptive(self):
        report = sample_report()
        report["overall"].update(
            status="watch",
            blocked=False,
            attainment=25,
            coverage=25,
            measured=1,
            failed=0,
            watch=0,
            unknown=3,
        )
        report["priorities"] = []
        for c in report["checks"][:2]:
            c.update(status="unknown", priority="")
        observed = report["checks"][2]["metric"]
        report["measurements"] = {
            "test-2": observed,
            "bonus": dict(observed, name="额外观测"),
            "unused": dict(observed, name="无数据项目", value=None),
        }
        html, md, rows, _ = self.make(report)
        hero = html.split('<section class="hero">')[1].split("</section>")[0]
        self.assertNotIn("目标达成度", hero)
        self.assertIn("3 / 4", hero)
        self.assertIn("其余观测 · 1 项", html)
        self.assertEqual(len(rows), 4)
        for out in html, md:
            self.assertIn("请先补足证据", out)
            self.assertIn("指标编号", out)
            self.assertIn("额外观测", out)
            self.assertNotIn("无数据项目", out)

    def test_untrusted_text_and_links(self):
        report = sample_report()
        payload = '</script><img src="evil" onerror="bad()">|[x](javascript:foo)'
        report["profile"]["name"] = report["project"] = payload
        report["checks"][0].update(
            name=payload, dimension=payload, action="  =COUNTA(1,2)", verify="@bad"
        )
        report["checks"][0]["metric"]["link"] = "javascript:foo"
        report["experiments"][0]["link"] = "//example.org/c.svg"
        html, md, rows, audit = self.make(report)
        self.assertNotIn("img", audit.tags)
        self.assertNotIn("<img", html)
        self.assertNotIn("[x](", md)
        self.assertNotIn("<img", md)
        self.assertTrue(rows[0]["建议"].startswith("'"))
        self.assertTrue(rows[0]["如何复测"].startswith("'"))
        for link in [
            "mailto:a@b.com",
            "file:///tmp/out.html",
            "https://example.test/path.html",
            "x%2f%2e.html",
            "../../secret.html",
            "a/../../secret.csv",
            "//evil/a.html",
            "x.html#<script>",
            r"\\host\x.html",
        ]:
            self.assertIsNone(local_link(link))

    def test_distribution_and_bounded_graph(self):
        report = sample_report()
        metric = report["checks"][1]["metric"]
        metric["details"] = {
            "distribution": [dict(method=f"种类{i}", count=i, share=i / 21 * 100) for i in range(1, 7)]
        }
        html, md, _, audit = self.make(report)
        self.assertEqual(audit.tags.count("meter"), 5)
        for out in html, md:
            self.assertIn("种类6", out)
            self.assertNotIn("种类1", out)
        check = report["checks"][1]
        for n in (0, 100):
            check.update(min=n, max=n)
            metric.update(value=n, interval95=[n, n])
            graphic = range_plot(check)
            self.assertIn("circle", graphic)
            self.assertNotIn("nan", graphic)

    def test_offers_count_the_menu_appearances(self):
        report = sample_report()
        report["offers"] = [dict(method="<升级>", shown=90, taken=9, rate=10)]
        html, md, _, audit = self.make(report)
        self.assertEqual(audit.tags.count("table"), 1)
        for out in html, md:
            self.assertIn("10%", out)
            self.assertIn("&lt;升级&gt;", out)
            self.assertIn("菜单入口", out)

    def test_unsafe_file_names_rejected(self):
        report = sample_report()
        report["files"]["csv"] = "../summary.csv"
        with self.assertRaises(ValueError):
            self.make(report)

    def test_terminal_build_wins_and_branch_labels(self):
        report = sample_report()
        report["checks"][2]["metric"]["details"] = {
            "distribution": [dict(method="储能", count=124, share=75.1, wins=16, finished=123)]
        }
        exp = report["experiments"][0]
        report["experiments"].append(dict(exp, kind="branch", name="第 1 局"))
        exp["metric"] = dict(interval95=[1.2, 4.25], unit="pp")
        exp["experiment_a"], exp["experiment_b"] = "before", "after"
        html, md, _, _ = self.make(report)
        for out in html, md:
            for text in (
                "124 局 · 75.1%",
                "胜出 16 / 123 局",
                "单局复盘",
                "A 组 before",
                "+1.20 至 +4.25 个百分点",
            ):
                self.assertIn(text, out)
