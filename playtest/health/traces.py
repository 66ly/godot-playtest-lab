"""Compact, versioned observations on alternatives visible BEFORE each input."""

import importlib.util
from collections import Counter
from pathlib import Path

from .. import ROOT
from ..common import clean_id, digest, dump, files_hash, load
from ..engine import run_path
from ..stats import group


def adapter_file(m):
    name = clean_id(m["spec"].get("domain", m["source"]["adapter"]))
    folder = ROOT / "adapters" / name
    script = folder / "health.py"
    if (
        folder.is_symlink()
        or script.is_symlink()
        or not script.resolve().is_relative_to(ROOT / "adapters")
    ):
        raise ValueError("Unsafe health adapter path")
    return script


def adapter_for(m):
    path = adapter_file(m)
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("local_health_" + path.parent.name, path)
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    return adapter


def observe(run, adapter=None):
    counts, examples = Counter(), {}
    shown, chosen = Counter(), Counter()
    for step in run["steps"]:
        options = step["actions"]
        chosen_action = step["action"]
        kind = chosen_action["kind"]
        offers = {a["method"] for a in options if a["kind"] == "build" and a.get("method")}
        if offers:
            shown.update(offers)
            if kind == "build" and chosen_action.get("method") in offers:
                chosen[chosen_action["method"]] += 1
                examples.setdefault("offers", step["n"])
        if kind not in ("play", "tool", "pass"):
            continue
        candidates = [a for a in options if a["kind"] in ("play", "tool", "pass")]
        if not candidates:
            continue
        counts["inputs"] += 1
        if not any(a["kind"] == "play" for a in candidates):
            counts["no_play"] += 1
            examples.setdefault("no_play", step["n"])
        examples.setdefault("input", step["n"])
        if any(a.get("effect") in ("", None) for a in candidates):
            counts["missing"] += 1
            continue
        counts["comparable"] += 1
        if len(candidates) > 1:
            counts["multiple"] += 1
            # Do not give duplicate buttons extra weight.
            if len({a["effect"] for a in candidates}) == 1:
                counts["cosmetic"] += 1
                examples.setdefault("cosmetic", step["n"])
            examples.setdefault("multiple", step["n"])
        if len({a["effect"] for a in candidates}) < 2:
            counts["one_effect"] += 1
            examples.setdefault("one_effect", step["n"])
        examples.setdefault("comparable", step["n"])
    hook = getattr(adapter, "observe", None)
    return dict(
        counts=dict(counts),
        examples=examples,
        shown=dict(shown),
        chosen=dict(chosen),
        adapter=hook(run) if hook else {},
    )


def attach(path, m, rows, adapter, refresh=False):
    """Re-use the roster's verified run stamp. Never alter a source episode."""
    root = Path(__file__).parent
    key = (files_hash(root, [Path(__file__)]), files_hash(ROOT, [adapter_file(m)]))
    result = []
    for pid, episodes in group(rows, lambda r: r["player_id"]).items():
        pid = clean_id(pid)
        cache = path / "analysis" / "health-cache" / (pid + ".json.gz")
        pack = load(path / "analysis" / "players" / (pid + ".json.gz"))
        raw = {r["run"]: r for r in pack["episodes"]}
        if len(raw) != len(episodes) or any(
            raw[r["run"]]["signature"] != r["signature"] for r in episodes
        ):
            raise ValueError("Mismatched episode cache for " + pid)
        stamp = digest(
            [key, m["plan_hash"], pack["stamp"], [(r["run"], r["signature"]) for r in episodes]]
        )
        saved = load(cache) if cache.is_file() and not refresh else {}
        data = saved.get("data", {})
        if saved.get("stamp") != stamp or saved.get("checksum") != digest(data):
            data = {}
            for row in episodes:
                if not row["valid"]:
                    continue
                run = load(run_path(path, pid, row["epoch"]))
                if run["id"] != row["run"] or run["signature"] != row["signature"]:
                    raise ValueError("Trace does not match measurements for " + pid)
                data[row["run"]] = observe(run, adapter)
            dump(cache, dict(stamp=stamp, data=data, checksum=digest(data)))
        result.extend(
            dict(r, builds=raw[r["run"]]["builds"], trace=data[r["run"]] if r["valid"] else {})
            for r in episodes
        )
    return result
