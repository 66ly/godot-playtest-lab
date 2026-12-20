"""A compact, read-only example pair for each intervention and direction."""

from shlex import quote

from . import ROOT
from .common import clean_id, load
from .engine import integrity
from .present import clip, ct, details, e, link, num, pair, tag


def split(left, right, timed=True):
    """Identify the first actual input difference, not the first difference in scores."""
    if any(
        left[k] != right[k] for k in ("initial", "game_seed", "policy_seed", "player_id", "start_carry")
    ):
        raise ValueError("inconsistent contrast")
    for a, b in zip(left["steps"], right["steps"]):
        if a["view"] != b["view"]:
            return None
        if a["action"]["id"] != b["action"]["id"] or (
            timed and a["decision"]["lag_ms"] != b["decision"]["lag_ms"]
        ):
            return a, b
    return None


def sample(path, m, record, opts):
    if not record:
        return None
    runs = []
    paths = []
    for k in ("left", "right"):
        file = (path / record[k]).resolve()
        if not file.is_relative_to(path / "controls") or file.suffix != ".gz":
            raise ValueError("invalid control file")
        r = load(file)
        if (
            r["player_id"] != record["player_id"]
            or r["game_seed"] != record["game_seed"]
            or not integrity(r)
        ):
            raise ValueError("control record differs from source")
        paths.append(file)
        runs.append(r)
    found = split(*runs, timed=bool(m["spec"].get("fps")))
    if not found:
        return None
    data = dict(
        player_id=record["player_id"], seed=record["game_seed"], n=found[0]["n"], view=found[0]["view"]
    )
    for side, f, r, s in zip(("left", "right"), paths, runs, found):
        command_file = f if opts["external"] else f.relative_to(ROOT)
        suffix = " --project @frozen" if opts["frozen"] else ""
        data[side] = dict(
            name=f.name[:-8],
            log=f.relative_to(path).as_posix(),
            action=s["action"],
            lag=s["decision"]["lag_ms"],
            reason=s["decision"]["reason"],
            expected=s["decision"].get("expected"),
            impact=s["feedback"].get("impact"),
            loss=s["feedback"].get("loss"),
            status=r["status"],
            length=len(r["steps"]),
            signature=r["signature"],
            start_memory=r["start_memory"]["hash"],
            replay="python3 -m playtest replay --run "
            + quote(str(command_file))
            + " --decision "
            + str(s["n"])
            + suffix,
        )
    return data


def enrich(path, m, z, opts):
    for suite in z["controls"]:
        for metric in suite["contrasts"].values():
            metric["traces"] = {
                k: x for k, r in metric.get("examples", {}).items() if (x := sample(path, m, r, opts))
            }


def cards(suite):
    result = []
    for code, metric in suite["contrasts"].items():
        for key, s in sorted(metric.get("traces", {}).items(), reverse=True):
            items = []
            name = "左侧达成" if key == "1" else "右侧达成"
            for side, title in (("left", "左"), ("right", "右")):
                c = s[side]
                ex = c["expected"] or {}
                i = (
                    "pair-"
                    + clean_id(suite["name"])
                    + "-"
                    + clean_id(code)
                    + ("-p" if key == "1" else "-m")
                    + "-"
                    + side
                )
                items.append(f'''<article class="paired-story">{tag(title + " · " + c["name"])}
                  <h4>{e(c["action"]["title"])}</h4><div id="{i}" data-trace="1"></div>
                  <p class="small">行动前估计推进 {num(ex.get("hit"))}，净损失 {num(ex.get("loss"))}。结算推进 {num(c["impact"])}，净损失 {num(c["loss"])}。反应模型 {num(c["lag"], 0)} ms。</p>
                  <p>全局 {ct(c["length"])} 次决策，{"达成目标" if c["status"] == "win" else "没有达成" if c["status"] == "loss" else e(c["status"])}。</p>
                  {clip(c["replay"])}<small>{link("../" + c["log"], "配对分支原始记录 ↗")}</small></article>''')
            title = metric["label"] + " · " + name + " · " + s["player_id"] + " · D" + str(s["n"])
            body = f"""<p>{e(s["view"].get("scene", ""))}　·　种子 {s["seed"]}　·　此前可见状态与实际输入相同，本步首次选择不同动作或反应时间不同。两边都继续执行各自策略，终局差异不能单归因于这一步。</p>"""
            result.append(details(title, body + pair(*items)))
    if not result:
        return ""
    return details(
        "打开对照中的首次分歧 · " + str(len(result)) + " 例",
        '<p class="small">每种对照按身份顺序选出第一个正向案例和第一个反向案例。只展示有同一可见局面的样例。反应时间仅在实时制中推进游戏。</p>'
        + "".join(result),
    )


def boards(z):
    examples = {}
    for suite in z["controls"]:
        for code, metric in suite["contrasts"].items():
            for key, s in metric.get("traces", {}).items():
                for side in ("left", "right"):
                    i = (
                        "pair-"
                        + suite["name"]
                        + "-"
                        + code
                        + ("-p" if key == "1" else "-m")
                        + "-"
                        + side
                    )
                    examples[i] = [s["view"], s[side]["action"]]
    return examples
