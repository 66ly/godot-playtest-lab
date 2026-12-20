"""Select finite, logged alternatives for priority signals. Never edit the sample."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from playtest.common import dump, exp_path, load
from playtest.engine import run_path, verify_version
from playtest.replay import do_branch


def candidate(r, key, focus=None):
    ranked = []
    for step in r["steps"]:
        a = step["action"]
        y = step["feedback"]
        if a["kind"] != "play":
            continue
        k = step["n"]
        states = {x["id"] for x in step["decision"]["scores"]}
        for b in step["actions"]:
            if b["kind"] != "play" or b["id"] == a["id"]:
                continue
            if a.get("loss") is None or b.get("loss") is None:
                continue
            cheaper = a["loss"] - b["loss"]
            delta = (b.get("hit", 0) or 0) - (a.get("hit", 0) or 0)
            if key == "cost":
                settled = step.get("cost_audit", {}).get("amounts", {})
                if not y.get("fee") or settled.get(b["id"]) != 0 or cheaper < 0 or delta < 0:
                    continue
            elif key in ("retry", "frustration", "cue"):
                if k < max(1, len(r["steps"]) - 9):
                    continue
                if step["view"]["scene"] != r["steps"][-1]["view"]["scene"]:
                    continue
                if not (cheaper > 0 or delta >= 2 and cheaper >= 0):
                    continue
            elif key in ("repetition", "boredom", "easy"):
                if a["method"] == b["method"] or delta < -1 or cheaper < 0:
                    continue
            else:
                continue
            # Choose on current preview only. No branch result used in selection.
            rank = (k == focus, b["id"] in states, cheaper * 2 + delta, k, b["id"])
            ranked.append((rank, k, b["id"]))
    return max(ranked)[1:] if ranked else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--experiment", required=True)
    parser.add_argument("--project", default="@frozen")
    parser.add_argument("--cases", type=int, default=3)
    parser.add_argument("--repeat", type=int, default=4)
    a = parser.parse_args()
    collect(a)


def collect(a):
    path = exp_path(a.experiment)
    m = load(path / "manifest.json")
    z = load(path / "analysis" / "overview.json")
    meta = verify_version(m, a.project)
    records = []
    for issue in z["risks"]:
        root = issue["evidence"]
        if not root or not issue.get("ids") or not issue.get("runs"):
            records.append(dict(issue=issue["code"], reason="没有可定位的决策点"))
            continue
        focus = root["run"].split("__")[1]
        order = [focus] + [p for p in issue["ids"] if p != focus]
        count = 0
        for pid in order:
            epochs = issue["runs"][pid]
            if pid == focus:
                epochs = [root["epoch"]] + [i for i in epochs if i != root["epoch"]]
            for ep in epochs:
                r = load(run_path(path, pid, ep))
                if issue["code"] == "cost":
                    from playtest.capture import extension

                    plug = extension(m)
                    if plug and hasattr(plug, "sidecar"):
                        side = plug.sidecar(path, m, pid)
                        if side:
                            plug.annotate(r, side)
                chosen = candidate(r, issue["code"], root["n"] if r["id"] == root["run"] else None)
                if not chosen:
                    continue
                n, alternative_id = chosen
                result = do_branch(path, m, r, n, meta, issue["code"], alternative_id, a.repeat)
                if not result.get("ok"):
                    raise ValueError(result)
                count += 1
                print(
                    issue["code"],
                    r["id"],
                    n,
                    alternative_id,
                    result["delta"],
                    result["rescued"],
                    result["reversed"],
                    flush=True,
                )
                records.append(
                    dict(
                        issue=issue["code"], token=result["token"], id=r["id"], n=n, alt=alternative_id
                    )
                )
                break
            if count >= a.cases:
                break
        if not count:
            records.append(dict(issue=issue["code"], reason="当前预算内未找到满足条件的公开替代输入"))
    dump(
        path / "branches" / "selection.json", dict(limit=a.cases, replicates=a.repeat, records=records)
    )
    return records


if __name__ == "__main__":
    main()
