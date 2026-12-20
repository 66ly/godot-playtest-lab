"""Single-pass player measurements and a compact offline event reader data file."""

import base64
import gzip
import hashlib
import importlib.util
from collections import Counter
from copy import deepcopy
from pathlib import Path

from . import ROOT, policy
from .common import atomic, clean_id, compact, digest, dump, files_hash, load
from .diagnosis import diagnose
from .engine import check_run, run_path
from .metrics import History, metrics, person_metrics


def extension(m):
    name = clean_id(m["spec"].get("domain", m["source"]["adapter"]))
    file = ROOT / "adapters" / name / "domain.py"
    if not file.exists():
        return None
    if file.is_symlink() or not file.resolve().is_relative_to(ROOT / "adapters"):
        raise ValueError("untrusted extension")
    spec = importlib.util.spec_from_file_location("local_analysis_" + name, file)
    plugin = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(plugin)
    return plugin


def measurement_hash(plugin):
    source = [
        ROOT / "playtest" / item for item in ("capture.py", "metrics.py", "stats.py", "diagnosis.py")
    ]
    if plugin:
        source.append(Path(plugin.__file__))
    return files_hash(ROOT, source)


def habit_case(run):
    """Test the carry-over contribution to Q with candidates and RNG fixed.

    Only the learned habit values at episode start are cleared. All observations,
    warning counts, past discoveries, actual prefix actions, and game info stay
    fixed. The attention order and plan calls are therefore exactly available.
    """
    if run["arm"] != "agent" or run["start_memory"]["version"] == 0 or not run["steps"]:
        return None
    base = deepcopy(run["memory_in"])
    other = deepcopy(base)
    other["habits"] = {}
    p = run["profile"]
    for s in run["steps"]:
        d = s["decision"]
        a = s["action"]
        if a["kind"] == "play" and d["chosen"] == d["intended"] and len(d["scores"]) > 1:
            if any("why" not in c for c in d["scores"]) or any("sal" not in c for c in s["actions"]):
                return None
            if any(c["why"]["memory"] for c in d["scores"]):
                qa = {c["id"]: c.get("plan", {}) for c in d["scores"]}

                def plan(ids, budget):
                    return {k: qa[k] for k in ids if qa.get(k)}

                other_idea = policy.choose(
                    p, other, s["view"], s["actions"], run["policy_seed"], s["n"], plan
                )
                if other_idea["chosen"] != d["chosen"]:
                    original = policy.choose(
                        p, base, s["view"], s["actions"], run["policy_seed"], s["n"], plan
                    )
                    if digest(original) != s["choice_hash"]:
                        return None
                    before = {c["id"]: c for c in other_idea["scores"]}
                    now = {c["id"]: c for c in d["scores"]}
                    if set(before) != set(now):
                        return None
                    key = other_idea["chosen"]
                    other_action = next(b for b in s["actions"] if b["id"] == key)
                    return dict(
                        run=run["id"],
                        epoch=run["epoch"],
                        n=s["n"],
                        scene=s["view"]["scene"],
                        turn=s["view"]["turn"],
                        actual=a["title"],
                        alternative=other_action["title"],
                        other_key=key,
                        context=s["update"]["key"],
                        old=before[a["id"]]["p"],
                        new=now[a["id"]]["p"],
                        lost=now[key]["p"],
                        prior=before[key]["p"],
                        correction=d["memory"],
                        matched_hash=s["choice_hash"],
                        version=run["start_memory"]["version"],
                    )
        y = s["feedback"]
        public = {k: y[k] for k in ("impact", "status", "stage_result", "loss", "rules") if k in y}
        for mem in (base, other):
            policy.observe(mem, p, s["view"], a, d, public)
    return None


def event_packet(r, fs):
    # Full decision options and raw events remain in the signed .json.gz.
    entries = []
    for s, f in zip(r["steps"], fs):
        a = s["action"]
        v = s["view"]
        d = s["decision"]
        y = s["feedback"]
        acts = {b["id"]: b for b in s["actions"]}
        header = dict(
            n=s["n"],
            v=v,
            a=a,
            origin=s["origin"],
            ms=s["elapsed_ms"],
            update=s["update"],
            state=s["state"],
            f={
                k: f.get(k)
                for k in (
                    "choices",
                    "margin",
                    "dominant",
                    "avoid",
                    "hazard",
                    "wait",
                    "self_cost",
                    "setup",
                    "similar_free",
                )
            },
            d={
                k: d[k]
                for k in (
                    "intended",
                    "chosen",
                    "lag_ms",
                    "expected",
                    "reason",
                    "looked",
                    "plan",
                    "memory",
                )
            },
            total=len(acts),
        )
        header["options"] = [
            [
                sc["id"],
                acts[sc["id"]]["title"],
                sc["q"],
                sc["p"],
                sc.get("expected"),
                sc.get("why"),
                sc.get("plan"),
                acts[sc["id"]].get("fee"),
                acts[sc["id"]].get("path"),
            ]
            for sc in sorted(d["scores"], key=lambda x: -x["q"])
        ]
        if s.get("cost_audit"):
            header["cost_audit"] = s["cost_audit"]
        header["y"] = {k: y[k] for k in y if k != "events"}
        header["events"] = [u["event"] for u in y["events"]]
        entries.append(header)
    blob = compact(entries).encode()
    return base64.b64encode(gzip.compress(blob, 3, mtime=0)).decode()


def checksum(files):
    h = hashlib.sha256()
    for f in files:
        h.update(f.name.encode())
        h.update(hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def compress_row(row):
    keep = {k: v for k, v in row.items() if k not in ("pattern_counts", "pattern_scenes", "builds")}
    return keep


def player_info(rows, p, cfg):
    good = [r for r in rows if r["valid"]]
    out = person_metrics(rows)
    out.update(
        id=p["id"],
        player_id=p["id"],
        ability=p["ability"],
        taste=p["taste"],
        replica=p["replica"],
        role=rows[0].get("role") if rows else p["hero"],
    )
    out["reached"] = sorted({x for r in good for x in r["scenes"]})
    out["first_action"] = next((r["first_point"] for r in good if r["first_point"]), None)
    out["peak"] = max(
        (r["peak_point"] for r in good if r["peak_point"]), key=lambda z: z["impact"], default=None
    )
    out["success_case"] = max(
        (r["end_point"] for r in good if r["success"] == 1 and r["end_point"]),
        key=lambda z: z["stage"],
        default=None,
    )
    out["failure_case"] = max(
        (r["end_point"] for r in good if r["success"] == 0 and r["end_point"]),
        key=lambda z: z["stage"],
        default=None,
    )
    losses = Counter()
    familiar = 0
    out.update(bottleneck=None, routine=None)
    for r in good:
        if r["status"] == "loss" and r["cause"]:
            losses[r["cause"]] += 1
            if losses[r["cause"]] >= cfg["bottleneck_losses"] and out["bottleneck"] is None:
                out["bottleneck"] = dict(r["end_point"], cause=r["cause"])
        recent = (r.get("familiar") or 0) >= cfg["familiar_share"] and r["pair_count"] >= 2
        familiar = familiar + 1 if recent else 0
        if familiar >= cfg["repeat_actions"] and out["routine"] is None:
            out["routine"] = r["epoch"]
    out["causes"] = dict(losses)
    return out


def capture(path, m, p, plugin, version, registry, controls, refresh=False):
    pid = p["id"]
    files = sorted((path / "runs" / pid).glob("*.json.gz"))
    if files != [run_path(path, pid, i + 1) for i in range(len(files))] or len(files) > m["epochs"]:
        raise ValueError(f"non-contiguous runs for {pid}")
    auxiliary = plugin.sidecar(path, m, pid) if plugin and hasattr(plugin, "sidecar") else {}
    key = digest([m["plan_hash"], version, checksum(files), registry, digest(auxiliary)])
    output = path / "analysis" / "players" / (pid + ".json.gz")
    reader = path / "report" / "data" / (pid + ".js")
    if not refresh and output.is_file() and reader.is_file():
        pack = load(output)
        if (
            pack["stamp"] == key
            and hashlib.sha256(reader.read_bytes()).hexdigest() == pack["reader_hash"]
        ):
            info = pack["person"]
            if pack.get("control_hash") != digest(controls):
                info["checks"] = diagnose(
                    pack["episodes"],
                    p,
                    controls,
                    m["config"]["thresholds"],
                    bool(m["spec"].get("guided")),
                )
                pack["control_hash"] = digest(controls)
                dump(output, pack)
            return info, [compress_row(r) for r in pack["episodes"]]
    hist = History()
    memory = policy.blank()
    save = ""
    rows = []
    packets = []
    effect = None
    for epoch, f in enumerate(files, 1):
        r = load(f)
        if not check_run(r, m, p, epoch, memory, save):
            raise ValueError(f"episode provenance mismatch {f}")
        memory = r["memory_out"]
        save = r["end_carry"]
        if auxiliary:
            plugin.annotate(r, auxiliary)
        summary, fs = metrics(r, m["config"]["thresholds"], hist)
        if plugin:
            summary["domain"] = plugin.episode(r, fs, hist)
        if effect is None and summary["valid"] and r["epoch"] > 1:
            effect = habit_case(r)
        summary["initial_state"] = r["initial"].get("hash")
        summary["goal"] = r["initial"].get("stage_limit")
        summary["memory_notes"] = r["end_memory"].get("notes", [])
        summary["identity"] = r["start_memory"]["hash"]
        rows.append(summary)
        packets.append(event_packet(r, fs))
    info = player_info(rows, p, registry["milestone"])
    info["memory_case"] = effect
    info["checks"] = diagnose(
        rows, p, controls, m["config"]["thresholds"], bool(m["spec"].get("guided"))
    )
    output_js = "window.TRACES=" + compact(packets) + "\n"
    atomic(reader, output_js)
    dump(
        output,
        dict(
            stamp=key,
            person=info,
            episodes=rows,
            control_hash=digest(controls),
            reader_hash=hashlib.sha256(output_js.encode()).hexdigest(),
        ),
    )
    return info, [compress_row(r) for r in rows]
