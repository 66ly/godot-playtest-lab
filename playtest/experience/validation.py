"""Bind only aggregate validation results to the exact report that produced them."""

from pathlib import Path

from ..common import digest, exp_path, load
from . import ratings, reference


def commands(entry):
    export = entry("reference", "导出可比实验的匿名汇总，需先通过 audit --deep", "e")
    export.add_argument("--out", required=True, help="实验目录和游戏目录之外的新 JSON 文件")
    check = entry("validate", "核对同类游戏和真人问卷，并更新报告", "e")
    for command in (export, check):
        for field, note in zip(
            reference.SCOPE, ("同类型游戏", "跨版本保持不变的游戏", "相同操作和目标定义", "问卷内容")
        ):
            command.add_argument("--" + field, required=command is export, help=note + "代号")
    check.add_argument("--peers", nargs="+", help="同类型其他游戏的 reference 文件")
    check.add_argument("--feedback", help="与当前游戏匹配的匿名问卷 CSV")
    check.add_argument("--stimuli", nargs="+", help="每个问卷内容对应的 reference 文件")
    check.add_argument("--synthetic", action="store_true", help="仅测试合成问卷，禁止输出预测")
    check.add_argument("--clear", action="store_true", help="恢复只显示模拟行为，保留原始参考文件")


def run(args):
    from ..report import build

    path = exp_path(args.experiment)
    if args.cmd == "reference":
        return reference.export_reference(path, args)
    if args.clear:
        if any((args.feedback, args.peers, args.stimuli, args.synthetic)):
            raise ValueError("Use --clear by itself")
    else:
        reference.codes(args)
        if not (args.peers or args.feedback):
            raise ValueError("Supply --peers and/or --feedback with --stimuli")
        if bool(args.feedback) != bool(args.stimuli) or (args.synthetic and not args.feedback):
            raise ValueError("--feedback and --stimuli must be supplied together")
    output = build(path, evidence=args)
    view = load(path / "analysis/overview.json")["experience"]
    output.update(benchmark=view["benchmark"], predictions=view["predictions"])
    return output


def fingerprint(report, z):
    return digest(
        [report[k] for k in ("plan", "measurement", "source", "version", "generator", "behavior")]
        + [reference.inputs(z)]
    )


def verify(report, z):
    val = report["validation"]
    calibrated = any(
        row.get("estimate") is not None for row in report["predictions"]["questions"].values()
    )
    if (
        val["target"] != fingerprint(report, z)
        or val["digest"]
        != digest([val["target"], val["inputs"], report["benchmark"], report["predictions"]])
        or calibrated != report["human_calibration"]
        or calibrated != (report["predictions"]["status"] == "validated")
    ):
        raise ValueError("Validation mismatch. Rebuild the report and validate again.")


def previous(path, key):
    # An ordinary rebuild keeps a valid result without re-reading local questionnaires.
    target = path / "analysis/overview.json"
    if not target.is_file():
        return None
    view = load(target).get("experience", {})
    info = view.get("validation")
    if not info or not info.get("inputs"):
        return None
    if info.get("target") != key:
        return "stale"
    if info.get("digest") != digest(
        [key, info["inputs"], view.get("benchmark"), view.get("predictions")]
    ):
        raise ValueError("Invalid validation receipt. Re-run validate or validate --clear.")
    return view


def attach(path, report, m, z, args):
    key = fingerprint(report, z)
    bench, forecast = reference.baseline(), ratings.baseline()
    receipts = {}
    if args is None:
        old = previous(path, key)
        if old == "stale":
            reason = "对局、算法或报告版本已变，请用原始资料重新验证。"
            bench, forecast = reference.baseline(reason), ratings.baseline(reason)
        elif old:
            bench, forecast, receipts = (
                old["benchmark"],
                old["predictions"],
                old["validation"]["inputs"],
            )
    elif not args.clear:
        scope = reference.codes(args)
        target = reference.reference(m, z, report, scope)
        receipts = {"target_record": target["checksum"]}
        if args.peers:
            peers = [reference.read_record(f) for f in args.peers]
            bench = reference.compare(target, peers)
            receipts["peers"] = sorted(r["checksum"] for r in peers)
        if args.feedback:
            stimuli = [reference.read_record(f) for f in args.stimuli]
            # No response, user ID, pathname or fitted weights in the published artifacts.
            file = Path(args.feedback).expanduser()
            receipts["feedback"] = digest(file.read_text(encoding="utf-8-sig"))
            forecast = ratings.predict(target, stimuli, file, args.synthetic)
            if digest(file.read_text(encoding="utf-8-sig")) != receipts["feedback"]:
                raise ValueError("Questionnaire changed during evaluation")
            receipts["stimuli"] = sorted(r["checksum"] for r in stimuli)
    report.update(
        benchmark=bench,
        predictions=forecast,
        human_calibration=forecast["status"] == "validated",
        validation=dict(target=key, inputs=receipts, digest=digest([key, receipts, bench, forecast])),
    )
    verify(report, z)
