"""Stream the local, audited per-person event packets. Never execute report JS."""

import base64
import gzip
import hashlib
import json
from collections import Counter

from .common import clean_id, compact, exp_path, load
from .engine import plan_hash
from .present import cmd, command_opts, uri


def packets(path, who, index):
    pid = clean_id(who)
    file = path / "report" / "data" / (pid + ".js")
    if not index["episodes"]:
        return []
    binary = file.read_bytes()
    head = b"window.TRACES="
    if hashlib.sha256(binary).hexdigest() != index["reader_hash"] or not binary.startswith(head):
        raise ValueError(pid + " page packet mismatch. Rebuild the report.")
    blobs = json.loads(binary[len(head) :])
    if len(blobs) != len(index["episodes"]):
        raise ValueError(pid + " missing history")
    return blobs


def examine(a):
    """Count matching events and distinct parent actions, sessions and players."""
    path = exp_path(a.experiment)
    m = load(path / "manifest.json")
    z = load(path / "analysis/overview.json")
    if plan_hash(m) != z["plan_hash"] or m["plan_hash"] != z["plan_hash"]:
        raise ValueError("stale report")
    if not 1 <= a.limit <= 1000:
        raise ValueError("--limit must be in 1..1000")
    if a.epoch is not None and not 1 <= a.epoch <= m["epochs"]:
        raise ValueError("invalid epoch")
    selected = [
        p
        for p in m["players"]
        if all(
            not crit or crit == p[k]
            for k, crit in [("id", a.player), ("ability", a.ability), ("taste", a.taste)]
        )
    ]
    if not selected:
        raise ValueError("no such player or cohort")
    opts = command_opts(path, m)
    found_ids = set()
    users = set()
    runs = set()
    covered_runs = 0
    found_steps = 0
    examples = []
    kinds = Counter()
    by_time = Counter()
    # The byte-level test only rejects definitely absent JSON values. Every
    # positive hit is verified by decoding the event and the complete parent step.
    needle = compact(a.event).encode() if a.event else None
    for p in selected:
        pid = p["id"]
        history = load(path / "analysis" / "players" / (pid + ".json.gz"))
        episodes = history["episodes"]
        picked = [
            i
            for i, r in enumerate(episodes)
            if (a.epoch is None or r["epoch"] == a.epoch) and (not a.scene or a.scene in r["scenes"])
        ]
        if not picked:
            continue
        data = packets(path, pid, history)
        for i in picked:
            r = episodes[i]
            raw = gzip.decompress(base64.b64decode(data[i], validate=True))
            if needle and needle not in raw and a.turn is None and not a.action:
                if raw != b"[]":
                    covered_runs += 1
                    users.add(pid)
                continue
            exposed = False
            for s in json.loads(raw):
                v = s["v"]
                title = s["a"]["title"]
                if a.scene and a.scene != v["scene"] or a.turn is not None and a.turn != v["turn"]:
                    continue
                if a.action and a.action.casefold() not in title.casefold():
                    continue
                exposed = True
                any_event = False
                for j, ev in enumerate(s["events"], 1):
                    kind = ev.get("type") or "event"
                    if a.event and kind != a.event:
                        continue
                    if a.text and a.text.casefold() not in str(ev.get("text") or "").casefold():
                        continue
                    kinds[kind] += 1
                    by_time[r["epoch"]] += 1
                    found_ids.add(pid)
                    runs.add(r["run"])
                    any_event = True
                    if len(examples) >= a.limit:
                        continue
                    site = dict(run=r["run"], epoch=r["epoch"], n=s["n"])
                    item = dict(
                        **site,
                        player_id=pid,
                        scene=v["scene"],
                        turn=v["turn"],
                        action=title,
                        status=r["status"],
                        origin=s["origin"],
                        expected=s["d"].get("expected"),
                        settlement={k: s["y"].get(k) for k in ("impact", "loss", "progress")},
                        event=ev,
                        event_id=r["run"] + "/D" + str(s["n"]) + "/E" + str(j),
                        html=str(path / "report" / uri(site, ev=j)),
                        replay=cmd(site, opts),
                        evidence="python3 -m playtest evidence --run "
                        + r["run"]
                        + " --decision "
                        + str(s["n"])
                        + opts["external"],
                    )
                    examples.append(item)
                found_steps += int(any_event)
            if exposed:
                covered_runs += 1
                users.add(pid)
    count = sum(kinds.values())
    return dict(
        ok=True,
        experiment=m["id"],
        source="saved main episodes only",
        registered_people=len(selected),
        observed_people=len(users),
        observed_episodes=covered_runs,
        matched_people=len(found_ids),
        matched_episodes=len(runs),
        matched_decisions=found_steps,
        matched_events=count,
        event_types=dict(kinds),
        events_by_epoch=dict(sorted(by_time.items())),
        omitted=count - len(examples),
        examples=examples,
        scope="场景、回合和动作限定可观察样本。类型与事件文字筛选命中项。每个事件只计一次，含故障前已保存的步骤。示例按注册身份、局序和结算顺序取前若干条。",
    )
