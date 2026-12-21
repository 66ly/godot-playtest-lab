# Signal Relay · 提前看见信标，能提高达成率吗？

[English](#english) · [八项分数与玩家差异](experience.md) · [返回主页](../README.md) · [下载离线 HTML](https://github.com/66ly/godot-playtest-lab/raw/refs/heads/main/demo/index.html) · [查看游戏规则](../fixtures/relay/relay.gd)

**模拟玩家更容易过关，但提前提示解决不了所有失误。** 在有提示的 8,604 次穿门中，仍有 612 次没拿到信标。其中 270 次已经输入了正确方向。[追加实验](#延长窗口后)保持提示不变，只延长穿门时间。

[![同一扇门，A 组看到三个问号，B 组看到信标在左侧。](preview.png)](https://github.com/66ly/godot-playtest-lab/raw/refs/heads/main/demo/index.html)

## 怎么读这份报告

用浏览器打开下载好的 `index.html`。如果链接只显示源代码，也可以解压[仓库 ZIP](https://github.com/66ly/godot-playtest-lab/archive/refs/heads/main.zip)，打开 `demo/index.html`。所有数据都在文件内。点击三个示例按钮，或者选择一个身份，用左右方向键切换闸门。两边各自显示该次输入之前可见的标识。图中的曲线只表示起点和实际接触位置。

| 观察 | 模拟身份 | 局 / 门 | 在记录里可以核实的事 |
| --- | --- | --- | --- |
| 提示改变选择 | `usual-arcade-001` | 1 / 1 | 相同的 393 ms 延迟。A 选右，撞上危险。B 选左，拿到信标。 |
| 选对却没赶上 | `learn-strategy-002` | 1 / 3 | B 从左道出发，正确选择右道。502 ms 后发出指令，结算时只碰到了中道。 |
| 没提示也能赢 | `learn-strategy-003` | 4 / 3 | 两组都拿到信标，最终各拿到 5 个。单次成功无法证明读懂了提示。 |

## 实验设计

原生 Godot 4.7.1 场景按 60 Hz 更新，船速每秒 600 像素，车道间距 100 像素。每局最多 6 扇门，取得至少 5 个信标算成功，错过 3 次提前结束。每扇门只提交一次目标车道。输入前保留上一次的位置，接触由 `Area2D` 结算。

- [A 组](../config/relay-a.json) 隐藏目标和风险提示。[B 组](../config/relay-b.json) 提前给出它们的位置。唯一改动项为 `scenario_options.warning`。这改变了策略可用的信息，视觉设计的易读性需要真人单独测试。
- 4 档能力 × 6 种偏好 × 12 个共享种子块，共 288 个模拟身份。每个身份在每个条件玩 5 局，共 2,880 局，得到 1,440 个局对，没有排除项。
- 主种子 `48317`。两组沿用相同内容与策略随机流，冻结局间游戏进度。首局记忆相同，后续 1,152 对的起始记忆已经分化。仅看首局，A 为 0/288，B 为 240/288。
- 差值按 B 减 A 计算。先对每个身份的 5 局求均值，再对各组等权汇总。以 12 个共享种子块为单位重采样 1,200 次，取两侧分位数。[统计口径](../docs/model.md)

| 模拟组 | 隐藏信标 A | 显示信标 B | 差值（百分点） |
| --- | ---: | ---: | ---: |
| 入门 | 12 / 360 | 222 / 360 | +58.33 |
| 普通 | 12 / 360 | 348 / 360 | +93.33 |
| 熟练 | 6 / 360 | 354 / 360 | +96.67 |
| 高手 | 6 / 360 | 354 / 360 | +96.67 |
| **全部** | **36 / 1,440（2.50%）** | **1,278 / 1,440（88.75%）** | **+86.25** |

差值的 **95% 模拟区间为 +82.08 至 +90.42 个百分点**。其中 1,242 对只有 B 成功，36 对都成功，162 对都失败，0 对只有 A 成功。未采集真人反馈。

**为什么看见信标仍会错过？** 每门 42 帧，相当于 700 ms。上面第二个例子里，扣除模拟延迟剩约 198 ms。横跨两道到达目标中心需要约 333 ms。真实接触由碰撞体决定，这个时间计算只解释可能的原因。错过的 612 次里，270 次输入正确，占 44.12%。这些是穿门次数，不能当成 270 名不同玩家。

**下一轮可以推翻的假设**　保持信标可见，仅把窗口从 42 帧改为 54 帧。主要比较相同起点、需横跨两道且输入正确的局面中，未接触信标的比例。如果该比例没有下降，优先检查输入应用时刻和碰撞判定。即使下降，仍需向真人确认节奏是否变慢过多。

## 延长窗口后

我们用[第三份配置](../config/relay-window.json)检验了上述假设。提示保持可见，每门从 42 帧（700 ms）延至 54 帧（900 ms）。

| 比较 | 42 帧 | 54 帧 |
| --- | ---: | ---: |
| 通关局数 / 计划局数 | 1,278 / 1,440 | 1,386 / 1,440 |
| 模拟达成率 | 88.75% | 96.25% |
| 可比的跨两道正确输入中，仍错过信标的次数 | 270 / 1,290 | 0 / 1,290 |

全样本的配对差为 **+7.50 个百分点**，95% 模拟区间为 +3.33 到 +11.67 个百分点。1,440 对都可用，其中 246 对的开局记忆因先前经历不同而分化。两个条件下，`learn-strategy-002` 第 1 局第 3 扇门的输入延迟同为 502 ms。延长后，它从左道成功到达右道。

第三行只计同一身份、局、门，在两边观察到的起始车道、正确目标、实际输入与输入延迟均相同，且要横跨两道的情况。1,290 对来自 288 个身份、924 对局。连续坐标可能存在差异，先前的失误也会影响能否到达某道门。该子集仅用于解释现象。延长窗口会使每门多等 0.2 秒，是否影响节奏仍需真人试玩。

## 复现

在[仓库根目录](../README.md)执行。第一条命令仅需 Python，后两条需要 Godot。

```sh
python3 tools/demo.py --check
python3 tools/demo.py --workers 3
python3 lab.py replay --run relay-visible__learn-strategy-002__0001 \
  --decision 3 --project @frozen --repredict --repeat 2 --json
```

若要复现延长窗口的追加实验，接着执行下面两条命令。它们会新增一批 1,440 局的模拟，并和已有的可见信标组配对。

```sh
python3 lab.py play --project fixtures/relay --preset check --config config/relay-window.json \
  --id relay-window --controls none --workers 2 --deep --json
python3 tools/window.py
```

生成的独立报告位于 `outputs/relay/index.html`。普通实验报告分别在 `experiments/relay-hidden/report/` 和 `experiments/relay-visible/report/`。`comparisons/relay-hidden-vs-relay-visible/paired.csv` 逐行列出配对结果。只看代码和数据接口可从 [导出脚本](../tools/demo.py)、[模拟策略](../playtest/policy.py) 和 [A/B 对照](../playtest/compare.py) 开始。

## English

[See a separate pilot with eight experience measures and a breakdown by skill level.](experience.md#english)

[Back to the project](../README.en.md) · [Download standalone report](https://github.com/66ly/godot-playtest-lab/raw/refs/heads/main/demo/index.html)

[![The hidden and visible conditions side by side.](preview.en.png)](https://github.com/66ly/godot-playtest-lab/raw/refs/heads/main/demo/index.html)

Open the file locally and select **English**. Pick a simulated player and run, then use the arrow keys to move between gates. The diagram connects the recorded starting lane to the contact lane. Each side shows only the cues available to its policy at decision time.

**Result.** Advance information raised the simulated win rate from 36/1,440 (2.50%) to 1,278/1,440 (88.75%). The paired change was **+86.25 percentage points** with a **95% simulation interval of +82.08 to +90.42 points**. Only B won in 1,242 pairs, both won in 36, and both failed in 162. No pairs were excluded.

**Design.** Godot 4.7.1 ran the native collision scene at 60 Hz. Each gate takes 42 ticks. The target is five beacons in six gates. The third miss ends a run. Only `scenario_options.warning` changed. The hidden condition conceals the safe lane and its associated preview. The visible condition supplies that information directly. This measures the value of information under the model. It cannot establish that people notice the cue or enjoy the change.

Four ability levels and six preferences share 12 seed blocks. Each of 288 identities plays five runs per condition, with matched content and policy random streams. Game progress is frozen. Policy memory can diverge after the first run. First-run wins were 0/288 in A and 240/288 in B. The estimate weights groups equally after averaging within identities. The interval uses 1,200 bootstrap resamples of whole seed blocks.

**Counterexample.** Select **Too late**. On gate 3 of the first run, `learn-strategy-002` chose the correct right lane from the left. A 502 ms input delay left about 198 ms in a 700 ms window. Crossing the two lane centers takes about 333 ms. The physics engine recorded contact in the middle lane. In the visible condition, 270 of 612 misses followed a correct input. These are gates, not distinct people.

**Follow-up.** With the cue still visible, extending the window from 42 to 54 ticks raised wins from 1,278 to 1,386 out of 1,440. The paired change was **+7.50 points** (95% simulation interval +3.33 to +11.67). In the 502 ms example, contact moved from the center to the right lane.

The [follow-up script](../tools/window.py) found 1,290 paired two-lane crossings in 924 matched runs. Both sides had the same displayed starting lane, target, correct input and input delay. Misses fell from 270 to zero in this subset. The continuous positions can still differ, and earlier failures affect which gates are reached. Treat this subset as descriptive. Human playtests should check the cost of an extra 0.2 seconds per gate.

To reproduce, run `python3 tools/demo.py --check` for a Python-only verification, then `python3 tools/demo.py --workers 3` for a native rerun. Open `outputs/relay/index.html`. The replay command in the report rechecks an individual decision against the frozen game snapshot. For the timing study, also run the two commands using `config/relay-window.json` and `tools/window.py` [above](#复现).
