"""Inspect the first differing *input* for any matched pair, with explicit outcome denominators."""

import hashlib
import shlex
import sys
from pathlib import Path

from . import ROOT
from .audit import csv_rows
from .common import atomic, clean_id, digest, dump, exp_path, load, writer
from .compart import split
from .controls import CONTRASTS
from .engine import COMPLETED, integrity, plan_hash
from .present import command_opts, json_script, labels
from .replicate import CONTRASTS as EXTRA
from .stats import group


def need(ok, msg):
    if not ok:
        raise ValueError(str(msg))


def sources(folder, basis, name):
    need(basis in ("controls", "replicates"), "unsupported source")
    m = load(folder / "manifest.json")
    base = folder / basis / clean_id(name)
    need(
        not base.is_symlink() and base.resolve().is_relative_to(folder.resolve()),
        "external study folder",
    )
    summary = load(base / "summary.json")
    plan = load(base / "plan.json")
    need(plan_hash(m) == m["plan_hash"] and summary["name"] == name, "registration mismatch")
    if basis == "controls":
        need(
            plan["experiment"] == m["plan_hash"] and summary["registration"] == digest(plan),
            "contrast source",
        )
        reg = {k: (lhs, rhs, title) for k, lhs, rhs, title in CONTRASTS if k in summary["contrasts"]}
        totals = {k: t["pairs"] for k, t in summary["contrasts"].items()}
        files = load(base / "episodes.json.gz")
    else:
        need(
            summary["base"] == plan["base"] == m["plan_hash"] and summary["plan"] == digest(plan),
            "replication source",
        )
        reg = {k: EXTRA[k] for k in plan["contrasts"]}
        totals = {k: t["pairs"] for k, t in summary["results"].items()}
        files = list(csv_rows(base / "plays.csv"))
    need(set(totals) == set(reg), "cannot label all comparisons")
    opts = command_opts(folder, m)
    data = dict(
        base=m["plan_hash"],
        basis=basis,
        experiment=m["id"],
        name=name,
        labels=labels(m),
        epoch=plan["epoch"],
        rounds=plan.get("rounds", 1),
        contrasts=reg,
        tallies=totals,
        timed=bool(m["spec"].get("fps")),
        prefix=shlex.quote(str(folder)) if opts["external"] else "experiments/" + clean_id(m["id"]),
        frozen=opts["frozen"],
        has_report=(folder / "report/index.html").is_file(),
    )
    rows = list(csv_rows(base / "paired.csv"))
    # A play reused across two contrasts is a single trial, never two independent people.
    keys = set()
    by_log = {x["log"]: x for x in files}
    people = {p["id"]: p for p in m["players"]}
    need(len(files) == len(by_log), "duplicate logs")
    need(
        all(v == sum(r["contrast"] == k for r in rows) for k, v in totals.items()),
        "wrong paired totals",
    )
    for row in rows:
        pid = clean_id(row["player_id"])
        k = clean_id(row["contrast"])
        seq = int(row.get("round", 1))
        uid = (pid, k, seq)
        need(
            pid in people and uid not in keys and 1 <= seq <= data["rounds"], "invalid player or round"
        )
        keys.add(uid)
        p = people[pid]
        need(row["ability"] == p["ability"] and row["taste"] == p["taste"], "unmatched profile")
        for col, cond in zip(("left", "right"), reg[k][:2]):
            entry = by_log[row[col]]
            filename = (f"{seq:02}-" if basis == "replicates" else "") + clean_id(cond) + ".json.gz"
            expected = base / "runs" / pid / filename
            need(
                folder / row[col] == expected and expected.resolve() == expected and expected.is_file(),
                "invalid run path",
            )
            need(
                entry["player_id"] == pid
                and entry["case"] == cond
                and int(entry.get("round", 1)) == seq
                and int(entry["game_seed"]) == int(row["game_seed"])
                and entry["status"] in COMPLETED,
                "inconsistent pair",
            )
    data["key"] = digest([plan, summary, rows, files])
    return base, m, data, rows, by_log


def load_case(folder, entry):
    f = folder / entry["log"]
    r = load(f)
    need(
        r["id"] == entry["run"]
        and r["signature"] == entry["signed"]
        and integrity(r)
        and r["status"] == entry["status"]
        and r["player_id"] == entry["player_id"]
        and r["policy_seed"] == int(entry["policy_seed"])
        and r["game_seed"] == int(entry["game_seed"])
        and digest(r["initial"]) == entry["initial"]
        and digest(r["start_carry"]) == entry["carry"]
        and r["start_memory"]["hash"] == entry["memory"],
        f,
    )
    if entry.get("file_hash"):
        need(hashlib.sha256(f.read_bytes()).hexdigest() == entry["file_hash"], "changed log")
    return r


def condense(folder, d, row, files, describe=None):
    lhs, rhs = [load_case(folder, files[row[k]]) for k in ("left", "right")]
    pair = split(lhs, rhs, d["timed"])
    labels = d["contrasts"][row["contrast"]]
    diff = int(row["success"]) if row["success"] else None

    def outcome(x):
        return int(x["status"] == "win") if x["status"] in ("win", "loss") else None

    left, right = map(outcome, (lhs, rhs))
    need(diff == (left - right if None not in (left, right) else None), "inconsistent result")
    for k, x in [("left", left), ("right", right)]:
        need((int(row[k + "_rate"]) if row[k + "_rate"] else None) == x, "displayed outcome mismatch")
    mode = "input"
    if not pair:
        same = len(lhs["steps"]) == len(rhs["steps"]) and all(
            a["view"] == b["view"] and a["action"]["id"] == b["action"]["id"]
            for a, b in zip(lhs["steps"], rhs["steps"])
        )
        mode = "same" if same else "unpaired"
    step = pair[0] if pair else None
    view = step["view"] if step else {}
    obj = dict(
        player_id=row["player_id"],
        ability=row["ability"],
        taste=row["taste"],
        contrast=row["contrast"],
        tier=row["tier"],
        role=row["role"],
        seed=lhs["game_seed"],
        round=int(row.get("round", 1)),
        direction=diff,
        mode=mode,
        scene=view.get("scene"),
        area=view.get("title"),
        turn=view.get("turn"),
        n=step["n"] if step else None,
        matched_menu=pair[0]["option_hash"] == pair[1]["option_hash"] if pair else None,
    )
    for i, (side, run) in enumerate([("left", lhs), ("right", rhs)]):
        t = dict(
            case=labels[i],
            log=row[side],
            outcome=run["status"],
            length=len(run["steps"]),
            progress=run["progress"],
        )
        if pair:
            item = pair[i]
            a = item["action"]
            y = item["feedback"]
            ex = item["decision"].get("expected") or {}
            title = describe(a) if describe and a.get("path") else a["title"]
            t.update(
                id=a["id"],
                title=title,
                reason=item["decision"]["reason"],
                lag=item["decision"].get("lag_ms"),
                projected=ex.get("hit"),
                impact=y.get("impact"),
                loss=y.get("loss"),
                signal=y["events"][0]["event"].get("text", "") if y.get("events") else None,
            )
        obj[side] = t
    return obj


def reversal(rows):
    for g in group(rows, lambda r: (r["contrast"], r["player_id"])).values():
        signs = set(x["direction"] for x in g)
        for r in g:
            r["both"] = 1 in signs and -1 in signs


def selection(row, a):
    return (
        (not a.player or a.player == row["player_id"])
        and (not a.contrast or a.contrast == row["contrast"])
        and (not a.round or int(row.get("round", 1)) == a.round)
        and (not a.direction or a.direction == str(row.get("direction", row.get("success"))))
    )


def commands(row, d):
    for side in ("left", "right"):
        log = d["prefix"] + "/" + row[side]["log"]
        cmd = "python3 lab.py replay --run " + log
        if row["n"]:
            cmd += " --decision " + str(row["n"])
        row[side]["replay"] = cmd + (" --project @frozen" if d["frozen"] else "") + " --repredict"
        row[side]["evidence"] = (
            "python3 lab.py evidence --run "
            + log
            + (" --decision " + str(row["n"]) if row["n"] else "")
        )
    return row


def operate(a):
    from .report import display_extension

    folder = exp_path(a.experiment)
    base, m, data, rows, entries = sources(folder, a.source, a.name)
    target = base / "pairs"
    need(not target.is_symlink() and target.resolve().is_relative_to(base), "invalid output")
    if a.contrast:
        need(a.contrast in data["contrasts"], "unavailable contrast")
    if a.player:
        need(a.player in {p["id"] for p in m["players"]}, "unknown ID")
    if a.round is not None:
        need(1 <= a.round <= data["rounds"], "invalid repetition")
    need(1 <= a.limit <= 100, "limit must be 1–100")
    if a.build:
        chosen = rows
    else:
        # The on-demand path verifies only the returned examples and needs no previous build.
        chosen = [r for r in rows if selection(r, a)]
        total = len(chosen)
        sizes = {k: len(g) for k, g in group(chosen, lambda x: x["success"] or "na").items()}
        chosen = chosen[: a.limit]
    # Local optional formatting is supplied by the trusted adapter, not game data.
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        plugin = display_extension(m, Path(tmp))
        render = getattr(plugin, "describe_action", None)
        items = []
        for i, raw in enumerate(chosen):
            items.append(condense(folder, data, raw, entries, render))
            if i and i % 240 == 0:
                print(i, len(chosen), flush=True, file=sys.stderr)
    if not a.build:
        return dict(
            ok=True,
            source=a.source,
            name=a.name,
            contrasts=data["contrasts"],
            matched=total,
            distribution=sizes,
            examples=[commands(r, data) for r in items],
        )
    reversal(items)
    index = dict(**data, cases=items)
    need(len(items) == sum(data["tallies"].values()), "unlisted contrast")
    target.mkdir(parents=True, exist_ok=True)
    with writer(target):
        datafile = target / "cases.js"
        atomic(datafile, "window.PAIRS=" + json_script(index))
        for name in ("pairs.js", "pairs.css", "pairs.html"):
            source = ROOT / "playtest/web" / name
            text = source.read_text(encoding="utf-8")
            atomic(target / ("index.html" if name == "pairs.html" else name), text)
        info = dict(
            ok=True,
            experiment=m["id"],
            basis=a.source,
            name=a.name,
            study=data["key"],
            pairs=len(items),
            inputs=sum(q["mode"] == "input" for q in items),
            both=len({(q["player_id"], q["contrast"]) for q in items if q["both"]}),
            people=len({q["player_id"] for q in items}),
            digest=hashlib.sha256(datafile.read_bytes()).hexdigest(),
        )
        dump(target / "index.json", info)
    from .experience import viewer_ready

    viewer_ready(folder, a.source, a.name)
    from .health import viewer_ready as health_viewer_ready

    health_viewer_ready(folder, a.source, a.name)
    from .metric_table import after_replay

    after_replay(folder)
    return dict(info, entry=str(target / "index.html"))
