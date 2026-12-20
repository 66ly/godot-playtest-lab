#!/usr/bin/env python3
"""A follow-up analysis of two visible-cue experiments. See demo/README.md."""

import sys
from argparse import Namespace
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from playtest import ROOT, policy
from playtest.common import compact, load
from playtest.compare import compare
from playtest.engine import check_run, run_path
from tools.demo import EPOCHS, SOURCE_HASH, plan, require, trace


def matched_crossings(left, right):
    """Keep common gates with the same starting lane, cue, correct input and lag.

    This conditional subset is descriptive. The two runs can visit different
    gates or differ in continuous ship position within a displayed lane.
    """
    for gate, (a, b) in enumerate(zip(left, right), 1):
        if (a[0], a[2], a[3], a[5]) != (b[0], b[2], b[3], b[5]):
            continue
        start, _, command, _, _, beacon, _ = a
        if command == beacon and abs(start - command) == 2:
            yield gate, (a[-1], b[-1])


def study():
    ids = ("relay-visible", "relay-window")
    folders = [ROOT / "experiments" / label for label in ids]
    people, assignments, _ = plan()
    manifests = []
    for folder, duration in zip(folders, (42, 54)):
        require(
            (folder / "manifest.json").exists(), "Run both visible-cue batches in demo/README.md first."
        )
        m = load(folder / "manifest.json")
        require(
            m["id"] == folder.name and m["source"]["source_hash"] == SOURCE_HASH, "unexpected fixture"
        )
        require(
            m["players"] == people and m["assignments"] == assignments and m["epochs"] == EPOCHS,
            "unexpected experiment design",
        )
        require(
            m["scenario"] == {"id": "signal", "options": {"duration": duration, "warning": True}},
            "wrong cue or timing",
        )
        report = load(folder / "verification/audit-deep.json")
        require(
            report["ok"] and report["deep"] and report["plan_hash"] == m["plan_hash"], "audit required"
        )
        manifests.append(m)
    result = compare(Namespace(a=ids[0], b=ids[1], out=None, reviews=None))
    require(not result["excluded"] and result["factor"][0] == "scenario_options.duration", "not paired")
    counts = Counter()
    identities = set()
    cases = set()
    example = None
    wins = [0, 0]
    for person in people:
        memory = [policy.blank(), policy.blank()]
        for epoch in range(1, EPOCHS + 1):
            pair = []
            for i, (folder, m) in enumerate(zip(folders, manifests)):
                run = load(run_path(folder, person["id"], epoch))
                require(check_run(run, m, person, epoch, memory[i], ""), "changed trajectory")
                memory[i] = run["memory_out"]
                wins[i] += int(run["status"] == "win")
                pair.append(trace(run, True))
            for gate, outcome in matched_crossings(*pair):
                counts[outcome] += 1
                identities.add(person["id"])
                cases.add((person["id"], epoch))
                if (person["id"], epoch, gate) == ("learn-strategy-002", 1, 3):
                    example = [side[gate - 1] for side in pair]
    effect = result["effects"]["success"]
    return {
        "main": {
            "matched": result["matched"],
            "wins": wins,
            "difference": effect["estimate"],
            "interval95": effect["interval95"],
        },
        "conditional": {
            "identities": len(identities),
            "episode_pairs": len(cases),
            "matched_gates": sum(counts.values()),
            "misses": [counts[0, 0] + counts[0, 1], counts[0, 0] + counts[1, 0]],
            "both_miss": counts[0, 0],
            "both_hit": counts[1, 1],
            "recovered": counts[0, 1],
            "lost": counts[1, 0],
        },
        "example": example,
    }


if __name__ == "__main__":
    try:
        print(compact(study()))
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
