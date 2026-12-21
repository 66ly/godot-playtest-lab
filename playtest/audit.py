"""Cross-check the registered plan, checkpoints, paired controls, CSV and actual HTML.

A failed invariant is an error in the measurement, never a game outcome.
"""

import base64
import csv
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

from . import ROOT, policy
from .capture import checksum, extension, measurement_hash
from .common import clean_id, code_hash, digest, dump, files_hash, load, writer
from .controls import compact_outcome, intervention, paired
from .engine import (
    COMPLETED,
    NATURAL,
    check_run,
    episode_id,
    integrity,
    plan_hash,
    record_events,
    run_path,
)
from .present import cmd, command_opts, uri
from .stats import equal


def require(ok, reason):
    if not ok:
        raise ValueError("audit: " + str(reason))


def csv_rows(file):
    with file.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def javascript(file, field):
    raw = file.read_text()
    name = "window." + field + "="
    require(raw.startswith(name), file)
    return json.loads(raw[len(name) :])


def inspect_steps(r, full=True, packet=None):
    if packet is not None:
        require(len(packet) == len(r["steps"]), r["id"] + " UI length")
    for i, s in enumerate(r["steps"]):
        where = r["id"] + "/D" + str(i + 1)
        ev = s["feedback"]["events"]
        require(
            ev == record_events(r["id"], i + 1, [x["event"] for x in ev]), where + " event numbering"
        )
        require(
            s["n"] == i + 1
            and s["decision"]["chosen"] == s["action"]["id"]
            and s["action"] in s["actions"],
            where + " actual input",
        )
        if full:
            require(
                digest(s["actions"]) == s["option_hash"] and digest(s["decision"]) == s["choice_hash"],
                where + " option or decision hash",
            )
        if packet is not None:
            q = packet[i]
            require(
                q["a"] == s["action"]
                and q["v"] == s["view"]
                and q["state"] == s["state"]
                and q["n"] == s["n"]
                and q["events"] == [x["event"] for x in ev]
                and q["y"] == {k: v for k, v in s["feedback"].items() if k != "events"}
                and all(s["decision"][k] == v for k, v in q["d"].items()),
                where + " offline packet",
            )


def audit_controls(path, m, deep):
    result = {}
    pids = {p["id"]: p for p in m["players"]}
    for file in sorted(path.glob("controls/*/plan.json")):
        d = file.parent
        spec = load(file)
        require((d / "summary.json").exists(), "controls still pending " + d.name)
        details = load(d / "summary.json")
        items = load(d / "episodes.json.gz")
        require(
            details["registration"] == digest(spec) and spec["experiment"] == m["plan_hash"],
            d.name + " version",
        )
        count = details["counts"]
        require(
            len(items)
            == count["done"]
            == sum(1 for _ in csv_rows(d / "episodes.csv"))
            == len(list(d.glob("runs/*/*.json.gz"))),
            d.name + " counts",
        )
        require(
            len(items) + count["skipped"] + count["pending"] == spec["planned"]
            and Counter(x["status"] for x in items) == count["status"],
            d.name + " statuses",
        )
        require(
            len(set((x["player_id"], x["case"]) for x in items)) == len(items),
            d.name + " duplicate arm",
        )
        byid = {}
        for x in items:
            pid = x["player_id"]
            case = x["case"]
            epoch = spec["epoch"]
            f = d / "runs" / clean_id(pid) / (clean_id(case) + ".json.gz")
            require(f.is_file() and str(f.relative_to(path)) == x["log"], f)
            require(pid in spec["players"] and case in spec["cases"], f)
            if not deep:
                continue
            if pid not in byid:
                byid[pid] = []
            byid[pid].append(x)
        if deep:
            for pid, sets in byid.items():
                p = pids[pid]
                a = m["assignments"][p["replica"]]
                ref = load(run_path(path, pid, epoch))
                first = load(run_path(path, pid, 1))
                for x in sets:
                    case = x["case"]
                    fork = load(path / x["log"])
                    cond = spec["cases"][case]
                    args = intervention(cond, ref, first, p, a, epoch)
                    require(
                        integrity(fork)
                        and fork["start_carry"] == args["carry"]
                        and fork["memory_in"] == args["memory"]
                        and fork["profile"] == args["p"]
                        and all(fork[v] == args[v] for v in ("game_seed", "policy_seed", "arm")),
                        x["log"] + " provenance",
                    )
                    require(compact_outcome(fork, case, Path(x["log"])) == x, x["log"] + " summary")
                    if cond[0] in ("first", "seen") and fork["initial"]:
                        require(
                            fork["initial"] == (first if cond[0] == "first" else ref)["initial"],
                            x["log"] + " initial",
                        )
        for k, z in details["contrasts"].items():
            pr = paired(items, z["a"], z["b"])
            require(
                len(pr) == z["pairs"] and equal(pr, "success") == z["success"]["estimate"],
                d.name + " contrast " + k,
            )
        result[d.name] = dict(
            episodes=len(items),
            skipped=count["skipped"],
            pending=count["pending"],
            contrasts=len(details["contrasts"]),
        )
    return result


def audit_branches(path, z, deep):
    traces = 0
    files = sorted(path.glob("branches/*/result.json"))
    require(len(files) == len(z["branches"]), "refresh report after creating branches")
    for b in z["branches"]:
        tok = clean_id(b["token"])
        require(b == load(path / "branches" / tok / "result.json") and b["proof"]["ok"], tok)
        for pair in b["pairs"]:
            require(pair["keep"]["lag"] == pair["change"]["lag"], tok + " unmatched latency")
            for k in ("keep", "change"):
                x = pair[k]
                f = path / x["log"]
                require(f.parent == path / "branches" / tok and f.is_file(), tok + " missing trace")
                if deep:
                    r = load(f)
                    n = b["decision"]
                    require(
                        integrity(r)
                        and r["steps"][n - 1]["state"] == x["state"]
                        and r["status"] == x["status"],
                        tok + " branch mismatch",
                    )
                traces += 1
    return traces


def audit(path, deep=False):
    from .experience import audit_report
    from .health import AuditTraces
    from .health import audit_report as audit_health

    path = Path(path).resolve()
    out = path / "analysis"
    book = path / "report"
    with writer(path):
        m = load(path / "manifest.json")
        z = load(out / "overview.json")
        q = z["summary"]
        status = load(path / "status.json")
        require(
            m["plan_hash"] == plan_hash(m) == z["plan_hash"]
            and m["config_hash"] == digest(m["config"]),
            "plan/config changed",
        )
        require(code_hash(m["source"]["adapter"]) == m["code_hash"], "adapter or policy changed")
        require(
            files_hash(ROOT, [ROOT / "docs/metrics.tsv", ROOT / "docs/model.md"]) == m["metrics_hash"],
            "definitions changed",
        )
        require(z["risks"] == load(out / "issues.json"), "issue registry")
        ids = {p["id"] for p in m["players"]}
        require(len(ids) == len(m["players"]) and m["plan"] == len(ids) * m["epochs"], "planned")
        require(
            ids
            == {f.stem for f in (book / "players").glob("*.html")}
            == {x["id"] for x in csv_rows(out / "players.csv")},
            "one page per ID",
        )
        require(
            (book / "SUMMARY.md").stat().st_size > 100 and (book / "index.html").stat().st_size > 2000,
            "readable report",
        )
        index = javascript(book / "data/index.js", "INDEX")
        require(
            ids == {x["id"] for x in index["players"]} and index["issues"] == z["risks"],
            "HTML IDs or reports",
        )
        indexed = {(index["players"][x["p"]]["id"], x["epoch"]): x for x in index["runs"]}
        rows = {r["run"]: r for r in csv_rows(out / "episodes.csv")}
        size = len(rows)
        require(
            size
            == len(indexed)
            == len(index["runs"])
            == q["episodes"]
            == status["total"]
            == len(list(path.glob("runs/*/*.json.gz"))),
            "episode count",
        )
        require(
            size + q["skipped"] + q["pending"] == m["plan"]
            and q["skipped"] == sum(t["remaining"] for t in status.get("ended_by_choice", [])),
            "budget arithmetic",
        )
        require(q["pending"] == status["pending"], "pending")
        require(
            Counter(r["status"] for r in rows.values()) == status["status"] == q["stops"],
            "terminal classes",
        )
        require(
            sum(int(r["events"]) for r in rows.values()) == q["events"]
            and sum(int(r["decisions"]) for r in rows.values()) == status["steps"] == q["steps"],
            "event and input counts",
        )
        require(
            all(
                (r["status"] in COMPLETED) == (r["valid"] == "True")
                and (r["status"] in NATURAL) == (r["success"] != "")
                for r in rows.values()
            ),
            "outcome denominators",
        )
        require(
            q["finished"] == q["wins"] + q["losses"] and q["complete"] + q["exceptions"] == size,
            "exclusions",
        )
        require(
            sum(int(x["episodes"]) for x in csv_rows(out / "cohorts.csv"))
            == q["complete"]
            == sum(int(x["episodes"]) for x in csv_rows(out / "curves.csv")),
            "group denominators",
        )
        require(
            sum(1 for x in csv_rows(out / "stage-visits.csv"))
            == q["stages"]
            == sum(x["observations"] for x in z["locations"]),
            "stage visits",
        )
        plugin = extension(m)
        version = measurement_hash(plugin)
        require(version == z["measurement_hash"], "measurement version")
        reg = load(ROOT / "config/exploration.json")
        valid = []
        decisions = 0
        events = 0
        ordered = []
        trace_check = AuditTraces(path, m, z) if deep else None
        for p in m["players"]:
            pid = p["id"]
            af = out / "players" / (pid + ".json.gz")
            js = book / "data" / (pid + ".js")
            packet = load(af)
            person = packet["person"]
            n = person["episodes"]
            files = sorted((path / "runs" / pid).glob("*.json.gz"))
            require(
                person["id"] == pid and n == len(files) == len(packet["episodes"]),
                pid + " episode totals",
            )
            page = (book / "players" / (pid + ".html")).read_text()
            require(
                "../data/" + pid + ".js" in page and page.count(' data-e="') == n, pid + " player links"
            )
            if js.is_file():
                require(
                    hashlib.sha256(js.read_bytes()).hexdigest() == packet["reader_hash"],
                    pid + " reader out of date",
                )
            else:
                raise ValueError("missing reader " + pid)
            if deep:
                aux = plugin.sidecar(path, m, pid) if plugin and hasattr(plugin, "sidecar") else {}
                require(
                    digest([m["plan_hash"], version, checksum(files), reg, digest(aux)])
                    == packet["stamp"],
                    pid + " changed material",
                )
                blocks = javascript(js, "TRACES")
                require(n == len(blocks), pid + " packets")
            mem = policy.blank()
            carry = ""
            for i, r in enumerate(packet["episodes"], 1):
                rid = episode_id(m["id"], pid, i)
                require(
                    r["run"] == rid
                    and rows[rid]["signature"] == r["signature"]
                    and files[i - 1] == run_path(path, pid, i),
                    rid + " identity or order",
                )
                browser = indexed[(pid, i)]
                require(
                    all(
                        browser[x] == r[x]
                        for x in (
                            "status",
                            "scenes",
                            "progress",
                            "success",
                            "valid",
                            "choices",
                            "novelty",
                            "familiar",
                        )
                    ),
                    rid + " displayed values",
                )
                if r["valid"]:
                    valid.append(
                        {k: r[k] for k in ("player_id", "replica", "ability", "taste", "success")}
                    )
                if not deep:
                    continue
                raw = load(files[i - 1])
                require(
                    check_run(raw, m, p, i, mem, carry) and raw["signature"] == r["signature"],
                    rid + " checkpoint",
                )
                block = json.loads(gzip.decompress(base64.b64decode(blocks[i - 1], validate=True)))
                inspect_steps(raw, m["config"]["log"] == "full", block)
                trace_check.verify(pid, r, raw)
                decisions += len(raw["steps"])
                events += sum(len(s["feedback"]["events"]) for s in raw["steps"])
                mem = raw["memory_out"]
                carry = raw["end_carry"]
            ordered.append(n)
        require(
            sum(ordered) == size and equal(valid, "success") == z["metrics"]["success"]["estimate"],
            "weighted rates",
        )
        if deep:
            require(decisions == q["steps"] and events == q["events"], "deep counts")
        evidence = []
        opts = command_opts(path, m)
        web = (book / "index.html").read_text()
        for a in [z["start"], z["peak"]] + [r["evidence"] for r in z["risks"]]:
            if not a:
                continue
            require(uri(a).replace("&", "&amp;") in web, uri(a))
            f = run_path(path, a["run"].split("__")[1], a["epoch"])
            s = load(f)["steps"][a["n"] - 1]
            require(
                s["action"]["title"] == a["title"] and s["origin"] == a["origin"],
                a["run"] + " evidence",
            )
            evidence.append(
                dict(
                    link=uri(a),
                    command=cmd(a, opts),
                    event=next((u["id"] for u in s["feedback"]["events"]), None),
                )
            )
        suites = audit_controls(path, m, deep)
        require(set(suites) == {v["name"] for v in z["controls"]}, "refresh report after new controls")
        result = dict(
            ok=True,
            id=m["id"],
            deep=deep,
            players=len(ids),
            episodes=size,
            steps=q["steps"],
            events=q["events"],
            exclusions=q["exceptions"],
            pending=q["pending"],
            skipped=q["skipped"],
            branches=audit_branches(path, z, deep),
            controls=suites,
            evidence=evidence,
            plan_hash=m["plan_hash"],
            measurement_hash=version,
        )
        result["experience"] = audit_report(path, z)
        result["health"] = audit_health(path, m, z)
        dump(path / "verification" / ("audit-deep.json" if deep else "audit.json"), result)
        return result
