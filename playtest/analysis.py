"""Aggregate by identity, matched seed blocks, and actual content exposure."""

from collections import Counter, defaultdict
from itertools import combinations

from .common import load, stream
from .diagnosis import RISKS, grouped
from .stats import dist, equal, estimate, group, mean, ratio, write_csv

METRICS = [
    "success",
    "progress",
    "choices",
    "margin",
    "dominant",
    "novelty",
    "repeat",
    "familiar",
    "surprise",
    "unexpected",
    "reproduce",
    "burst",
    "setup",
    "avoid",
    "recovery",
    "wait",
    "recurrence",
    "retry_cost",
    "hazard",
    "self_cost",
    "slip_cost",
    "reaction_rate",
    "turns",
    "inputs",
]


def controls(path, m):
    out = []
    quick = {}
    for f in sorted(path.glob("controls/*/summary.json")):
        x = load(f)
        if x["experiment"] != m["id"] or load(f.parent / "plan.json")["experiment"] != m["plan_hash"]:
            raise ValueError("control or experiment version mismatch")
        rows = load(f.parent / "episodes.json.gz")
        for tier, subset in group(rows, lambda r: str(r["tier"])).items():
            light = [r for r in subset if r["case"] == "greedy" and r["success"] is not None]
            if len({r["replica"] for r in light}) >= m["config"]["thresholds"]["interval_clusters"]:
                quick.setdefault(tier, {})["simple"] = equal(light, "success")
        if "planning" in x["contrasts"]:
            for tier, c in x["contrasts"]["planning"]["splits"]["tier"].items():
                if (
                    c["testable"]
                    and c["success"]["blocks"] >= m["config"]["thresholds"]["interval_clusters"]
                ):
                    quick.setdefault(tier, {}).update(plan=c["success"]["estimate"], paired=c["pairs"])
        out.append(x)
    return out, quick


def ratios(rows, player_count):
    return dict(
        people=len({r["player_id"] for r in rows}),
        episodes=len(rows),
        finished=sum(r["success"] is not None for r in rows),
        wins=sum(r["success"] == 1 for r in rows),
        reach=ratio(len({r["player_id"] for r in rows}), player_count),
    )


def curve(rows, n, t, group_keys=("epoch",), intervals=False):
    groups = group(rows, lambda r: tuple(r[k] for k in group_keys))
    values = []
    for codes, subset in sorted(groups.items(), key=lambda row: tuple(str(k) for k in row[0])):
        z = dict(zip(group_keys, codes))
        z.update(ratios(subset, n))
        people = group(subset, lambda r: (r["ability"], r["taste"], r["player_id"]))
        by_group = group(people.items(), lambda x: x[0][:2])
        for col in METRICS + ["plays", "stage_count", "unexpected_steps"]:
            z[col] = mean(
                mean(mean(r.get(col) for r in lane) for _, lane in samples)
                for samples in by_group.values()
            )
        z.update(
            choices_n=sum(r["n_choices"] for r in subset),
            outcomes=dist(r["progress"] for r in subset),
            steps=dist(r["inputs"] for r in subset),
            reactions=sum(r["reaction_steps"] for r in subset),
        )
        if intervals:
            z["estimate"] = estimate(
                subset, "success", t["stats_seed"], t["thresholds"]["interval_clusters"], 700
            )
        values.append(z)
    if group_keys in (("epoch",), ("tier",)):
        values.sort(key=lambda r: r[group_keys[0]] or 0)
    return values


def stage_table(stages, people, episodes, cols, stats, interval=True):
    result = []
    for k, sample in group(stages, lambda x: tuple(x[c] for c in cols)).items():
        z = dict(zip(cols, k))
        reached = {r["player_id"] for r in sample}
        appearances = {r["run"] for r in sample}
        answered = [r for r in sample if r["success"] is not None]
        z.update(
            people=len(reached),
            reach=ratio(len(reached), people),
            reached_runs=len(appearances),
            run_reach=ratio(len(appearances), episodes),
            observations=len(sample),
            finished=len(answered),
            success=equal(answered, "success"),
            won=sum(x["success"] for x in answered),
            lost=sum(x["success"] == 0 for x in answered),
            turns=dist(r["turns"] for r in sample),
            choices=equal(sample, "choices"),
            damage=mean(r["loss"] for r in sample),
            familiar=mean(r["novel"] == 0 for r in sample),
            seed_blocks=len({r["replica"] for r in sample}),
            example=sample[0]["run"],
            step=sample[0]["start"],
        )
        if interval:
            z["estimate"] = estimate(
                answered, "success", stats["stats_seed"], stats["thresholds"]["interval_clusters"], 650
            )
        result.append(z)
    return sorted(result, key=lambda r: tuple(str(r[k]) for k in cols))


def retry_issue(rows, cfg, primary):
    """Only compare late failures at one scene in one destination tier."""
    c = cfg["retry"]
    stage_rows = defaultdict(list)
    counts = Counter()
    for r in rows:
        counts[r["tier"]] += 1
        if not r.get("limit") or r["limit"] < 2:
            continue
        for st in r["stages"]:
            if st["success"] == 0 and (r["status"] != "loss" or st["end"] != r["last_step"]):
                continue
            if st["success"] is None or (st["stage"] - 1) / r["limit"] < c["min_progress"]:
                continue
            stage_rows[(r["tier"], st["scene"], st["stage"])].append((r, st))

    def summary(items, total):
        fail = sum(st["success"] == 0 for _, st in items)
        num = len({r["player_id"] for r, st in items})
        affected = len({r["player_id"] for r, st in items if st["success"] == 0})
        share = ratio(fail, len(items))
        reach = ratio(len(items), total)
        return dict(
            exposed=num,
            affected=affected,
            episodes=len(items),
            failures=fail,
            rate=share,
            reach=reach,
            blocks=len({r["replica"] for r, st in items}),
            qualifies=bool(
                num >= c["min_exposed"]
                and share >= c["min_conditional_failure"]
                and (reach or 0) >= c["min_reach"]
            ),
        )

    options = []
    discovery = set(cfg["discovery_replicas"])
    total = Counter(r["tier"] for r in rows if r["replica"] in discovery)
    # Freeze the candidate using only discovery rows. Do not fish on holdout.
    for (tier, scene, stage), items in stage_rows.items():
        early = summary([(r, s) for r, s in items if r["replica"] in discovery], total[tier])
        if early["qualifies"]:
            options.append((early["failures"], tier, scene, stage, early))
    if not options:
        return []
    _, tier, scene, stage, early = max(options, key=lambda x: x[0])
    items = stage_rows[(tier, scene, stage)]
    later = summary(
        [(r, s) for r, s in items if r["replica"] in cfg["confirmation_replicas"]],
        counts[tier] - total[tier],
    )
    report = summary(items, counts[tier])
    confirmed = later["qualifies"] and min(early["blocks"], later["blocks"]) >= cfg["enough_blocks"]
    core = summary([(r, s) for r, s in items if r["taste"] in primary], counts[tier])
    failures = [r for r, s in items if s["success"] == 0]
    if not failures:
        return []
    ids = group(failures, lambda r: r["player_id"])
    point = min(failures, key=lambda r: (r["epoch"], r["last_step"]))["end_point"]
    return [
        dict(
            code="retry",
            label=f"{scene} 的后段重试成本",
            signal=f"目标档 {tier} 第 {stage} 段，{report['episodes']} 次到达中 {report['failures']} 次未通过。",
            severity="优先核对" if confirmed else "探索",
            affected=report["affected"],
            exposed=report["exposed"],
            core=core["affected"],
            core_exposed=core["exposed"],
            sample=report,
            discovery=early,
            replication=later,
            against="只统计到达者。强挑战可能正合部分受众需要，开局损耗、构筑与控制预算也会影响结果。",
            test="不改难度，先给失败回放增加一次最后安全选择的对比。复测复发率和重回该处的决策成本。",
            trade="过多复盘提示会打断快速重试，应允许直接略过。",
            qualification="独立后半批也达标" if confirmed else "探索性，未通过或尚无独立复核",
            source=cfg["version"],
            ids=sorted(ids),
            runs={p: [r["epoch"] for r in rs] for p, rs in ids.items()},
            evidence=point,
        )
    ]


def crossover(controls, cfg):
    """Find opposing signs within a factor, not unrelated group means."""
    valid = []
    for suite in controls:
        for code, info in suite["contrasts"].items():
            for dim in ("taste", "ability", "role"):
                for (ka, a), (kb, b) in combinations(info["splits"][dim].items(), 2):
                    left = a["success"]
                    right = b["success"]
                    x = left["estimate"]
                    y = right["estimate"]
                    if x is None or y is None or x * y >= 0:
                        continue
                    if (
                        min(abs(x), abs(y)) < cfg["min_effect"]
                        or min(left["blocks"], right["blocks"]) < cfg["min_n"]
                    ):
                        continue
                    strong = all(
                        z["interval95"] and z["interval95"][0] * z["interval95"][1] > 0
                        for z in (left, right)
                    )
                    obs = []
                    for k, arm, delta in [(ka, a, x), (kb, b, y)]:
                        pair = arm["examples"]["1" if delta > 0 else "-1"]
                        obs.append(
                            dict(
                                group=k,
                                value=delta,
                                n=arm["pairs"],
                                interval=arm["success"]["interval95"],
                                evidence=pair,
                            )
                        )
                    valid.append(
                        dict(
                            name=info["label"],
                            dimension=dim,
                            groups=obs,
                            confirmed=strong,
                            gap=abs(x - y),
                            code=code,
                        )
                    )
    return sorted(valid, key=lambda r: (-int(r["confirmed"]), -r["gap"]))[:4]


def control_brief(x):
    ar = {
        k: {v: s[v] for v in ("n", "status", "success", "progress", "planning_used", "ability")}
        for k, s in x["arms"].items()
    }
    contrasts = {
        k: {
            v: s[v]
            for v in (
                "label",
                "pairs",
                "success",
                "progress",
                "testable",
                "improved",
                "worse",
                "same",
                "left",
                "right",
                "examples",
            )
        }
        for k, s in x["contrasts"].items()
    }
    return dict(name=x["name"], counts=x["counts"], epoch=x["epoch"], arms=ar, contrasts=contrasts)


def controls_person(controls, pid):
    out = []
    for suite in controls:
        for code, cs in suite["contrasts"].items():
            if pid in cs["by_player"]:
                x = cs["by_player"][pid]
                out.append(dict(x, code=code, label=cs["label"]))
    return out


def retention(rows, m, status):
    if m["config"]["forced"]:
        return None
    from .policy import repeat_probability

    profiles = {p["id"]: p for p in m["players"]}
    result = []
    for delta in (-0.15, 0, 0.15):
        rounds = []
        for row in rows:
            if row["epoch"] >= m["epochs"] or row["success"] is None:
                continue
            traits = profiles[row["player_id"]]["traits"].copy()
            traits["patience"] = max(0, min(1, traits["patience"] + delta))
            x = repeat_probability(
                traits,
                dict(
                    status=row["status"],
                    epoch=row["epoch"],
                    unexpected_steps=row["sum_unexpected"] or 0,
                ),
            )
            roll = stream("retry", m["config"]["master"], row["player_id"], row["epoch"]).random()
            rounds.append(roll < x)
        result.append(
            dict(
                patience_delta=delta,
                retake=mean(rounds),
                continued=sum(rounds),
                opportunities=len(rounds),
            )
        )
    return dict(
        observed=status.get("retakes", {}),
        scenarios=result,
        caveat="只用实际到达的重试节点做单步敏感性分析，改变耐心后没有伪造未来局。",
    )


def summarize(path, m, status, players, rows, controls, plugin, reg):
    t = m["config"]
    good = [r for r in rows if r["valid"]]
    stages = [
        dict(
            st,
            run=r["run"],
            epoch=r["epoch"],
            tier=r["tier"],
            replica=r["replica"],
            ability=r["ability"],
            taste=r["taste"],
            player_id=r["player_id"],
        )
        for r in good
        for st in r["stages"]
    ]
    successful = [r for r in good if r["success"] == 1]
    failures = [r for r in good if r["success"] == 0]
    people = sum(bool(p["complete"]) for p in players)
    exposure = Counter()
    transitions = Counter()
    for r in good:
        exposure.update(r["phases"])
        transitions.update(r["transitions"])
    coverage = {
        phase: dict(
            episodes=exposure[phase], people=len({r["player_id"] for r in good if phase in r["phases"]})
        )
        for phase in sorted(set(exposure) | set(m["spec"].get("phases", [])))
    }
    skip = sum(r["remaining"] for r in status.get("ended_by_choice", []))
    totals = dict(
        plan=m["plan"],
        people_scheduled=len(m["players"]),
        people=people,
        identities=sum(bool(p["episodes"]) for p in players),
        episodes=len(rows),
        pending=m["plan"] - len(rows) - skip,
        skipped=skip,
        complete=len(good),
        finished=len(successful) + len(failures),
        wins=len(successful),
        losses=len(failures),
        exceptions=len(rows) - len(good),
        events=sum(r["events"] for r in rows),
        steps=sum(r["decisions"] for r in rows),
        stops=dict(Counter(r["status"] for r in rows)),
        scenes=len({s["scene"] for s in stages}),
        stages=len(stages),
        played=sum(r["plays"] for r in good),
        memory_cases=sum(bool(p.get("memory_case")) for p in players),
    )
    metrics = {
        k: estimate(good, k, t["stats_seed"], t["thresholds"]["interval_clusters"]) for k in METRICS
    }
    for k in ("gain", "slope", "gain10", "slope10", "pooled_repeat", "build"):
        metrics[k] = estimate(players, k, t["stats_seed"], t["thresholds"]["interval_clusters"])
    curves = dict(
        cells=curve(good, people, t, ("ability", "taste"), True),
        abilities=curve(good, people, t, ("ability",), True),
        tastes=curve(good, people, t, ("taste",), True),
        epochs=curve(good, people, t, ("epoch",), True),
        tiers=curve(good, people, t, ("tier",), True),
    )
    phase_table = stage_table(stages, people, len(good), ("stage",), t)
    phase_table.sort(key=lambda r: r["stage"])
    areas = (
        stage_table(stages, people, len(good), ("district",), t)
        if any(s["district"] for s in stages)
        else []
    )
    locations = stage_table(stages, people, len(good), ("scene",), t, False)
    primary = m["spec"].get("primary", [])
    risks = grouped(players, t["thresholds"], primary)
    risks += retry_issue(good, reg, primary)
    if plugin:
        risks += plugin.issues(good, reg, primary)
    if m["preset"] == "smoke":
        risks = []
    risks.sort(key=lambda x: (x["severity"] != "优先核对", not x["core"], -x["affected"]))
    audit_risks = {
        k: dict(
            exposed=sum(k in p["checks"] for p in players),
            affected=sum(p["checks"].get(k, {}).get("trigger", False) for p in players),
            label=RISKS[k]["label"],
            signal=RISKS[k]["signal"],
            counter=RISKS[k]["against"],
        )
        for k in RISKS
    }
    branch_results = [load(f) for f in sorted((path / "branches").glob("*/result.json"))]
    for issue in risks:
        issue["branches"] = [
            b["token"]
            for b in branch_results
            if b["player"] in issue["runs"] and b["epoch"] in issue["runs"][b["player"]]
        ]
    core = next((r for r in rows if r["valid"] and r["first_action"]), None)
    numbers = dict(
        id=m["id"],
        project=m["source"]["name"],
        version=m["source"]["engine_version"],
        code_hash=m["code_hash"],
        source_hash=m["source"]["source_hash"],
        config_hash=m["config_hash"],
        git=m["source"]["git"],
        scenario=m["scenario"],
        description=m["spec"]["scenarios"][m["scenario"]["id"]],
        support=m["spec"]["supported"],
        limits=m["spec"]["unsupported"],
        question=t["query"],
        preset=m["preset"],
        primary=primary,
        summary=totals,
        metrics=metrics,
        curves=curves,
        scope=m["spec"].get("instructions", ""),
        stages=phase_table,
        areas=areas,
        locations=locations,
        coverage=coverage,
        transitions=dict(transitions),
        retention=retention(good, m, status),
        risks=risks[:5],
        audit_risks=audit_risks,
        controls=list(map(control_brief, controls)),
        crossover=crossover(controls, reg["crossover"]),
        branches=branch_results,
        start=core["first_point"] if core else None,
        exploratory=reg["version"],
        peak=max(
            (r["peak_point"] for r in good if r["peak_point"]), key=lambda x: x["impact"], default=None
        ),
        phase_totals=dict(
            steps=dist(r["decisions"] for r in good),
            turns=dist(s["turns"] for s in stages),
            loss_steps=dist(r["damage_taken"] for r in good),
        ),
        mandatory=t["forced"],
        human_calibration=False,
    )
    if plugin:
        numbers["domain"] = plugin.summary(path, m, good, reg)
    write_csv(path / "analysis" / "stage-visits.csv", stages)
    write_csv(path / "analysis" / "scenes.csv", locations)
    return numbers
