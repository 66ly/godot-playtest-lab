"""Synthetic known answers for the diagnostic code. No native runs or human ratings."""

from collections import Counter
from math import isclose

from .. import controls
from ..experience.behavior import names, present, sensitivity
from ..experience.estimate import measures
from ..experience.findings import definitions
from ..experience.observe import BASIS, player_facts, strict_choices, supplemental, timeline
from ..experience.pairs import _observations
from ..metrics import History
from ..metrics import metrics as episode
from ..stats import mean, ratio
from . import goals, metrics, signals, traces

# Twelve shared map sequences × four preferences. The example targets apply
# only to these fixtures. Keep defaults in the user's config out of the oracle.
MIN_BLOCKS = 6
THRESHOLDS = dict(interval_clusters=MIN_BLOCKS, competitive=1.6, temperature=1.4)
CONFIG = {"thresholds": THRESHOLDS}
ROUNDS = 3
PEOPLE = 48


def _action(i, kind, effect):
    code = f"{kind}-{i}"
    return dict(id=code, method=code, kind=kind, effect=str(effect), reference=1, title=code)


def _step(n, choices, index, outcome="", planning=False, **events):
    chosen = choices[index]
    plan = {"value": 1} if planning else {}
    return dict(
        n=n,
        action=chosen,
        actions=choices,
        origin="synthetic",
        view=dict(phase=chosen["kind"], turn=n, scene="gates", stage=n),
        decision=dict(
            intended=chosen["id"],
            looked=len(choices),
            expected={},
            memory=0,
            lag_ms=0,
            scores=[{"plan": plan}],
            plan=plan,
        ),
        feedback=dict(stage_result=outcome, impact=int(outcome == "win"), events=[], **events),
    )


def _trial(mode, player, epoch, plan=False):
    """Equip one of four items, clear two gates, then choose a side at the fork."""
    seed = player["replica"]
    equip = [_action(i, "build", i) for i in range(4)]
    selected = 0 if mode == "monopoly" else (int(player["taste"]) + epoch) % 4
    steps = [_step(1, equip, selected)]
    kind = "pass" if mode == "wait" else "play"
    choices = [_action(i, kind, i) for i in range(2)]
    if mode == "aliases":
        choices = [_action(i, kind, "same") for i in range(10)]
    if mode == "unrecorded":
        for option in choices:
            option["effect"] = None
    # The first two bonuses fire automatically. Only the third gate can
    # depend on planning, and that dependence disappears in the auto variant.
    for n in (2, 3):
        token = 1 if mode == "repeat" else epoch
        steps.append(_step(n, choices, 0, "win", forced=kind == "pass", rules=[f"gate-{token}"]))
    tested = plan and mode != "unused"
    side = seed % 2 if tested else 0
    if tested and mode == "reversed":
        side = 1 - side
    opened = (0 if mode == "auto" else side) == seed % 2
    status = "win" if opened or mode == "easy" else "loss"
    steps.append(
        _step(
            4,
            choices,
            side,
            status,
            tested,
            forced=kind == "pass",
            attack=1,
            warned=int(mode != "silent"),
            cause="gate" if status == "loss" else "",
        )
    )
    if mode in ("baseline", "fee"):
        # Both actions clear this gate. The second is free only in the mutation.
        steps[1]["feedback"]["fee"] = 1
        steps[1]["cost_audit"] = {"amounts": {"play-0": 1, "play-1": int(mode == "baseline")}}
    if mode == "lock" and player["id"] == "p0" and epoch == ROUNDS:
        status = "softlock"
        steps[-1]["feedback"].update(stage_result="")
    stamp = f"{mode}-{player['id']}-{epoch}-{int(plan)}"
    return dict(
        id=stamp,
        signature=stamp,
        profile=player,
        epoch=epoch,
        policy_seed=seed,
        game_seed=epoch * 100 + seed,
        scenario=dict(id="synthetic"),
        status=status,
        steps=steps,
        initial=dict(stage_limit=4),
        start_carry="",
        progress=int(status == "win"),
        start_memory=dict(version=0, hash="empty"),
        end_memory=dict(version=0, learned=0),
        final_meta={},
        elapsed_ms=0,
        unexpected_steps=0,
    )


def _contrast(mode, roster):
    # Use the same starting-condition validator and tie handling as other studies.
    branches = {}
    for p in roster:
        for arm in ("deep", "shallow"):
            run = _trial(mode, p, ROUNDS + 1, arm == "deep")
            branches[run["id"]] = controls.compact_outcome(run, arm, run["id"])
    pairs = controls.paired(branches.values(), "deep", "shallow")
    for row in pairs:
        row["contrast"] = "planning"
    outcomes = _observations(pairs, branches, "planning")
    study = dict(basis="controls", name="synthetic", contrast="planning", rounds=1)
    return dict(planning=outcomes, mastery={}), dict(planning=[study], mastery=[])


def _observations_for(mode):
    roster = [
        dict(id=f"p{i}", replica=i // 4, taste=str(i % 4), ability="usual", hero="any")
        for i in range(PEOPLE)
    ]
    paired, studies = (
        _contrast(mode, roster)
        if mode in ("baseline", "auto", "unused", "reversed")
        else (dict(planning={}, mastery={}), dict(planning=[], mastery=[]))
    )
    windows, people, rows = timeline(ROUNDS), [], []
    for p in roster:
        history, attempts, strict = History(), [], []
        for q in range(1, ROUNDS + 1):
            run = _trial(mode, p, q)
            summary, _ = episode(run, THRESHOLDS, history)
            summary["trace"] = traces.observe(run)
            attempts.append(summary)
            if summary["valid"] and summary["n_dominant"]:
                strict.append(strict_choices(run, THRESHOLDS))
        rows.extend(attempts)
        item = player_facts(None, p, attempts, paired, BASIS, windows)
        item["individual_growth"] = supplemental([item], windows)["growth"]
        item["strict_agency"] = mean(ratio(*s) for s in strict)
        item["strict_hits"] = sum(s[0] for s in strict)
        people.append(item)
    scores = measures(people, MIN_BLOCKS, studies)
    group = dict(
        ability=None,
        taste=None,
        proof={},
        scores=scores,
        behavior=present(scores, names(BASIS)),
        extra=supplemental(people, windows),
    )
    group["sensitivity"] = sensitivity(group, BASIS, THRESHOLDS["competitive"])
    data = dict(
        groups=[group],
        players={p["id"]: p for p in people},
        studies=studies,
        rules=BASIS,
        methods=definitions(BASIS, THRESHOLDS["competitive"]),
    )
    manifest = {"config": CONFIG}
    return {**metrics.collect(manifest, {}, rows, data), **signals.collect(manifest, {}, rows)}


def _suite():
    # Each tuple fixes a target, the expected classification and an independent
    # hand calculation. Never infer the label from the computed point estimate.
    cover = goals.goal("cosmetic", maximum=10, scope="observed")
    agency = goals.goal("agency_strict", minimum=30, scope="observed")
    available = goals.goal("no_play", maximum=5, scope="observed")
    mix = goals.goal("build_top", maximum=50, scope="observed")
    diversity = goals.goal("build_effective", "种", minimum=3, scope="observed")
    stable = goals.goal("faults", maximum=0, scope="observed", critical=True)
    preview = goals.goal("warning", minimum=90, scope="observed")
    cost = goals.goal("self_cost", maximum=5, scope="observed")
    depth = goals.goal("planning", "pp", minimum=5)
    novelty = goals.goal("discovery_late", minimum=25, scope="observed")
    challenge = goals.goal("challenge", minimum=10, maximum=90, scope="observed")
    return [
        ("baseline", "两个不同结果的按钮", cover, "pass", 0),
        ("baseline", "收益相近的分叉", agency, "pass", 100),
        ("baseline", "可正常行动", available, "pass", 0),
        ("baseline", "四种强化等频选取", mix, "pass", 25),
        ("baseline", "四种等频操作的有效类别数", diversity, "pass", 4),
        ("baseline", "没有异常终局", stable, "pass", 0),
        ("baseline", "每次受击都给出完整预告", preview, "pass", 100),
        ("baseline", "同一关口两个行动都收费", cost, "pass", 0),
        ("baseline", "前瞻能看出正确方向", depth, "pass", 50),
        ("baseline", "每次重玩出现一条新规则", novelty, "pass", 100),
        ("baseline", "半数地图走错方向", challenge, "pass", 50),
        ("baseline", "区间跨过挑战目标边界", goals.goal("challenge", maximum=50), "watch", 50),
        ("baseline", "缺少高手组配对", goals.goal("planning_gap", "pp", maximum=20), "unknown", None),
        ("aliases", "十个按钮同一后果", cover, "fail", 100),
        ("aliases", "重复按钮没有增加选择", agency, "fail", 0),
        ("monopoly", "提供四种强化却只选一种", mix, "fail", 100),
        ("monopoly", "垄断时只剩一种有效类别", diversity, "fail", 1),
        ("fee", "能免费过同一关口却总是付费", cost, "fail", 100),
        ("reversed", "前瞻指向错误方向", depth, "fail", -50),
        (
            "auto",
            "自动领取相邻两个奖励",
            goals.goal("payoff_strict", minimum=75, scope="observed"),
            "pass",
            100,
        ),
        ("auto", "自动奖励再多也没有前瞻胜率差", dict(depth, scope="observed"), "fail", 0),
        ("auto", "全是同结果配对，不能向外推断", depth, "unknown", 0),
        ("unused", "前瞻没有实际执行", depth, "unknown", None),
        ("unrecorded", "未记录选项后果，不能认定重复", cover, "unknown", None),
        ("wait", "只有跳过操作", available, "fail", 100),
        ("silent", "伤害缺少足额预警", preview, "fail", 0),
        ("easy", "所有人都能通关", challenge, "fail", 0),
        ("repeat", "反复使用同一组互动", novelty, "fail", 0),
        ("lock", "一局被记录为卡死", stable, "fail", 100 / (ROUNDS * PEOPLE)),
    ]


def _counts(cases):
    statuses = Counter((r["expected"], r["actual"]) for r in cases)
    positive = sum(r["expected"] == "fail" for r in cases)
    negative = sum(r["expected"] == "pass" for r in cases)
    detected = statuses["fail", "fail"]
    false_alarms = statuses["pass", "fail"]
    matched = sum(r["ok"] for r in cases)
    return dict(
        total=len(cases),
        matched=matched,
        unexpected=len(cases) - matched,
        positive=positive,
        negative=negative,
        uncertain=len(cases) - positive - negative,
        detected=detected,
        non_alerts=statuses["pass", "pass"],
        false_alarms=false_alarms,
        overclaims=sum(statuses[s, "fail"] + statuses[s, "pass"] for s in ("watch", "unknown")),
        misses=positive - detected,
    )


def run():
    """A local regression harness. Never mix its output into a playtest report."""
    samples, cases = {}, []
    for mode, name, rule, expected, value in _suite():
        if mode not in samples:
            samples[mode] = _observations_for(mode)
        profile = dict(
            version=goals.SCHEMA, name="合成校验", description="仅检查诊断逻辑。", checks=[rule]
        )
        verdict = goals.classify(profile, samples[mode], min_blocks=MIN_BLOCKS)[0]
        measured = verdict["metric"]
        actual = verdict["status"]
        observed = measured["value"]
        exact = (
            observed is value
            if value is None or observed is None
            else isclose(observed, value, rel_tol=1e-9, abs_tol=1e-9)
        )
        ok = expected == actual and exact
        cases.append(
            dict(
                id=f"{mode}-{rule['metric']}-{verdict['scope']}",
                name=name,
                metric=rule["metric"],
                expected=expected,
                actual=actual,
                expected_value=value,
                value=observed,
                scope=verdict["scope"],
                target=verdict["target"],
                unit=measured["unit"],
                n=measured["n"],
                people=measured["people"],
                interval95=measured["interval95"],
                blocked=goals.summarize([verdict])["blocked"],
                blocks=measured["blocks"],
                reason=verdict["reason"],
                ok=ok,
            )
        )
    counts = _counts(cases)
    return dict(
        ok=bool(cases) and not counts["unexpected"],
        synthetic=True,
        version="health-fixtures-1",
        cases=cases,
        counts=counts,
        limitations=[
            "这些是合成的已知答案，用来核验诊断程序。没有运行原生游戏，也未采集真人评价。",
            "同一情景有多条检查，结果彼此相关。误报和漏报只反映这组固定例子，无法推断实际游戏中的准确率。",
            "范围为「仅本批」的目标只检验给定记录。卡死用例检查已有异常能否触发警报，未测试引擎如何识别卡死。",
        ],
    )
