"""Optional offline, order-balanced intake for paired human play.

The holder's register binds anonymous response tickets to permanent content
codes and, if supplied, precomputed features. Participants receive only one
self-contained page. The page knows neither its presentation order nor the
features. No network, persistent browser state or information about the game.
"""

import collections
import csv
import io
import json
import os
import re
import secrets
import tempfile
from pathlib import Path

from . import ROOT
from .calibration import COLUMNS, FEATURES, RATINGS, disjoint, read_feedback
from .common import as_path, atomic, digest, dump, exp_path, load, now
from .compare import matching

SCHEMA = "local-pair-v1"
CHOICES = ("first", "second", "tie", "neither")


def expect(ok, message):
    if not ok:
        raise ValueError(message)


def check_id(value):
    expect(
        isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", value),
        "Use anonymous 1–64 character codes starting with a letter or digit.",
    )
    return value


def destination(name):
    target = as_path(name)
    expect(not Path(name).expanduser().is_symlink() and not target.exists(), "choose a new output")
    for d in target.parents:
        expect(
            not ((d / "project.godot").exists() or (d / "manifest.json").exists()),
            "save questionnaires outside games and experiments",
        )
        if d == ROOT:
            break  # .gdignore defines the self-contained laboratory boundary
    return target


def content_records(a, b, experiments):
    expect(check_id(a) != check_id(b), "two different content codes required")
    contents = [dict(code=code, values={k: None for k in FEATURES}) for code in (a, b)]
    if not experiments:
        return contents
    manifests = []
    for row, label in zip(contents, experiments):
        f = exp_path(label)
        m = load(f / "manifest.json")
        z = load(f / "analysis/overview.json")
        audit = load(f / "verification/audit-deep.json")
        expect(
            z["plan_hash"] == m["plan_hash"] == audit["plan_hash"]
            and audit["deep"]
            and audit["ok"]
            and z["measurement_hash"] == audit["measurement_hash"],
            "matching audited reports required",
        )
        expect(
            not (audit["pending"] or z["summary"]["exceptions"] or audit["skipped"]),
            "incomplete stimulus",
        )
        manifests.append(m)
        row.update(
            version=m["source"]["source_hash"],
            experiment=m["id"],
            plan=m["plan_hash"],
            method=z["measurement_hash"],
            unit="equal-group",
            observations={k: z["metrics"][k]["observations"] for k in FEATURES},
            values={k: z["metrics"][k]["estimate"] for k in FEATURES},
        )
    matching(*manifests)
    expect(manifests[0]["scenario"]["id"] == manifests[1]["scenario"]["id"], "different scenario IDs")
    expect(manifests[0]["plan_hash"] != manifests[1]["plan_hash"], "same experiment twice")
    expect(contents[0]["method"] == contents[1]["method"], "metric definitions must match")
    return contents


def page(ticket, mode):
    html = (ROOT / "playtest/web/survey.html").read_text(encoding="utf-8")
    expect(mode in ("human", "synthetic") and re.fullmatch("[a-f0-9]{24}", ticket), "unexpected ticket")
    return (
        html.replace("@@ticket@@", ticket)
        .replace("@@mode@@", mode)
        .replace(
            "@@name@@", "模拟演示 · 不计为真人" if mode == "synthetic" else "自愿填写 · 仅本地保存"
        )
    )


def table(fields, rows):
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    return "\ufeff" + buf.getvalue()


def schedule(codes):
    n = len(codes)
    expect(1 <= n <= 1000 and len(set(codes)) == n, "use 1–1000 unique anonymous codes")
    gen = secrets.SystemRandom()
    orders = ["ab", "ba"] * (n // 2)
    if n % 2:
        orders.append(gen.choice(("ab", "ba")))
    gen.shuffle(orders)
    return {
        secrets.token_hex(12): dict(person=check_id(pid), order=order)
        for pid, order in zip(codes, orders)
    }


def survey(args):
    contents = content_records(args.a, args.b, args.experiments)
    if args.people:
        codes = [
            v.strip()
            for v in as_path(args.people).read_text(encoding="utf-8-sig").splitlines()
            if v.strip()
        ]
    else:
        count = 2 if args.count is None else args.count
        expect(1 <= count <= 1000, "count must be 1–1000")
        codes = ["p" + secrets.token_hex(8) for _ in range(count)]
    tickets = schedule(codes)
    expect(len(tickets) == len(codes), "duplicate ticket")
    mode = "human" if args.human else "synthetic"
    plan = dict(
        schema=SCHEMA,
        registered=now(),
        mode=mode,
        split=args.split,
        contents=contents,
        assignments=tickets,
    )
    fingerprint = digest(plan)
    target = destination(args.out)
    target.mkdir(parents=True, mode=0o700)
    rows = []
    (target / "responses").mkdir(mode=0o700)
    for ticket, case in tickets.items():
        order = case["order"]
        name = "forms/" + ticket + ".html"
        atomic(target / name, page(ticket, mode))
        rows.append(
            dict(
                form=name,
                participant=case["person"],
                order=order,
                first=getattr(args, order[0]),
                second=getattr(args, order[1]),
            )
        )
    atomic(target / "schedule.csv", table(["form", "participant", "order", "first", "second"], rows))
    dump(target / "register.json", dict(plan=plan, checksum=fingerprint))
    return dict(
        ok=True,
        source=mode,
        forms=len(rows),
        order=dict(collections.Counter(q["order"] for q in rows)),
        example=str(target / rows[0]["form"]),
        private_schedule=str(target / "schedule.csv"),
        register=fingerprint,
        linked=bool(args.experiments),
        split=args.split,
        instructions="按本地顺序表安排两段试玩。每人单独打开对应 HTML。将自愿返回的 JSON 放进 responses 文件夹。",
    )


def enroll(folders, mode):
    registry = {}
    seen = {}
    planned = []
    assignment = set()
    plans = {}
    for name in folders:
        folder = as_path(name)
        record = load(folder / "register.json")
        plan = record["plan"]
        expect(
            record["checksum"] == digest(plan) and plan["schema"] == SCHEMA, "changed study register"
        )
        expect(
            plan["mode"] == mode,
            "separate synthetic and human records, confirm --human for both commands",
        )
        expect(plan["split"] in ("train", "validation"), "invalid partition")
        a, b = plan["contents"]
        for content in (a, b):
            code = check_id(content["code"])
            expect(set(content["values"]) == set(FEATURES), "unexpected feature")
            expect(
                seen.setdefault(code, content) == content, "same content ID has different frozen values"
            )
            if "plan" in content:
                expect(
                    plans.setdefault(content["plan"], code) == code,
                    "same experiment under multiple names",
                )
        for ticket, case in plan["assignments"].items():
            pid = check_id(case["person"])
            expect(
                re.fullmatch("[a-f0-9]{24}", ticket)
                and ticket not in registry
                and case["order"] in ("ab", "ba"),
                "repeated ticket or invalid schedule",
            )
            key = (pid, *sorted((a["code"], b["code"])))
            expect(key not in assignment, "multiple assignments for one person and pair")
            assignment.add(key)
            registry[ticket] = (case, plan)
            planned.append(
                dict(participant=pid, content_a=a["code"], content_b=b["code"], split=plan["split"])
            )
    disjoint(planned)  # Check the full roster, including any nonresponders.
    return registry


def unique_fields(items):
    expect(len(dict(items)) == len(items), "duplicate answer field")
    return dict(items)


def extract(reply, registry, received, mode):
    expect(
        isinstance(reply, dict)
        and set(reply) == {"schema", "ticket", "source", "first", "second", "choice"},
        "unexpected response fields",
    )
    expect(reply["schema"] == SCHEMA and reply["source"] == mode, "wrong response type")
    ticket = reply["ticket"]
    expect(
        isinstance(ticket, str) and ticket in registry and ticket not in received,
        "unknown or repeated ticket",
    )
    received.add(ticket)
    case, study = registry[ticket]
    a, b = study["contents"]
    order = case["order"]
    score = reply["choice"]
    expect(score in CHOICES, "unknown preference")
    fixed = {"first": order[0], "second": order[1]}.get(score, score)
    row = dict(
        source=mode,
        participant=case["person"],
        content_a=a["code"],
        content_b=b["code"],
        split=study["split"],
        order=order,
        preference=fixed,
    )
    for label, ratings in zip(order, [reply["first"], reply["second"]]):
        expect(isinstance(ratings, dict) and set(ratings) == set(RATINGS), "wrong scale names")
        for k, v in ratings.items():
            expect(
                v is None or (type(v) is int and 1 <= v <= 7), "ratings must be integers 1–7 or null"
            )
            row[k + "_" + label] = v
    for label, item in zip("ab", (a, b)):
        for k, v in item["values"].items():
            expect(v is None or type(v) in (float, int), "unregistered value")
            row[k + "_" + label] = v
    return row


def collect(args):
    mode = "human" if args.human else "synthetic"
    registry = enroll(args.survey, mode)
    target = destination(args.out)
    expect(target.suffix.lower() == ".csv", "use a new CSV")
    inputs = (
        [as_path(name) / "responses" for name in args.survey]
        if not args.responses
        else [as_path(n) for n in args.responses]
    )
    received = set()
    rows = []
    for item in inputs:
        paths = sorted(item.glob("*.json")) if item.is_dir() else [item]
        for p in paths:
            expect(
                p.is_file() and not p.is_symlink() and p.stat().st_size <= 8192,
                "expected a small response file",
            )
            reply = json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields)
            rows.append(extract(reply, registry, received, mode))
    expect(rows, "no responses to import")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as private:
        fresh = Path(private) / "feedback.csv"
        atomic(fresh, table(COLUMNS, rows))
        imported = read_feedback(fresh, mode == "synthetic")
        train, val, _ = disjoint(imported)
        os.link(fresh, target)  # A concurrent invocation must not replace earlier feedback.
    return dict(
        ok=True,
        source=mode,
        scheduled=len(registry),
        received=len(rows),
        missing=len(registry) - len(rows),
        train=len(train),
        validation=len(val),
        order=dict(collections.Counter(r["order"] for r in rows)),
        counts=dict(collections.Counter(r["preference"] for r in rows)),
        csv=str(target),
    )
