"""Read completed matched studies. Select a cohort by protocol, never by its effect."""

from collections import defaultdict

from ..common import load, seed


def _observations(rows, lookup, code):
    result = defaultdict(list)
    for row in rows:
        if row["contrast"] != code:
            continue
        a, b = lookup[row["left"]], lookup[row["right"]]
        for field in (
            "player_id",
            "policy_seed",
            "game_seed",
            "role",
            "tier",
            "carry",
            "initial",
            "ability",
            "taste",
            "replica",
        ):
            if a[field] != b[field]:
                raise ValueError("Unmatched starting conditions: " + field)
        if code == "planning" and a["memory"] != b["memory"]:
            raise ValueError("Planning comparison changed memory")
        if a["status"] not in ("win", "loss") or b["status"] not in ("win", "loss"):
            continue
        left, right = int(a["status"] == "win"), int(b["status"] == "win")
        if (left, right, left - right) != tuple(
            int(row[key]) for key in ("left_rate", "right_rate", "success")
        ):
            raise ValueError("Paired outcome mismatch")
        result[row["player_id"]].append(
            {
                "round": int(row.get("round", 1)),
                "left": left,
                "right": right,
                "tested": int(a["evaluated"]) > 0,
                "delta": left - right,
            }
        )
    return result


def studies(folder):
    """Prefer a complete unseen replication, then the original fresh-map control.

    Keep a separate entry for each study. Never pool reused players or duplicate arms.
    """
    from ..pairs import sources

    candidates = {"mastery": [], "planning": []}
    for basis in ("replicates", "controls"):
        for file in sorted(folder.glob(basis + "/*/summary.json")):
            root = file.parent
            summary = load(file)
            subkey = "results" if basis == "replicates" else "contrasts"
            names = {
                "mastery": "memory" if basis == "replicates" else "transfer",
                "planning": "planning",
            }
            if not any(code in summary[subkey] for code in names.values()):
                continue
            _, manifest, meta, paired, logs = sources(folder, basis, root.name)
            plan = load(root / "plan.json")
            config = manifest["config"]
            for dim, code in names.items():
                if code not in summary[subkey]:
                    continue
                outcomes = _observations(paired, logs, code)
                total = sum(map(len, outcomes.values()))
                # The net effect belongs to the original paired experiment. Its
                # interval uses that study's own registration and random stream.
                net_design = {
                    "seed": config["stats_seed"],
                    "draws": 1200,
                    "min_blocks": config["thresholds"]["interval_clusters"],
                }
                if basis == "replicates":
                    net_design = {
                        "seed": seed(config["stats_seed"], root.name, code),
                        "draws": plan["bootstrap"],
                        "min_blocks": plan["min_blocks"],
                    }
                record = {
                    "net_design": net_design,
                    "basis": basis,
                    "name": root.name,
                    "contrast": code,
                    "key": meta["key"],
                    "epoch": meta["epoch"],
                    "rounds": meta["rounds"],
                    "n": total,
                    "people": len(outcomes),
                    "pairs": dict(outcomes),
                    "missing": meta["tallies"][code] - total,
                    "has_page": (root / "pairs/index.html").is_file(),
                    "faults": int(summary.get("faults", 0)),
                }
                candidates[dim].append(record)

    selected = {}
    metadata = {}
    for k, rows in candidates.items():
        # A tiny follow-up on one subgroup must not displace a full cohort.
        rows.sort(
            key=lambda s: (
                bool(s["faults"]),
                -s["people"],
                s["basis"] != "replicates",
                -s["rounds"],
                -s["epoch"],
                s["name"],
            )
        )
        metadata[k] = []
        for source in rows:
            cases = [u for matches in source["pairs"].values() for u in matches]
            metadata[k].append(
                {
                    **{field: value for field, value in source.items() if field != "pairs"},
                    "gain": sum(t["delta"] > 0 for t in cases),
                    "loss": sum(t["delta"] < 0 for t in cases),
                    "tested": sum(t["tested"] for t in cases),
                }
            )
        selected[k] = rows[0]["pairs"] if rows else {}
    return selected, metadata
