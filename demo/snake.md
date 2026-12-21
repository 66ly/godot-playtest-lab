# 贪吃蛇 · 转弯前多看一步有用吗？

[返回首页](../README.md) · [English](#english) · [重放第 29 步](#重放第-29-步) · [游戏规则](../fixtures/snake/snake.gd) · [适配器](../adapters/snake/pt_adapter.gd)

**[查看 9 项设计指标、实测值和目标](health.md)**。这张表来自另一次预先设定目标的 1,440 局实验。

[首页的八项诊断](../README.md#报告里的八项体验诊断)来自 `snake-pilot`。这里把小规模试跑和 12,000 局的实验分开，补上玩家分组、对照结果和第 29 步的证据。两批都在 Godot 4.7.1 下运行。所有人数、操作和胜负均来自模拟。

| 实验 | 参加人数 × 每人局数 | 主实验通关 | 额外对照局数 | 结论能用到哪里 |
| --- | ---: | ---: | ---: | --- |
| `snake-pilot` | 72 × 5 | 170 / 360 | 936 | 追查一次失败，找到要测试的规则 |
| `snake-full` | 480 × 25 | 6,291 / 12,000 | 11,040 | 检查换一批开局后，结果是否还成立 |

## 第五局为什么输了

`pilot` 的 190 次失败里，113 次撞墙，47 次撞到自己，30 次步数用尽。逐一查看撞墙前的操作，有 68 次模型选了安全方向，执行时输错了。另有 40 次模型选了会输的方向，当时还有别的路。剩下 5 次无论选哪个方向，这一步都会输。误操作率由模型设定，不能据此估算真人按错键的频率。

![第 29 步撞墙。改成右转后，下一颗果子在棋盘底部。黄色是剩余的 7 步，红色是还缺的 2 步。](snake.svg)

玩家 `usual-strategy-002` 第 5 局的种子是 `94528`。第 29 步前，蛇头朝上，模型选中右转，实际输入为直行。重放时保留前 28 步，强制右转一次，随后交还给模型。六次重放都吃到了第 4 颗果子，随后在第 36 步用完步数。

为什么多试几次也没用？右转后蛇头在第 4 列第 1 行，果子在第 3 列第 7 行。蛇头上面是墙，下面是身体，又不能掉头，只能先向右一格。之后向下 6 格，再向左 2 格，共需 9 步。图中第 2 和第 3 步经过原本的蛇身，届时蛇尾已移开。图是根据回放绘制的路线示意。

**这种情况常见吗？** 回到主实验，203 局看到了最后一颗果子。仅按横向和纵向距离相加，即使忽略蛇身和转向限制，已有 10 局来不及。这个下限只说明当时的局面，前面绕路也会耗掉步数。上面的右转分支单独计算。

**下一版试什么？** 优先让最后一颗果子出现在剩余步数内能到的位置。其他规则不动。如果没有合适的空格，保留原规则，单独记录次数。复测时同时看果子出现时已无解的局数、各组胜率和剩余步数。这个改动还没实测。

## 多看一步和记住经验分别有什么用

前瞻只能看走完这一步之后有哪些出口、能不能更接近眼前的果子。吃完之前看不到下一颗果子。记忆对照只改变是否保留这个玩家积累的行动经验。每一对使用相同的模拟身份、开局和随机条件。

| 对照 | 有该能力时独赢 | 关闭后独赢 | 胜负相同 | 通关率差 | 95% 模拟区间 |
| --- | ---: | ---: | ---: | ---: | --- |
| `pilot` 前瞻 | 9 | 1 | 62 | +11.11 个百分点 | 仅 3 组独立种子 |
| `full` 前瞻 | 55 | 13 | 412 | +8.75 个百分点 | +5.63 至 +12.29 |
| `full` 前瞻，另一批开局 | 48 | 20 | 412 | +5.83 个百分点 | +1.46 至 +10.42 |
| `full` 记忆 | 24 | 31 | 425 | −1.46 个百分点 | −5.21 至 +2.50 |
| `full` 记忆，另一批开局 | 24 | 9 | 447 | +3.13 个百分点 | +1.25 至 +5.21 |

`full` 的两批开局中，前瞻都有收益。记忆的结果随开局变化，暂时无法判断跨局经验是否普遍有用。两批沿用同一批玩家，每批 480 对。区间按共享关卡种子的 20 组玩家整组重抽，只反映这套模型下的波动。[计算说明](../docs/experience.md)

### 哪些人受益

`full` 中每档熟练度有 120 名玩家。主实验每人玩 25 局，前瞻对照每人另外跑一对。表内只列第一批陌生开局。

| 熟练度 | 主实验通关 | 前瞻带来的通关率差 |
| --- | ---: | ---: |
| 入门 | 277 / 3,000 | +10.00 个百分点 |
| 普通 | 1,015 / 3,000 | +15.83 个百分点 |
| 熟练 | 2,285 / 3,000 | +7.50 个百分点 |
| 高手 | 2,714 / 3,000 | +1.67 个百分点 |

还可以按偏好看。同一批主实验里，每种偏好有 80 名玩家，各玩 25 局。

| 偏好 | 通关局数 / 2,000 | 发现感 |
| --- | ---: | ---: |
| 策略解谜 | 1,198 | 11.0 |
| 肉鸽构筑 | 994 | 11.7 |
| 动作街机 | 955 | 11.7 |
| 叙事探索 | 986 | 11.9 |
| 经营收集 | 1,210 | 11.4 |
| 休闲消除 | 948 | 12.9 |

这些分组描述预设偏好下的行为。贪吃蛇里没有构筑环节，这一偏好在这里能发挥的作用有限。组间的数字差异需要另做比较，无法用来推测谁更喜欢这款游戏。

在第 2–5 局，有新互动的重玩占 36.6%（702/1,920）。到第 21–25 局只剩 1.9%（46/2,400）。直行、左转、右转与进食、走入腾空的尾格能形成的组合有限。继续沿用熟悉走法也会降低这项指标。单纯换果子的位置不算新互动。

## English

[Back to the README](../README.en.md#snake-playtest-report) · [Replay commands](#重放第-29-步)

[See all nine targets and measured results](health.md#english) from a separate 1,440-run study with preregistered goals.

The pilot recorded 170 wins in 360 main runs. The lab also played 936 control runs. Of the 190 losses, 113 were wall crashes, 47 were self-collisions and 30 ran out of moves. Among the wall crashes, the model had picked a safe move 68 times. Another 40 times it picked a losing move despite having a way out. In 5 cases every input would have ended the run. The model has a preset slip rate, so these counts cannot tell you how often people mistype a move.

**Run 5, move 29.** On seed `94528`, `usual-strategy-002` picked right but went straight. Keeping the first 28 inputs and forcing right once got the fourth fruit in all six replays. All six then ran out of moves. The top edge and the snake’s body force the first step east. The shortest path then goes six steps south and two west as the tail moves away. That takes nine moves with seven left.

**How often is the final fruit out of reach?** In the original pilot, 203 runs reached the last spawn. Even ignoring the body and counting only horizontal and vertical distance, the last fruit was already too far away in at least 10 of those runs. Earlier detours can contribute. Try changing only the final spawn to favor reachable cells, then check both reachability and win rates. This change is still a proposal.

**A larger run.** With `full`, 480 players played 25 times each. They won 6,291 of 12,000 runs. The lab ran 11,040 additional controls. Lookahead can evaluate exits after a move but can’t see the next fruit. Each comparison uses the same 480 players on two sets of unfamiliar openings.

| Comparison | First set, win rate difference | Second set, win rate difference |
| --- | ---: | ---: |
| One move of lookahead | +8.75 pp | +5.83 pp |
| Retaining memory | −1.46 pp | +3.13 pp |

Lookahead helped on both sets of openings. The effect of memory changed direction. In the first set, the gain from lookahead was 10.00 percentage points for beginners, 15.83 for regulars, 7.50 for experienced players and 1.67 for experts. These are within-group comparisons, each based on 120 pairs.

On runs 2–5, players tried a new interaction in 702 of 1,920 runs (36.6%). On runs 21–25 the figure was 46 of 2,400 (1.9%). A familiar route can still be enjoyable. Each simulated player was assigned 25 runs, so the experiment cannot measure voluntary replay.

## 重放第 29 步

先按[首页](../README.md#使用)生成 `snake-pilot`。在仓库根目录执行。Run the [pilot](../README.en.md#how-to-use) first, then run these commands from the repository root. The branch changes one input. The last two commands refresh the report and check the logs.

```sh
run=snake-pilot__usual-strategy-002__0005
python3 lab.py evidence --run "$run" --decision 29 --all
python3 lab.py replay --run "$run" --decision 29 --project @frozen --repredict --repeat 2
python3 lab.py branch --run "$run" --decision 29 --project @frozen --alternative right --repeat 6
python3 lab.py report --experiment snake-pilot --all
python3 lab.py audit --experiment snake-pilot --deep
```

<details>
<summary>核对撞墙和最后一颗果子的计数 · Check the wall crashes and final spawns</summary>

```sh
python3 - <<'PY'
import gzip
import json
from collections import Counter
from pathlib import Path

counts = Counter()
for path in Path("experiments/snake-pilot/runs").glob("*/*.json.gz"):
    with gzip.open(path) as f:
        steps = json.load(f)["steps"]
    last = steps[-1]
    if last["feedback"]["cause"] == "撞墙":
        safe = {a["id"] for a in last["actions"] if not a["loss"]}
        counts["wall"] += 1
        counts["safe_intent"] += last["decision"]["intended"] in safe
        counts["no_exit"] += not safe
    view = next((s["view"] for s in steps if s["view"]["score"] == 4), None)
    if view:
        counts["last_spawn"] += 1
        distance = sum(abs(a-b) for a, b in zip(view["body"][0], view["fruit"]))
        counts["too_far"] += distance > view["moves_left"]
print(counts)
PY
```

</details>

### 复现 12,000 局实验

Use a separate experiment ID for the longer test.

```sh
python3 lab.py play --project fixtures/snake --preset full --workers 3 \
  --controls all --id snake-full --question '贪吃蛇里，转弯前多看一步能提高通关率吗？'
```

| 在 `experiments/<id>/` 中查找 · File | 内容 · Contents |
| --- | --- |
| `report/SUMMARY.md` | 诊断与建议 · Findings and suggested tests |
| `analysis/experience-scores.csv` | 行为指标、同类分位和公式 · Behavior, peer percentiles and formulas |
| `analysis/experience-validation.csv` | 真人问卷的验证误差和缺失原因 · Rating validation errors and missing evidence |
| `analysis/experience-groups.csv` | 熟练度和偏好 · Skill and play style |
| `analysis/experience-windows.csv` | 各次重玩的新互动 · New interactions by run |
| `analysis/episodes.csv` | 每局结果与败因 · Outcomes and causes of failure |
| `analysis/controls.csv` | 前瞻和记忆对照 · Paired win rates and intervals |
