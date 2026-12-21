"""Put the measured design targets beside the ordinary offline reports."""

from html import escape

from . import experience, health
from .common import atomic, clean_id, dump, load, writer
from .health.render import LABEL, interval, md, measure

# Scoped so the same table can be used in a custom edition or a plain file:// report.
STYLE = """<style>
.dm,.dm *,.dm-strip,.dm-strip *{box-sizing:border-box}
.dm,.dm-strip{--dm-ink:#123539;--dm-sub:#506769;--dm-green:#006353;--dm-line:#d6e4df;color:var(--dm-ink);font-size:15px;line-height:1.55;font-variant-numeric:tabular-nums;scroll-margin-top:94px;min-width:0}
.dm{margin:24px 0 34px}.dm-strip{margin:16px 0 20px}
.dm .dm-title,.dm-strip .dm-title{display:flex;align-items:baseline;justify-content:space-between;flex-wrap:wrap;gap:6px 18px;margin:0 0 9px}
.dm .dm-title h2{margin:0;font-size:clamp(20px,3vw,26px);letter-spacing:-.02em;line-height:1.4}
.dm .dm-title a,.dm-strip .dm-title a,.dm .dm-name{color:var(--dm-green);font-weight:650;text-decoration:underline;text-underline-offset:3px}
.dm .dm-guide{font-size:14px;line-height:1.6;color:var(--dm-sub);margin:0 0 12px}
.dm .dm-box,.dm-strip .dm-picks{overflow:hidden;background:#fff;border:1px solid var(--dm-line);border-radius:14px}
.dm .dm-box table{background:#fff;border:0;border-collapse:collapse;table-layout:fixed;min-width:0;width:100%;margin:0;white-space:normal}
.dm .dm-box th,.dm .dm-box td{padding:13px 15px;font-size:14px;line-height:1.5;vertical-align:middle;white-space:normal;text-align:left;overflow-wrap:anywhere;border:0;border-bottom:1px solid var(--dm-line);color:var(--dm-ink);position:static}
.dm .dm-box thead th{background:#ebf2ef;font-weight:650;color:#3a5957}
.dm .dm-box th:first-child{width:36%}.dm .dm-box th:nth-child(2){width:24%}.dm .dm-box th:nth-child(3){width:23%}
.dm .dm-box tr:last-child td{border-bottom:0}
.dm .dm-box tr:hover td{background:#f6faf7}
.dm .dm-box .dm-name{font-size:15px}
.dm .dm-box small,.dm-strip small{display:block;margin-top:4px;font-size:13px;font-weight:400;color:var(--dm-sub)}
.dm .dm-box small+small{font-size:12px;color:#526765}.dm .dm-box b{font-size:16px;color:var(--dm-ink);font-weight:700}
.dm .dm-status,.dm-strip .dm-status{display:inline-block;max-width:100%;font-size:13px;font-weight:650;color:#365069;background:#e9eff5;padding:3px 9px;border-radius:7px}
.dm-fail .dm-status{background:#ffeae4;color:#932d17}.dm-watch .dm-status{background:#fff1ca;color:#774700}.dm-pass .dm-status{background:#def3e8;color:#085941}
.dm-strip .dm-picks{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(205px,100%),1fr));gap:1px;background:var(--dm-line)}
.dm-strip .dm-picks a{display:block;background:white;padding:14px 17px;color:var(--dm-ink);text-decoration:none;font-weight:550;overflow-wrap:anywhere}
.dm-strip .dm-picks a:hover{background:#f3faf7}.dm-strip .dm-picks strong{display:block;font-size:20px;line-height:1.45;margin:5px 0}
.dm a:focus-visible,.dm-strip a:focus-visible{outline:3px solid #2968ce;outline-offset:-2px}
@media(max-width:900px){
.dm .dm-box table,.dm .dm-box tbody{display:block}.dm .dm-box thead{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
.dm .dm-box tbody tr{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px 12px;align-items:start;padding:15px;border-bottom:1px solid var(--dm-line)}
.dm .dm-box tbody tr:last-child{border:0}
.dm .dm-box table tbody td{width:auto!important;display:block;border:0;padding:0}
.dm .dm-box tbody td:first-child{grid-column:1/2;grid-row:1}
.dm .dm-box tbody td:nth-child(4){grid-column:2;grid-row:1}
.dm .dm-box tbody td:nth-child(2),.dm .dm-box tbody td:nth-child(3){grid-column:1/-1}
.dm .dm-box tbody td:nth-child(2):before,.dm .dm-box tbody td:nth-child(3):before{display:inline-block;font-size:13px;color:var(--dm-sub);width:3em}
.dm .dm-box tbody td:nth-child(2):before{content:"实测"}.dm .dm-box tbody td:nth-child(3):before{content:"目标"}
.dm .dm-box tbody td:nth-child(2) small{margin:0 0 0 3em}
}
</style>"""


def ordered(data):
    # Keep critical checks first within each severity, then preserve the designer's order.
    return sorted(data["checks"], key=lambda c: (list(LABEL).index(c["status"]), not c["critical"]))


def value(c):
    m = c["metric"]
    return measure(m.get("value"), m["unit"])


def uncertainty(c):
    if c["scope"] == "observed":
        return "仅本批"
    return "95% 区间 " + interval(c["metric"]) if c["metric"].get("interval95") else "区间未估计"


def target_url(c, base):
    return base + "health.html#goal-" + clean_id(c["id"])


def counts(data):
    o = data["overall"]
    return f"偏离目标 {o['failed']}　待核实 {o['watch']}　证据不足 {o['unknown']}　已达标 {o['passed']}"


def table(data, base="", *, style=True):
    n = len(data["checks"])
    rows = []
    for c in ordered(data):
        metric = c["metric"]
        status = c["status"]
        dim = c["dimension"] + " · " + c["audience"]
        if c["critical"]:
            dim += " · 硬性目标"
        question = c["name"] if c["name"] != metric["name"] else ""
        description = f"<small>{escape(question)}</small>" if question else ""
        rows.append(f"""<tr class="dm-{status}" data-metric="{clean_id(c["id"])}">
        <td><a class="dm-name" href="{target_url(c, base)}">{escape(metric["name"])}</a>{description}<small>{escape(dim)}</small></td>
        <td><b>{escape(value(c))}</b><small>{escape(uncertainty(c))}</small></td>
        <td>{escape(c["target"])}</td><td><span class="dm-status">{LABEL[status]}</span></td></tr>""")
    return f"""{STYLE if style else ""}<section class="dm" id="design-metrics" aria-labelledby="dm-heading">
    <div class="dm-title"><h2 id="dm-heading">{n} 项设计指标</h2><a href="{base}health.html">筛选指标、看分组与建议 ↗</a></div>
    <p class="dm-guide">{counts(data)}<br>{escape(data["profile"]["origin"])}。点击指标名查看计算方法、样本和证据。区间反映模拟抽样波动。</p>
    <div class="dm-box"><table aria-label="设计指标实测与目标对照">
    <thead><tr><th scope="col">指标与人群</th><th scope="col">实测</th><th scope="col">设计目标</th><th scope="col">判断</th></tr></thead>
    <tbody>{"".join(rows)}</tbody></table></div></section>"""


def highlights(data, base=""):
    rows = []
    for c in ordered(data)[:3]:
        status = c["status"]
        rows.append(f"""<a class="dm-{status}" href="{target_url(c, base)}">
        {escape(c["metric"]["name"])}<strong>{escape(value(c))}</strong>
        <span class="dm-status">{LABEL[status]}</span><small>目标　{escape(c["target"])}</small></a>""")
    n = len(data["checks"])
    return f"""{STYLE}<aside class="dm-strip" aria-label="设计指标速览">
    <div class="dm-title"><b>设计指标　·　按目标人群统计</b><a href="#design-metrics">查看全部 {n} 项指标 ↓</a></div>
    <div class="dm-picks">{"".join(rows)}</div></aside>"""


def markdown(data, base=""):
    lines = [
        f"### {len(data['checks'])} 项设计指标",
        "",
        "点击指标名查看计算方法、样本和证据。区间反映模拟抽样波动。",
        "",
        "| 指标 | 适用人群 | 实测 | 95% 模拟区间 | 目标 | 判断 |",
        "|---|---|---:|---|---|---|",
    ]
    for c in ordered(data):
        name = f"[{md(c['metric']['name'])}]({target_url(c, base)})"
        label = LABEL[c["status"]] + ("（硬性）" if c["critical"] else "")
        values = [c["audience"], value(c), uncertainty(c).removeprefix("95% 区间 "), c["target"], label]
        lines.append("| " + " | ".join([name, *map(md, values)]) + " |")
    return "\n".join(lines) + "\n\n"


def experience_page(page, data):
    """Keep the group controls intact and outside the fixed target population."""
    title = "<h2>1　模拟行为</h2>"
    groups = '<section id="xp-groups"'
    if page.count(title) != 1 or page.count(groups) != 1:
        raise ValueError("Experience report template is missing its metric slots")
    return page.replace(title, highlights(data) + title, 1).replace(
        groups, table(data, style=False) + groups, 1
    )


def include(path, overview, data):
    """Integrate the published evidence before sealing the ordinary report."""
    page = path / experience.FILES["page"]
    atomic(page, experience_page(page.read_text(encoding="utf-8"), data))
    overview["experience"]["artifacts"] = experience.artifact_digest(path)


def after_replay(path):
    """A newly built replay can refresh experience.html independently of report --all."""
    overview = path / "analysis/overview.json"
    if not overview.is_file():
        return
    with writer(path):
        z = load(overview)
        if experience.needs_build(path, z) or health.needs_build(path, z):
            return
        page = path / experience.FILES["page"]
        if 'id="design-metrics"' in page.read_text(encoding="utf-8"):
            return
        experience.audit_report(path, z, required=True)
        data, _ = health._check(path, load(path / "manifest.json"), z)
        include(path, z, data)
        dump(overview, z)
