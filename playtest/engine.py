"""Experiment protocol. A checkpoint contains an entire episode or is absent."""

import os
import resource
import sys
import threading
import time
import traceback
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path

from . import ROOT, VERSION, policy, profiles
from .bridge import AdapterError, BudgetTimeout, EngineCrash, Godot, adapter_for, probe
from .common import (
    as_path,
    clean_id,
    code_hash,
    digest,
    dump,
    exp_path,
    files_hash,
    load,
    now,
    stream,
    writer,
)

NATURAL = ("win", "loss")
COMPLETED = NATURAL + ("stop", "demo_end", "content_end", "window_end")
TRUNCATED = ("budget_steps", "budget_time", "softlock")
FAULTS = ("policy_error", "input_error", "adapter_error", "game_crash")
ALL = COMPLETED + TRUNCATED + FAULTS
PROTOCOL = 2


def episode_id(exp, pid, epoch):
    return "__".join([clean_id(exp), clean_id(pid), f"{int(epoch):04}"])


def run_path(path, pid, epoch):
    return Path(path) / "runs" / clean_id(pid) / f"{int(epoch):04}.json.gz"


def locate(run, experiment=None):
    if isinstance(run, (str, Path)) and str(run).endswith(".gz") and as_path(run).is_file():
        f = as_path(run)
        parent = next((p for p in f.parents if (p / "manifest.json").is_file()), None)
        if not parent:
            raise ValueError("episode has no manifest")
        return parent, f
    try:
        exp, pid, epoch = str(run).split("__")
    except ValueError:
        raise ValueError("Use the full run ID, or the .json.gz path")
    path = exp_path(experiment or exp)
    if load(path / "manifest.json")["id"] != exp:
        raise ValueError("different experiment")
    return path, run_path(path, pid, int(epoch))


def fingerprint(step):
    # Independent of process ID, duration, locale, UTC timestamp, and log level.
    return digest(
        {
            k: step[k]
            for k in (
                "n",
                "view",
                "action",
                "option_hash",
                "choice_hash",
                "feedback",
                "state",
                "origin",
                "update",
            )
        }
    )


def record_hash(run):
    return digest(
        [
            run["initial"],
            [s["checksum"] for s in run["steps"]],
            run["status"],
            run["final_meta"],
            run["end_memory"],
            run["end_carry"],
        ]
    )


def integrity(run):
    return all(
        s["checksum"] == fingerprint(s) and s["n"] == i for i, s in enumerate(run["steps"], 1)
    ) and run["signature"] == record_hash(run)


def record_events(rid, n, events):
    # Never infer dependencies between simultaneous effects. The only guaranteed
    # parent is the actual command submitted to the game's rule engine.
    ident = f"{rid}/D{n}"
    return [{"id": f"{ident}/E{i}", "parent": ident, "event": ev} for i, ev in enumerate(events, 1)]


def observed_state(view):
    return digest(
        {k: v for k, v in view.items() if k not in ("repeat", "turn", "clock", "ticks", "time_ms")}
    )


def small_step(step):
    # Preserve all the comparable evidence, full chosen action and its explanation.
    for a in step["actions"]:
        if a["id"] == step["action"]["id"]:
            continue
        for k in ("path", "feat", "sal", "base", "targets", "skill", "risk", "cost"):
            a.pop(k, None)
    for a in step["decision"]["scores"]:
        if a["id"] != step["action"]["id"]:
            for k in ("plan", "why", "expected"):
                a.pop(k, None)
    return step


def make_run(pid, epoch, rid, game_seed, policy_seed, scenario, p, memory, carry, arm):
    return dict(
        id=rid,
        player_id=pid,
        epoch=epoch,
        arm=arm,
        profile=p,
        scenario=scenario,
        game_seed=game_seed,
        policy_seed=policy_seed,
        started=now(),
        status="",
        error=None,
        initial={},
        final_meta={},
        start_memory=policy.brief(memory),
        end_memory=policy.brief(memory),
        memory_in=memory,
        memory_out=memory,
        start_carry=carry,
        end_carry=carry,
        steps=[],
        unexpected_steps=0,
        progress=None,
    )


class BadInput(Exception):
    pass


class PolicyFailure(Exception):
    pass


def run_one(
    g,
    p,
    memory,
    carry,
    c,
    scenario,
    game_seed,
    policy_seed,
    epoch,
    rid,
    arm="agent",
    prefix=None,
    override=None,
):
    """Run from scratch, or replay an audited prefix and branch at a chosen action.

    A prefix consists of already logged steps, excluding the branch action. Copies
    are deep so neither learning nor unlocking can escape from an intervention.
    """
    start = time.monotonic()
    carry = "" if c["freeze"] else carry
    pid = p["id"]
    run = make_run(pid, epoch, rid, game_seed, policy_seed, scenario, p, memory, carry, arm)
    mem = deepcopy(memory)
    seen = Counter()
    status = ""
    last_sig = None
    stuck = 0
    diagnostics = {}
    pending = {}
    try:
        g.deadline = start + c["wall_seconds"]
        run["initial"] = g.reset(scenario, game_seed, dict(hero=p["hero"], carry=carry))
        status = run["initial"].get("status", "")
        if status:
            run["progress"] = run["initial"].get("fraction")
        for n in range(1, c["step_cap"] + 1):
            if status:
                break
            t = time.monotonic()
            pending = {"n": n}
            obs = g.observe(pid)
            pending["view"] = obs
            if not isinstance(obs, dict) or not all(
                k in obs for k in ("phase", "scene", "stage", "turn")
            ):
                raise AdapterError("incomplete observation")
            sig = observed_state(obs)
            seen[sig] += 1
            stuck = stuck + 1 if sig == last_sig else 0
            last_sig = sig
            if stuck >= c["softlock"] or seen[sig] > c["max_repeats"]:
                status = "softlock"
                run["error"] = dict(at=n, same_in_a_row=stuck + 1, visits=seen[sig], pending=pending)
                break
            opts = g.actions(obs)
            pending["actions"] = opts
            if not isinstance(opts, list):
                raise AdapterError("bad action set")
            if not opts:
                raise BadInput("no known control and no terminal event")
            ids = {a["id"]: a for a in opts}
            if len(ids) != len(opts):
                raise AdapterError("duplicate action identifiers")
            prior = prefix[n - 1] if prefix and n <= len(prefix) else None
            if prior:
                d = deepcopy(prior["decision"])
            else:
                try:
                    d = policy.choose(p, mem, obs, opts, policy_seed, n, g.plan, arm)
                except AdapterError:
                    raise
                except Exception as e:
                    raise PolicyFailure(str(e)) from e
            if override and n == len(prefix or []) + 1:
                if override not in ids:
                    raise BadInput("alternative unavailable at divergence")
                alt = ids[override]
                d.update(
                    chosen=override,
                    intended=override,
                    reason="干预，替换为当时公开的备选动作",
                    memory=0,
                    expected={"hit": alt.get("hit"), "loss": alt.get("loss")},
                    looked=True,
                    plan={},
                    intervention=True,
                )
            pending["decision"] = d
            if d["chosen"] not in ids:
                raise BadInput("action outside known set")
            a = ids[d["chosen"]]
            budget = {"lag_ms": d["lag_ms"], "step": n}
            y = g.step(a["id"], budget)
            if y.get("input_error"):
                raise BadInput(y["input_error"])
            pending["feedback"] = y
            if "events" not in y:
                raise AdapterError("no event record")
            # The learning API does not receive the hidden post-state, its hash, or a seed.
            public = {k: y[k] for k in ("impact", "status", "stage_result", "loss", "rules") if k in y}
            try:
                update = policy.observe(mem, p, obs, a, d, public)
            except Exception as e:
                raise PolicyFailure(str(e)) from e
            diagnostics = g.diagnostics()
            progress = y.get("progress")
            if progress is not None:
                if not 0 <= progress <= 1:
                    raise AdapterError("invalid progress")
                run["progress"] = progress
            expected = d["expected"]["loss"]
            if expected is not None and y.get("loss") is not None and y["loss"] > expected:
                run["unexpected_steps"] += 1
            events = record_events(rid, n, y.pop("events"))
            y["events"] = events
            t2 = time.monotonic()
            step = dict(
                n=n,
                view=obs,
                action=a,
                actions=opts,
                decision=d,
                feedback=y,
                update=update,
                state=diagnostics["state"],
                origin=diagnostics["origin"],
                elapsed_ms=round((t2 - t) * 1000, 3),
                option_hash=digest(opts),
                choice_hash=prior["choice_hash"] if prior else digest(d),
            )
            step["checksum"] = fingerprint(step)
            if prior:
                for k in ("view", "option_hash", "action", "state", "update", "origin"):
                    if step[k] != prior[k]:
                        raise AdapterError(f"prefix diverged at {n}/{k}")
                if event_values(y) != event_values(prior["feedback"]):
                    raise AdapterError(f"prefix diverged at {n}/feedback")
            run["steps"].append(step)
            status = y["status"]
            if status and status not in ALL:
                raise AdapterError(f"unknown terminal status {status}")
            if status in FAULTS:
                run["error"] = dict(reason=y.get("cause", "unknown"), at=n)
            if t2 > g.deadline:
                raise BudgetTimeout("step did not finish within time limit")
        if not status:
            status = "budget_steps"
    except Exception as err:
        if isinstance(err, BudgetTimeout):
            status = "budget_time"
        elif isinstance(err, EngineCrash):
            status = "game_crash"
        elif isinstance(err, BadInput):
            status = "input_error"
        elif isinstance(err, PolicyFailure):
            status = "policy_error"
        else:
            status = "adapter_error"
        run["error"] = dict(
            reason=str(err)[:900],
            at=len(run["steps"]) + 1,
            pending=pending,
            stack=traceback.format_exc(limit=4)[-2000:],
            engine_log=g.log[-10:],
        )
    if status in COMPLETED:
        policy.finish(mem, p)
        run["memory_out"] = mem
        run["end_memory"] = policy.brief(mem)
        run["final_meta"] = diagnostics.get("progress", {})
        run["end_carry"] = diagnostics.get("carry", "") if not c["freeze"] else ""
        if c["log"] == "compact":
            run["steps"] = [small_step(s) for s in run["steps"]]
    run["status"] = status
    run["elapsed_ms"] = round((time.monotonic() - start) * 1000, 3)
    run["signature"] = record_hash(run)
    return run


def event_values(feedback):
    return dict(feedback, events=[x["event"] for x in feedback["events"]])


def source_id(meta):
    return {k: meta[k] for k in ("adapter", "source_hash", "engine_version")}


def verify_version(m, project=None, exe=None):
    raw = m["source"]
    game_path = project or (
        ROOT / m["project_relative"] if m.get("project_relative") else raw["project"]
    )
    if game_path == "@frozen":
        game_path = ROOT / "archives" / raw["source_hash"]
    meta = probe(game_path, exe or raw["engine"], raw["adapter"])
    if meta["blockers"] or source_id(raw) != source_id(meta):
        raise ValueError(
            "game source, capability checks or engine version changed, start a new experiment"
        )
    if m["protocol"] != PROTOCOL or m["code_hash"] != code_hash(meta["adapter"]):
        raise ValueError(
            "worker code changed. Restore the previous lab version or start another experiment"
        )
    if digest(m["config"]) != m["config_hash"] or plan_hash(m) != m["plan_hash"]:
        raise ValueError("manifest changed after registration")
    return meta


def plan_hash(m):
    return digest(
        {
            k: m[k]
            for k in (
                "id",
                "preset",
                "code_hash",
                "config_hash",
                "scenario",
                "players",
                "epochs",
                "plan",
                "assignments",
                "spec",
                "arm",
                "source",
                "version_tag",
            )
        }
    )


def manifest(
    project,
    preset="smoke",
    exp=None,
    out=None,
    user=None,
    adapter=None,
    exe=None,
    scenario=None,
    reps=None,
    epochs=None,
    filters=None,
    custom=None,
    overrides=None,
    arm="agent",
    version_tag="workspace",
):
    c = profiles.config(user)
    c.update({k: v for k, v in (overrides or {}).items() if v is not None})
    meta = probe(project, exe, adapter)
    if not meta["adapter"] or meta["blockers"]:
        raise ValueError(
            f"Cannot run this project. inspect first. {meta['blockers'] or 'Local adapter required'}"
        )
    _, spec = adapter_for(Path(meta["project"]), meta["adapter"])
    name = scenario or c["scenario"]
    if name == "default":
        name = spec["default"]
    if name not in spec["scenarios"]:
        raise ValueError(f"unknown scenario {name}")
    c["scenario"] = name
    if preset not in c["presets"]:
        raise ValueError("unknown preset")
    nr, n = c["presets"][preset]
    nr = reps if reps is not None else nr
    n = epochs if epochs is not None else n
    if not (0 < n <= 2000 and 0 < nr <= 999):
        raise ValueError("invalid number of replications")
    for k in ("step_cap", "wall_seconds", "workers", "softlock", "max_repeats"):
        if c[k] <= 0:
            raise ValueError(f"invalid {k}")
    ids = profiles.players(c, spec, nr)
    for k, subset in (filters or {}).items():
        if subset:
            selected = set(subset.split(","))
            valid = {str(p[k]) for p in ids}
            if selected - valid:
                raise ValueError(f"unknown {k} {selected - valid}")
            ids = [p for p in ids if str(p[k]) in selected]
    if not ids:
        raise ValueError("no matching players")
    if arm not in ("agent", "random", "greedy", "search"):
        raise ValueError("unrecognized policy")
    if any("__" in q["id"] for q in ids):
        raise ValueError("reserved separator in id")
    tables = profiles.assignments(c, preset, nr, n, custom)
    name_id = clean_id(
        exp
        or time.strftime(f"{meta['adapter']}-{preset}-%Y%m%d-%H%M%S", time.gmtime())
        + f"-{time.time_ns() % 1000000:06}"
    )
    if "__" in name_id:
        raise ValueError("reserved separator in experiment id")
    dst = as_path(out) if out else ROOT / "experiments" / name_id
    if dst.is_relative_to(Path(meta["project"])):
        raise ValueError("use an output directory outside the game")
    m = dict(
        protocol=PROTOCOL,
        registered=now(),
        id=name_id,
        lab=VERSION,
        version_tag=version_tag,
        code_hash=code_hash(meta["adapter"]),
        config_hash=digest(c),
        config=c,
        source=meta,
        spec=spec,
        preset=preset,
        players=ids,
        epochs=n,
        plan=n * len(ids),
        assignments=tables,
        scenario=dict(id=name, options=c.get("scenario_options", {})),
        arm=arm,
        metrics_hash=files_hash(ROOT, [ROOT / "docs" / "metrics.tsv", ROOT / "docs" / "model.md"]),
    )
    if Path(meta["project"]).is_relative_to(ROOT):
        m["project_relative"] = str(Path(meta["project"]).relative_to(ROOT))
    m["plan_hash"] = plan_hash(m)
    if dst.exists() and any(dst.iterdir()):
        raise ValueError(f"{dst} already exists. Use resume")
    dst.mkdir(parents=True, exist_ok=True)
    # Exclusive creation reserves a new ID, including under concurrent invocations.
    (dst / ".created").touch(exist_ok=False)
    dump(dst / "manifest.json", m)
    return dst, m


def worker_count(desired, n):
    if desired < 1:
        raise ValueError("workers must be positive")
    return min(desired, n, 6, max(1, (os.cpu_count() or 2) - 1))


def rss():
    scale = 1024**2 if sys.platform == "darwin" else 1024
    return {
        k: round(resource.getrusage(who).ru_maxrss / scale, 2)
        for k, who in [
            ("python_mib", resource.RUSAGE_SELF),
            ("largest_child_mib", resource.RUSAGE_CHILDREN),
        ]
    }


def check_run(r, m, p, epoch, mem, carry):
    row = m["assignments"][p["replica"]]
    return (
        r["id"] == episode_id(m["id"], p["id"], epoch)
        and r["epoch"] == epoch
        and r["player_id"] == p["id"]
        and r["profile"] == p
        and r["status"] in ALL
        and r["game_seed"] == row["seeds"][epoch - 1]
        and r["policy_seed"] == row["policy"][epoch - 1]
        and r["arm"] == m["arm"]
        and r["scenario"] == m["scenario"]
        and r["memory_in"] == mem
        and r["start_carry"] == carry
        and r["start_memory"] == policy.brief(mem)
        and r["end_memory"] == policy.brief(r["memory_out"])
        and integrity(r)
    )


def execute(
    path, m=None, workers=None, through=None, start=1, select=None, quiet=False, project=None, exe=None
):
    """One serial lane per player. Checkpoint equality is checked before continuation."""
    path = exp_path(path)
    m = m or load(path / "manifest.json")
    c = m["config"]
    finish = m["epochs"] if through is None else int(through)
    if not 1 <= start <= finish <= m["epochs"]:
        raise ValueError("invalid epoch range")
    ids = {p["id"] for p in m["players"]}
    active = set(select.split(",")) if select else ids
    if active - ids:
        raise ValueError(f"unknown IDs {active - ids}")
    nw = worker_count(workers if workers is not None else c["workers"], len(active))
    meta = verify_version(m, project, exe)
    began = time.monotonic()
    tracker = dict(
        started=now(),
        planned=m["plan"],
        workers=nw,
        total=0,
        reused=0,
        steps=0,
        bytes=0,
        errors=[],
        ended_by_choice=[],
        status=Counter(),
        retakes=Counter(),
    )
    gate = threading.Lock()
    cancel = threading.Event()
    progress_file = path / "status.json"
    last = [-1.0]

    def publish(force=False):
        elapsed = time.monotonic() - began
        if not force and elapsed - last[0] < 4:
            return
        tracker.update(
            elapsed_s=round(elapsed, 2),
            updated=now(),
            pending=m["plan"]
            - tracker["total"]
            - sum(x["remaining"] for x in tracker["ended_by_choice"]),
        )
        tracker.update(rss())
        dump(progress_file, tracker)
        if not quiet:
            print(
                f"{m['id']}  {tracker['total']}/{m['plan']}  {elapsed:.1f}s  {dict(tracker['status'])}",
                file=sys.stderr,
                flush=True,
            )
        last[0] = elapsed

    def lane(batch):
        g = None
        games = 0
        try:
            for p in batch:
                pid = p["id"]
                mem = policy.blank()
                carry = ""
                row = m["assignments"][p["replica"]]
                previous = sorted((path / "runs" / pid).glob("*.json.gz"))
                if (
                    previous != [run_path(path, pid, n) for n in range(1, len(previous) + 1)]
                    or len(previous) > m["epochs"]
                ):
                    raise RuntimeError(f"checkpoint gap or duplicate at {pid}")
                if pid in active and len(previous) < start - 1:
                    raise RuntimeError(f"{pid} requires a contiguous memory prefix through {start - 1}")
                end = max(len(previous), finish if pid in active else 0)
                for n in range(1, end + 1):
                    if cancel.is_set():
                        return
                    f = run_path(path, pid, n)
                    old = n <= len(previous)
                    if old:
                        run = load(f)
                        if not check_run(run, m, p, n, mem, carry):
                            raise RuntimeError(f"invalid checkpoint {f}")
                    else:
                        if g is None:
                            g = Godot(meta)
                            games = 0
                        games += 1
                        run = run_one(
                            g,
                            p,
                            mem,
                            carry,
                            c,
                            m["scenario"],
                            row["seeds"][n - 1],
                            row["policy"][n - 1],
                            n,
                            episode_id(m["id"], pid, n),
                            m["arm"],
                        )
                        if f.exists():
                            raise RuntimeError(f"concurrent write {f}")
                        dump(f, run)
                        if run["status"] in FAULTS + ("budget_time",) or games >= 96:
                            g.close()
                            g = None
                    mem = run["memory_out"]
                    carry = run["end_carry"]
                    voluntary = None
                    if not c["forced"] and n < m["epochs"] and run["status"] in NATURAL:
                        probability = policy.repeat_probability(p["traits"], run)
                        roll = stream("retry", c["master"], pid, n).random()
                        voluntary = roll < probability
                    with gate:
                        tracker["reused"] += int(old)
                        tracker["steps"] += len(run["steps"])
                        tracker["bytes"] += f.stat().st_size
                        tracker["total"] += 1
                        tracker["status"][run["status"]] += 1
                        if run["status"] not in COMPLETED:
                            tracker["errors"].append(
                                dict(
                                    run=run["id"],
                                    status=run["status"],
                                    reason=(run.get("error") or {}).get("reason", "")[:200],
                                )
                            )
                        if voluntary is not None:
                            tracker["retakes"]["continue" if voluntary else "stop"] += 1
                        if voluntary is False:
                            if len(previous) > n:
                                raise RuntimeError("checkpoint after voluntary exit")
                            tracker["ended_by_choice"].append(
                                dict(
                                    player=pid,
                                    epoch=n,
                                    remaining=m["epochs"] - n,
                                    probability=probability,
                                    draw=roll,
                                )
                            )
                        publish()
                    if voluntary is False:
                        break
        finally:
            if g:
                g.close()

    with writer(path):
        with ThreadPoolExecutor(nw) as pool:
            jobs = [pool.submit(lane, m["players"][i::nw]) for i in range(nw)]
            try:
                from concurrent.futures import as_completed

                for j in as_completed(jobs):
                    j.result()
            except BaseException:
                cancel.set()
                raise
        tracker["completed_at"] = now()
        publish(True)
        journal = path / "attempts"
        dump(journal / (str(time.time_ns()) + ".json"), tracker)
    return tracker
