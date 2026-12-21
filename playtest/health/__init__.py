"""Per-experiment, offline design review. No mutation of simulator or player logs."""

import json
import re
from html import escape
from pathlib import Path

from .. import ROOT
from ..common import atomic, clean_id, digest, dump, files_hash, load, writer
from . import cohorts, goals, metrics, render, signals, traces

VERSION = "design-health-1"
FILES = {
    "page": "report/health.html",
    "markdown": "report/HEALTH.md",
    "data": "analysis/health.json",
    "csv": "analysis/health.csv",
    "targets": "analysis/health-targets.json",
}


def version(m):
    files = [f for f in Path(__file__).parent.iterdir() if f.suffix in (".py", ".css", ".js")]
    return files_hash(ROOT, files + [traces.adapter_file(m)])


def artifacts(path, attachments):
    files = [path / v for v in FILES.values()]
    for row in attachments:
        name = row["link"]
        if not re.fullmatch(r"intervention-[0-9a-f]{64}\.md", name):
            raise ValueError("Unexpected health attachment")
        files.append(path / "report" / name)
    if any(
        not f.is_file() or f.is_symlink() or not f.resolve().is_relative_to(path.resolve())
        for f in files
    ):
        raise ValueError("Missing health output. Run report --all.")
    return files_hash(path, files)


def needs_build(path, z=None):
    if z is None:
        if not (path / "analysis/overview.json").is_file():
            return True
        z = load(path / "analysis/overview.json")
    view = z.get("health")
    return (
        not view
        or view.get("version") != VERSION
        or view.get("generator") != version(load(path / "manifest.json"))
        or not all((path / v).is_file() for v in FILES.values())
    )


def _previous(path):
    file = path / "analysis/overview.json"
    return load(file).get("health") if file.is_file() else None


def targets(path, m, adapter, request, previous):
    supplied = getattr(request, "targets", None)
    if supplied:
        return goals.validate(load(Path(supplied).expanduser())), "review"
    if previous and previous["profile"]["mode"] == "review" and not getattr(request, "defaults", False):
        current = load(path / FILES["targets"])
        if digest(current) != previous["profile"]["fingerprint"]:
            raise ValueError("Targets were edited. Use health --targets FILE or --defaults explicitly.")
        return goals.validate(current), "review"
    if "health_targets" in m["config"]:
        return goals.validate(m["config"]["health_targets"]), "registered"
    custom = getattr(adapter, "targets", None)
    profile = custom(m) if custom else None
    return (goals.validate(profile), "adapter") if profile else (goals.starter(m), "starter")


def attached(path, m, request, previous):
    """Import only an explicit linked comparison of this exact experimental plan."""
    folders = getattr(request, "intervention", None)
    if getattr(request, "clear_interventions", False):
        return [], {}
    if not folders:
        cards = previous.get("attachments", []) if previous else []
        for card in cards:
            file = card["link"]
            if (
                not re.fullmatch(r"intervention-[0-9a-f]{64}\.md", file)
                or digest((path / "report" / file).read_text(encoding="utf-8")) != card["document"]
            ):
                raise ValueError(
                    "Invalid attached experiment. Re-attach with health --intervention DIR."
                )
        return cards, {}
    from .experiment import snapshot

    cards, documents = [], {}
    for folder in folders:
        item = snapshot(folder, m)
        card = item["card"]
        link = "intervention-" + card["fingerprint"] + ".md"
        if link in documents:
            raise ValueError("Duplicate intervention")
        cards.append(dict(card, link=link, document=digest(item["markdown"]), kind="intervention"))
        documents[link] = item["markdown"]
    return cards, documents


def calibration(data):
    context = [
        "目标是本次设计假设。多项检查用于筛查，95% 区间逐项计算，不能保证所有结论同时成立。",
        "优先级按硬性目标偏差、其他偏差、待核实排列。同级保留清单顺序。",
    ]
    gaps = []
    peers = data["benchmark"]
    ranks = [
        f"{data['metric_names'][k]}在 {r['n']} 款对照游戏中处于第 {r['percentile']:g} 百分位。"
        for k, r in peers["metrics"].items()
        if r.get("percentile") is not None
    ]
    if ranks:
        context += ranks + ["分位只描述在同类中的位置，不能替代设计目标。"]
    else:
        gaps.append(peers.get("reason") or "同类游戏不足，未给出跨游戏分位。")
    pred = data["predictions"]
    validated = [
        r
        for r in pred["questions"].values()
        if r["status"] == "validated" and r.get("estimate") is not None
    ]
    for r in validated:
        context.append(
            f"{r['label']}的问卷均值预测为 {r['estimate']:.2f} / 7。验证人数与误差见体验诊断。"
        )
    if not validated:
        gaps.append(pred.get("reason") or "没有通过独立真人验证的预测。")
    if data["mandatory"]:
        context.append("每人按计划重复试玩，固定次数无法测量主动重玩意愿。")
    return context, gaps


def overlapping_seeds(m):
    """A custom map list can break independence even with different block IDs."""
    owners = {}
    for i, row in enumerate(m["assignments"]):
        for seed in row["seeds"] + [row["transfer"], row["replication"]]:
            if owners.setdefault(seed, i) != i:
                return True
    return False


def assemble(m, z, rows, experience, adapter, profile, mode, cards):
    v = version(m)
    minimum = m["config"]["thresholds"]["interval_clusters"]
    measured = metrics.collect(m, z, rows, experience)
    groups = cohorts.collect(m["config"], experience, measured, minimum)
    measured.update(signals.collect(m, z, rows))
    identify = getattr(adapter, "archetype", None)
    if identify:
        measured.update(metrics.archetypes(rows, minimum, identify))
    plugin = getattr(adapter, "measurements", None)
    extra = plugin(m, z, rows, experience) if plugin else {}
    if set(measured) & set(extra):
        raise ValueError("Adapter cannot replace standard health measurements")
    if set(extra) != set(getattr(adapter, "UNITS", {})) or any(
        point["unit"] != adapter.UNITS[key] for key, point in extra.items()
    ):
        raise ValueError("Adapter measurements disagree with declared UNITS")
    measured.update(extra)
    for key, label in getattr(adapter, "LABELS", {}).items():
        if key in measured:
            goals.check_text(label, "measurement label")
            measured[key]["name"] = label
    offers = signals.offer_table(rows)
    localize = getattr(adapter, "label", None)
    if localize:
        for row in offers:
            row["code"] = row["method"]
            row["method"] = localize(row["code"])
        for row in measured.get("build_top", {}).get("details", {}).get("distribution", []):
            row["method"] = localize(row["method"])
    correlated = overlapping_seeds(m)
    if correlated:
        for v in measured.values():
            v.update(interval95=None, correlated=True)
    pending = bool(z["summary"]["pending"])
    checks = goals.classify(profile, measured, min_blocks=minimum, pending=pending)
    context, gaps = calibration(experience)
    if correlated:
        gaps.insert(0, "不同种子块使用了相同的地图。只保留本批描述，暂停区间判断。请重新分配开局。")
    if not cards:
        gaps.insert(0, "尚未挂接单项机制实验。仅凭使用频率无法判断删掉一项规则会怎样。")
    if pending:
        gaps.insert(0, "主实验尚未完成，当前保留观测，暂缓目标判断。")
    if z["summary"]["exceptions"]:
        gaps.insert(
            0, f"主实验有 {z['summary']['exceptions']} 局异常或截断。请先复核具体原因和受影响的人群。"
        )
    if z["summary"]["skipped"]:
        gaps.append("模型选择停止后没有运行的对局未计入结果。")
    if any(x["blocked"] for x in cards):
        context.insert(0, "有变体未通过保护条件，请暂缓采用该变体。此处目标达成度只针对当前版本。")
    if mode in ("adapter", "starter", "review"):
        context.append("这些目标用于回顾已有结果。验证改动前，请在另一批开局上预先登记。")
    origins = {
        "review": "回顾时指定的目标",
        "registered": "试玩前已登记在本批配置中",
        "adapter": "适配器提供的示例目标",
        "starter": "实验室示例目标",
    }
    return dict(
        version=VERSION,
        generator=v,
        source=z["source_hash"],
        measurement=z["measurement_hash"],
        plan=m["plan_hash"],
        validation=experience["validation"]["digest"],
        id=m["id"],
        preset=m["preset"],
        project=z["project"],
        summary=dict(players=z["summary"]["identities"], runs=z["summary"]["episodes"]),
        profile=dict(
            name=profile["name"],
            description=profile["description"],
            mode=mode,
            origin=origins[mode],
            fingerprint=digest(profile),
        ),
        overall=goals.summarize(checks),
        priorities=goals.rank(checks),
        checks=checks,
        measurements=measured,
        cohorts=groups,
        context=context,
        gaps=gaps,
        offers=offers,
        experiments=cards + signals.branch_summary(z),
        files=FILES,
    )


def publish(path, m, z, rows, experience, request=None, refresh=False):
    previous = _previous(path)
    if previous and previous["plan"] != m["plan_hash"]:
        raise ValueError("Cannot carry goals across an unrelated experiment")
    adapter = traces.adapter_for(m)
    profile, mode = targets(path, m, adapter, request, previous)
    goals.validate_for(profile, m["config"], adapter)
    cards, docs = attached(path, m, request, previous)
    expanded = traces.attach(path, m, rows, adapter, refresh)
    data = assemble(m, z, expanded, experience, adapter, profile, mode, cards)
    for name, body in docs.items():
        atomic(path / "report" / name, body)
    render.save(path, data)
    atomic(
        path / FILES["targets"],
        json.dumps(profile, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
    )
    dump(path / FILES["data"], data)
    view = {
        k: data[k]
        for k in ("version", "generator", "files", "profile", "overall", "priorities", "plan")
    }
    z["health"] = dict(view, digest=digest(data), attachments=cards, artifacts=artifacts(path, cards))
    return data


def viewer_ready(path, basis, name):
    """Promote evidence links once paired viewers exist, without rereading the runs."""
    path = Path(path)
    overview = path / "analysis/overview.json"
    if not overview.is_file():
        return
    with writer(path):
        z = load(overview)
        if needs_build(path, z):
            return
        data, _ = _check(path, load(path / "manifest.json"), z)
        prefix = f"../{clean_id(basis)}/{clean_id(name)}/pairs/index.html#"
        if not (path / basis / name / "pairs/index.html").is_file():
            return
        changed = False
        for item in data["measurements"].values():
            if item.get("pending_replay", "").startswith(prefix):
                item["link"] = item.pop("pending_replay")
                changed = True
        if not changed:
            return
        for check in data["checks"]:
            if check["id"] in data["measurements"]:
                check["metric"] = data["measurements"][check["id"]]
        render.save(path, data)
        dump(path / FILES["data"], data)
        view = z["health"]
        view.update(digest=digest(data), artifacts=artifacts(path, view["attachments"]))
        dump(overview, z)


def _check(path, m, z):
    view = z["health"]
    if view["files"] != FILES or artifacts(path, view["attachments"]) != view["artifacts"]:
        raise ValueError("Health artifacts mismatch. Run report --all.")
    data = load(path / FILES["data"])
    profile = goals.validate(load(path / FILES["targets"]))
    if (
        digest(data) != view["digest"]
        or digest(profile) != data["profile"]["fingerprint"]
        or data["plan"] != m["plan_hash"]
        or data["source"] != z["source_hash"]
        or data["measurement"] != z["measurement_hash"]
        or data["validation"] != z["experience"]["validation"]["digest"]
        or any(
            data[k] != view[k]
            for k in ("version", "generator", "files", "profile", "overall", "priorities", "plan")
        )
        or [r for r in data["experiments"] if r["kind"] == "intervention"] != view["attachments"]
    ):
        raise ValueError("Health provenance mismatch. Run report --all.")
    if data["profile"]["mode"] == "registered" and profile != m["config"]["health_targets"]:
        raise ValueError("Registered health targets changed")
    return data, profile


class AuditTraces:
    """Compare the derived pre-input choices with every already-loaded raw log."""

    def __init__(self, path, m, z):
        self.path = path
        self.active = "health" in z and z["health"].get("generator") == version(m)
        self.adapter = traces.adapter_for(m) if self.active else None
        self.pid = None

    def verify(self, pid, row, raw):
        if not self.active or not row["valid"]:
            return
        if pid != self.pid:
            pack = load(self.path / "analysis" / "health-cache" / (clean_id(pid) + ".json.gz"))
            self.data = pack["data"]
            if digest(self.data) != pack["checksum"]:
                raise ValueError("Health cache checksum mismatch: " + pid)
            self.pid = pid
        if self.data.get(row["run"]) != traces.observe(raw, self.adapter):
            raise ValueError("Health evidence disagrees with raw data: " + row["run"])


def audit_report(path, m, z):
    if "health" not in z:
        if (path / FILES["data"]).exists():
            raise ValueError("Health results missing from overview")
        return None
    data, profile = _check(path, m, z)
    if data["generator"] == version(m):
        checks = goals.classify(
            profile,
            data["measurements"],
            min_blocks=m["config"]["thresholds"]["interval_clusters"],
            pending=bool(z["summary"]["pending"]),
        )
        if (
            checks != data["checks"]
            or goals.summarize(checks) != data["overall"]
            or goals.rank(checks) != data["priorities"]
        ):
            raise ValueError("Health decisions inconsistent with targets")
    if 'href="health.html"' not in (path / "report/index.html").read_text(encoding="utf-8"):
        raise ValueError("Health report not linked")
    links = [link for metric in data["measurements"].values() for link, _ in render.evidence(metric)]
    for item in data["experiments"]:
        if item.get("link"):
            links.append(item["link"])
        if item.get("metric"):
            links.extend(link for link, _ in render.evidence(item["metric"]))
    for uri in links:
        if not render.local_link(uri):
            raise ValueError("Invalid health evidence location")
        target = (path / "report" / uri.split("#")[0]).resolve()
        if not target.is_relative_to(path.resolve()) or not target.is_file():
            raise ValueError("Health evidence missing: " + uri)
    return dict(
        version=data["version"],
        profile=data["profile"]["fingerprint"],
        current=data["generator"] == version(m),
        **data["overall"],
    )


def briefing(path, z, full=False):
    if needs_build(path, z):
        return {"available": False, "reason": "使用 report --all 从本机记录重建设计诊断。"}
    data, _ = _check(path, load(path / "manifest.json"), z)
    if full:
        return data
    focus = set(data["priorities"])
    summaries = [
        dict(
            id=r["id"],
            name=r["name"],
            audience=r["audience"],
            status=r["status"],
            critical=r["critical"],
            target=r["target"],
            measured_as=r["metric"]["name"],
            value=r["metric"]["value"],
            unit=r["metric"]["unit"],
            n=r["metric"]["n"],
            interval95=r["metric"]["interval95"],
            reason=r["reason"],
        )
        for r in data["checks"]
    ]
    return dict(
        available=True,
        version=data["version"],
        profile=data["profile"],
        overall=data["overall"],
        checks=summaries,
        cohorts=cohorts.brief(data),
        priorities=[r for r in sorted(data["checks"], key=lambda v: v["priority"]) if r["id"] in focus],
        context=data["context"],
        gaps=data["gaps"],
        experiments=data["experiments"],
        files={key: str(path / name) for key, name in FILES.items()},
    )


def sections(data):
    o = data["overall"]
    text = (
        f"共 {o['total']} 项设计目标，已达标 {o['passed']} 项，偏离 {o['failed']} 项，"
        f"待核实 {o['watch']} 项，证据不足 {o['unknown']} 项。"
    )
    origin = data["profile"]["origin"]
    priority = data["priorities"][:1]
    item = next((r for r in data["checks"] if r["id"] in priority), None)
    next_step = f"优先核对「{item['name']}」。" if item else ""
    html = (
        f'<section id="health" class="section panel"><div class="row"><h2>游戏设计健康诊断</h2>'
        f'<a class="xp-link" href="health.html">查看目标、证据与复测建议 ↗</a></div>'
        f'<p>{text}{escape(next_step)}</p><p class="small">{origin}。只评估目标完成情况，不能代表真人喜好。</p></section>'
    )
    md = f"## [游戏设计健康诊断](HEALTH.md)\n\n{text}{render.md(next_step)}\n\n{origin}。 [打开交互诊断](health.html)\n\n"
    return html, md
