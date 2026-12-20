#!/usr/bin/env python3
"""Reproduce the Signal Relay comparison or check its self-contained report.

The demo is intentionally tied to the bundled fixture. It is not a general
report publisher. Its payload consists of bounded integers and numeric
estimates only. The HTML is also its own template, so there is just one UI.
"""

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from playtest import ROOT, policy, profiles
from playtest.bridge import probe
from playtest.common import atomic, compact, digest, load
from playtest.compare import compare
from playtest.engine import check_run, run_path, verify_version
from playtest.stats import estimate

NAMES = ("relay-hidden", "relay-visible")
FIXTURE = ROOT / "fixtures/relay"
REFERENCE = ROOT / "demo/index.html"
OUTPUT = ROOT / "outputs/relay/index.html"
OPEN = '<script type="application/json" id="traces">'
CLOSE = "</script>"
SOURCE_HASH = "d568e27a6041e44c31587c0192eafd33816bed25be7dfc520ab99d0043cfac40"
ABILITIES = ("learn", "usual", "tactic", "expert")
TASTES = ("strategy", "draft", "arcade", "adventure", "economy", "casual")
REPLICAS, EPOCHS = 12, 5


def require(ok, message):
    if not ok:
        raise ValueError(message)


def plan():
    config = profiles.config(ROOT / "config/relay-a.json")
    require(
        tuple(config["abilities"]) == ABILITIES and tuple(config["tastes"]) == TASTES, "roster changed"
    )
    return (
        profiles.players(config, {}, REPLICAS),
        profiles.assignments(config, "check", REPLICAS, EPOCHS),
        config["stats_seed"],
    )


def check_trace(trace, visible):
    """Each gate stores start, intended input, issued input, latency, contact, cue, hit."""
    require(isinstance(trace, list) and 3 <= len(trace) <= 6, "invalid episode length")
    misses = 0
    for gate, row in enumerate(trace, 1):
        require(len(row) == 7 and all(type(v) is int for v in row), "non-numeric gate")
        start, intended, action, lag, contact, cue, hit = row
        require(all(x in range(3) for x in (start, intended, action)), "invalid lane")
        require(contact in range(-1, 3) and 0 <= lag <= 700 and hit in (0, 1), "invalid contact")
        require(cue in range(3) if visible else cue == -1, "wrong observation condition")
        require(contact >= 0 or not hit, "no collision")
        if visible:
            require(hit == int(contact == cue), "hit does not match visible gate")
        misses += 1 - hit
        require(misses < 3 or gate == len(trace), "data after terminal loss")
    require(len(trace) == 6 or misses == 3, "truncated episode")
    return int(len(trace) - misses >= 5)


def summarize(records):
    """Recompute the comparison from the same numeric rows the browser will display."""
    people, assignments, key = plan()
    require(len(records) == len(people), "missing identities")
    facts = []
    for person, sessions in zip(people, records):
        require(len(sessions) == EPOCHS, "missing sessions")
        block = person["replica"]
        for (world, a, b), seed in zip(sessions, assignments[block]["seeds"]):
            require(type(world) is int and world == seed, "map seed mismatch")
            left, right = check_trace(a, False), check_trace(b, True)
            for hidden, seen in zip(a, b):
                require(hidden[-1] == int(hidden[4] == seen[5]), "gate sequences disagree")
            facts.append(
                dict(
                    ability=person["ability"],
                    taste=person["taste"],
                    player_id=person["id"],
                    replica=block,
                    a_success=left,
                    b_success=right,
                    success=right - left,
                )
            )
    delta = estimate(facts, "success", key)
    require(delta["interval95"] is not None, "no estimable paired interval")
    return dict(
        pairs=len(facts),
        people=len(people),
        blocks=delta["blocks"],
        wins=[sum(row[k] for row in facts) for k in ("a_success", "b_success")],
        difference=round(delta["estimate"], 10),
        interval=[round(bound, 10) for bound in delta["interval95"]],
    )


def trace(run, visible):
    rows = []
    for step in run["steps"]:
        view = step["view"]
        decision = step["decision"]
        markers = view["markers"]
        if visible:
            require(sorted(markers) == [0, 0, 1], "invalid visible markers")
        else:
            require(markers == [3, 3, 3], "hidden signal leaked")
        (event,) = step["feedback"]["events"]
        event = event["event"]
        require(event["type"] == "gate" and event["issued"] and event["acted"], "missing gate input")
        rows.append(
            [
                view["lane"],
                int(decision["intended"]),
                int(step["action"]["id"]),
                decision["lag_ms"],
                event["contact"],
                markers.index(1) if visible else -1,
                event["obtained"],
            ]
        )
    won = check_trace(rows, visible)
    require(run["status"] == ("win" if won else "loss"), "terminal mismatch")
    return rows


def validate(folder, index, engine):
    manifest = load(folder / "manifest.json")
    source = manifest["source"]
    require(source["adapter"] == "relay" and source["source_hash"] == SOURCE_HASH, "not Signal Relay")
    require(Path(source["project"]).resolve() == FIXTURE, "unexpected fixture path")
    require(manifest["id"] == NAMES[index] and manifest["arm"] == "agent", "unexpected experiment")
    people, rows, _ = plan()
    require(manifest["players"] == people and manifest["assignments"] == rows, "different design")
    require(
        manifest["scenario"] == {"id": "signal", "options": {"warning": bool(index), "duration": 42}},
        "unexpected game options",
    )
    require(manifest["epochs"] == EPOCHS and manifest["config"]["freeze"], "wrong replay budget")
    verify_version(manifest, FIXTURE, engine)
    return manifest


def run(workers):
    meta = probe(FIXTURE)
    require(meta["source_hash"] == SOURCE_HASH and meta["adapter"] == "relay", "fixture changed")
    folders = []
    manifests = []
    for i, name in enumerate(NAMES):
        path = ROOT / "experiments" / name
        require(not path.is_symlink(), "unexpected experiment link")
        if path.exists():
            validate(path, i, meta["engine"])
            request = load(path / "workflow/request.json")["plan"]
            require(request["controls"] == "none" and request["deep"], "wrong audit plan")
            cmd = ["finish", "--experiment", name]
        else:
            cmd = [
                "play",
                "--project",
                "fixtures/relay",
                "--id",
                name,
                "--preset",
                "check",
                "--config",
                f"config/relay-{'ab'[i]}.json",
                "--deep",
                "--controls",
                "none",
            ]
        result = subprocess.run(
            [sys.executable, str(ROOT / "lab.py"), *cmd, "--workers", str(workers), "--json"],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            check=True,
        )
        batch = json.loads(result.stdout)
        require(batch["ok"] and batch["audit"], "workflow failed")
        m = validate(path, i, meta["engine"])
        audit = load(path / "verification/audit-deep.json")
        require(audit["ok"] and audit["deep"] and audit["plan_hash"] == m["plan_hash"], "failed audit")
        folders.append(path)
        manifests.append(m)

    compared = compare(argparse.Namespace(a=NAMES[0], b=NAMES[1], out=None, reviews=None))
    require(list(compared["factor"]) == ["scenario_options.warning", False, True], "wrong factor")
    require(compared["excluded"] == 0, "incomplete experiment")
    records = []
    for person in manifests[0]["players"]:
        sessions = []
        memories = [policy.blank(), policy.blank()]
        for epoch in range(1, EPOCHS + 1):
            sides = []
            for i, (path, m) in enumerate(zip(folders, manifests)):
                episode = load(run_path(path, person["id"], epoch))
                require(check_run(episode, m, person, epoch, memories[i], ""), "broken trajectory")
                memories[i] = episode["memory_out"]
                sides.append(trace(episode, bool(i)))
            sessions.append([m["assignments"][person["replica"]]["seeds"][epoch - 1], *sides])
        records.append(sessions)

    summary = summarize(records)
    ref = compared["effects"]["success"]
    require(summary["pairs"] == compared["matched"], "sample size mismatch")
    for a, b in zip(
        [summary["difference"], *summary["interval"]], [ref["estimate"], *ref["interval95"]]
    ):
        require(math.isclose(a, b, abs_tol=1e-9), "paired estimates disagree")
    return dict(summary=summary, records=records)


def split_report(text):
    prefix, sep, rest = text.partition(OPEN)
    body, end, suffix = rest.partition(CLOSE)
    require(sep and end and text.count(OPEN) == 1, "missing or duplicate report payload")
    return prefix + sep, body.strip(), end + suffix


def verify(data):
    require(set(data) == {"summary", "records"}, "unknown report fields")
    summary = summarize(data["records"])
    require(compact(data["summary"]) == compact(summary), "summary differs from replay data")
    return summary


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workers", type=int, default=3, choices=range(1, 7))
    ap.add_argument(
        "--check", action="store_true", help="verify the bundled HTML without running Godot"
    )
    args = ap.parse_args()
    prefix, content, suffix = split_report(REFERENCE.read_text(encoding="utf-8"))
    if args.check:
        data = json.loads(content)
        result = dict(checked=str(REFERENCE))
    else:
        data = run(args.workers)
        body = compact(data)
        require(
            all(c in '0123456789.{}[],:-"abcdefghijklmnopqrstuvwxyz' for c in body),
            "unexpected payload character",
        )
        atomic(OUTPUT, prefix + "\n" + body + "\n" + suffix)
        result = dict(entry=str(OUTPUT), matches_bundled_data=(body == content))
    print(compact(dict(ok=True, **result, **verify(data), payload_hash=digest(data))))


if __name__ == "__main__":
    main()
