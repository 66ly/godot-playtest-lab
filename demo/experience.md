# Signal Relay · 连续过门很容易，为什么新人常常输？

[English](#english) · [回到示例](README.md) · [查看计算方法](../docs/experience.md)

这次用示例游戏的默认提示，跑了 72 名模拟玩家，每人 5 局。360 局里赢了 294 局。只看总数，很容易以为难度合适。按熟练度拆开看，入门组输了 60 局，普通组输了 6 局，另外两组一局也没输。每组都玩了 90 局。

## 这 360 局的体验诊断

| 实际观测 | 结果 | 在游戏里发生了什么 |
|---|---:|---|
| 记忆带来的胜率差 | 0.00 个百分点 | 换到陌生地图后，72 对保留记忆和清空记忆的尝试胜负都相同。 |
| 相邻两道门达标 | 95.0% | 342 局至少连续两道门达标。把条件收紧到连续三道，比例降到 86.7%。 |
| 有多种近似选择 | 0.0% | 2,136 次决策中，没有一次有两种后果达到当前的竞争门槛。 |
| 前瞻带来的胜率差 | — | 本次对照中没有实际推演候选动作。 |
| 出现新互动的重玩 | 8.3% | 288 局重玩里，24 局用出了新互动。 |
| 单局失败率 | 18.3% | 66 局失败，其中 60 局来自入门组。 |
| 同场景同因再败率 | 70.8% | 12 名模拟玩家至少有两次能查明原因的失败。先算每个人的重复失败比例，再取平均。 |
| 模型主动继续率 | 未观察 | 实验给每名玩家安排了五局。 |

一次顺利穿过两道门，离六道门拿到五个信标的通关条件还很远。仅凭这一项，无法判断游戏玩起来是否过瘾。这个示例没有足量的同类游戏和独立真人评分，所以同类分位与问卷预测都留空。

## 重玩时还会发现什么

| 局次 | 有新互动的局数 | 失败局数 |
|---|---:|---:|
| 第 1 局 | 建立历史 | 12 / 72 |
| 第 2 局 | 12 / 72 | 24 / 72 |
| 第 3 局 | 12 / 72 | 12 / 72 |
| 第 4 局 | 0 / 72 | 12 / 72 |
| 第 5 局 | 0 / 72 | 6 / 72 |

第四、五局里没人用出新互动。也有可能是玩家已经找到了可靠的走法。六种预设玩法偏好在这批数据上的表现相同，这个场景没能把偏好差异表现出来。

**下一次我会先改一道门。** 保留原来的安全路线，另给一条能提前为下一道门就位的路线。换回同一批玩家和地图，观察两条路线是否都有人用、第四局还有没有人尝试新走法，以及入门组的失败率有没有升高。

## 复现这张表

在仓库根目录运行下面的命令。报告可以离线打开。示例名已经用过时，请给新实验换一个 ID。

```sh
python3 lab.py play --project fixtures/relay --preset pilot --workers 3 --controls core --deep --id signals
python3 lab.py brief --experiment signals --json
```

打开 `experiments/signals/report/experience.html`。选入门组，再点「同场景同因再败率」，可以找到重复失误的回放。机器可读结果在 `experiments/signals/analysis/experience.json`。这次用的是默认场景，和[提前提示的版本对照](README.md)是两次独立实验。

## English

**Most players put together a streak. Beginners still lost two out of three runs.** In this pilot, 72 simulated players made five attempts each. Of the 66 losses, 60 came from beginners and six from the next skill level. The two more experienced groups cleared all 90 attempts each.

| Observed behavior | Result | What the game recorded |
|---|---:|---|
| Win rate change with memory | 0.00 pp | Keeping or clearing memory produced the same outcome in all 72 pairs. |
| Two gates in a row | 95.0% | 342 of 360 runs cleared two consecutive gates. Three in a row brought the rate down to 86.7%. |
| Multiple competitive moves | 0.0% | In 2,136 decisions, no two distinct outcomes came close enough under the reference rule. |
| Win rate change with lookahead | — | The adapter never evaluated alternative moves in the planning arm. |
| New interaction on replay | 8.3% | Players tried something new on 24 of 288 repeat attempts. None did on attempts four or five. |
| Loss rate | 18.3% | Players lost 66 of 360 runs. |
| Repeat losses | 70.8% | Twelve players lost at least twice with a known cause. The rate averages their individual repeat-failure rates. |
| Voluntary continuations | Unobserved | The experiment required five runs from everyone. |

We have no eligible peer pool or independent human ratings for this example. All six play styles performed alike in this scenario. A useful next test would give one gate two viable routes. Keep the safe path and offer another that sets up the next gate. Replay the same maps and check who uses each route, whether players still try new moves on attempt four, and how often beginners lose.

Run the two commands above from the repository root, then open `experiments/signals/report/experience.html`. Select a skill level and click any measure to see the evidence. See the [method notes](../docs/experience.md#english) for the denominators and the limits of the model. The [cue timing comparison](README.md#english) uses separate trials.
