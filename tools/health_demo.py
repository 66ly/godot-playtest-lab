"""Reproduce the public Snake health example. Refuse any other source or target set."""

import argparse
import re
import sys
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from playtest import ROOT
from playtest.common import atomic, digest, exp_path, load
from playtest.health import audit_report, briefing
from playtest.health.render import page

SOURCE = "a453cded73bab23adcb58b061438b3078329e7a9770b2ec63775cfeb53e1bb84"
TARGETS = "f35a56f9d977331ebb20a9d36c547b0bacd2378bbeef351592266baa81d5eac9"
DEST = ROOT / "demo/health.html"


def public_example(path):
    m = load(path / "manifest.json")
    source = m["source"]
    if (
        source["adapter"] != "snake"
        or source["source_hash"] != SOURCE
        or m["id"] != "snake-design"
        or m["preset"] != "design"
        or m["config"]["master"] != 734193
        or len(m["players"]) != 288
        or m["epochs"] != 5
        or digest(m["config"].get("health_targets")) != TARGETS
    ):
        raise ValueError("Only the registered public Snake study can produce this example")
    z = load(path / "analysis/overview.json")
    audit_report(path, m, z)
    r = briefing(path, z, True)
    if (
        r.get("version") != "design-health-1"
        or r["profile"]["fingerprint"] != TARGETS
        or r["experiments"]
        or r["offers"]
        or r["project"] != "Snake Orchard Lab"
        or r["overall"]["total"] != 9
        or len(r["cohorts"]) != 10
        or r["profile"]["mode"] != "registered"
    ):
        raise ValueError("Use a fresh public run and the original targets")
    # The example shows aggregate data only. All run links and evidence stay local.
    for item in [*r["measurements"].values(), *(c["metric"] for c in r["checks"])]:
        for k in ("link", "proof", "pending_replay"):
            item.pop(k, None)
    r["gaps"] = ["公开示例只含模拟汇总。下载仓库并复现实验，即可查看逐步回放与原始观测。"]
    r["context"] = ["每位模拟玩家按计划玩五局。结论只描述这批玩家，真人是否愿意继续玩需要另外测试。"]
    by_id = {c["id"]: c for c in r["checks"]}
    body = page(r, [by_id[k] for k in r["priorities"]])
    body = body.replace('href="index.html" class="brand"', 'href="#top" class="brand"')
    body = body.replace("试玩实验室</a>", "试玩实验室 · 贪吃蛇公开示例</a>")
    body = body.replace('href="#data">导出', 'href="#data">证据范围')
    body = re.sub(r'<a href="(?!#)[^"]+"[^>]*>[^<]*</a>', "", body)
    if re.search(
        r'(?i)(?:href="(?!#)|src="|https?://(?!www.w3.org/)|file:|/Users/|/private/tmp/|@|[A-Za-z]+-[A-Za-z]+-\d{3}\b)',
        body.replace("@media", "").replace("@page", "").replace("@supports", ""),
    ):
        raise ValueError("Unexpected external path, player identity or link in public output")
    return body


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--experiment", default="snake-design")
    p.add_argument(
        "--write", action="store_true", help="Update checked-in demo after reviewing changes"
    )
    args = p.parse_args()
    text = public_example(exp_path(args.experiment))
    if args.write:
        atomic(DEST, text)
    elif text != DEST.read_text(encoding="utf-8"):
        raise SystemExit("Demo differs from current public study")
    print(sha256(text.encode()).hexdigest(), DEST.relative_to(ROOT))


if __name__ == "__main__":
    main()
