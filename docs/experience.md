# 体验分数怎么看

打开一次实验的 `report/index.html`，点「体验」。表格下的「主要发现与建议」列出发生了什么、证据有哪些局限，以及下一版可以试什么。点「分组、个人得分和算法」进入 `report/experience.html`。选熟练度、玩法偏好或某一位玩家，再点维度名，就能看样本量、计算方法和对应的回放。

**先看诊断，再看分数。** 比如一个改动让挑战感从 20 增到 50，说明模拟玩家失败得更多了。要判断它有没有改善体验，得看设计目标、哪些人受影响，以及他们下次遇到同样的困难能不能解决。各项没有相同的好坏方向，报告不算总分。

## 从已有日志生成

在实验室目录运行下面的命令。把 `relay-smoke` 换成自己的实验名或路径。重新生成报告不需要再跑一遍游戏。

```sh
python3 lab.py report --experiment relay-smoke --all
python3 lab.py audit --experiment relay-smoke
python3 lab.py brief --experiment relay-smoke --json
```

新建实验用 `play`。需要研究跨局学习和多想一步的价值时，选 `--controls core`。`--deep` 还会生成可用的配对回放。要扩大陌生地图上的配对样本，可预先定好 `replicate` 的轮数。请在实验前确定要验证的问题、最小有用差异和样本量。探索性结果适合找下一次该测什么。

## 八项行为指标

比例乘以 100，显示一位小数。横线表示该项不适用或证据不足。零分表示有可用观察且测得的比例为零。

| 维度 | 实际计数 | 解读时需要注意 |
|---|---|---|
| 成长感 | 同一玩家在相同陌生局面中，保留经验独赢的次数，除以两边胜负不同的次数 | 清空记忆作对照。角色在一局中变强单独统计。 |
| 爽感 | 默认统计至少能判定两个阶段结果、且连续达标至少两次的局所占比例 | 游戏可以改用可验证的多目标结算。只能说明事件发生了多少次。 |
| 自主感 | 合并相同后果后，至少两种结果有竞争力的决策占比 | 先按局平均。竞争范围由实验的 `thresholds.competitive` 决定。参考值可能低估长期收益。 |
| 策略深度 | 同一记忆和开局下，额外规划独赢次数除以胜负不同的配对数 | 需要有实际推演记录。不同熟练度的胜率差按百分点另列。 |
| 发现感 | 重玩时首次用出新方法、新规则或新组合的局所占比例 | 首次主动操作的一局建立历史。熟练后沿用有效解法也会让这个比例下降。 |
| 挑战感 | 失败局数除以有明确胜负的局数 | 截断、异常和无胜负的结束不记作失败。 |
| 挫败风险 | 在第一次可归因失败之后，场景和败因都曾出现过的失败占比 | 没有第二次可归因失败的玩家不参与平均。 |
| 重玩意愿 | 待校准 | 固定局数无法测出意愿。允许自主停止时另列模型选择继续的次数，真人意愿仍需独立数据。 |

**配对分数的 50 分表示两边各赢一半有分歧的对局。** 假设共 100 对，额外规划独赢 7 对，少做规划独赢 3 对，另有 90 对结果相同。策略深度是 70 分，实际胜率差只有 +4 个百分点。两项配对指标都至少要有 10 对胜负不同才报分。这个门槛用于抑制稀疏样本，不能替代效应区间。

其余行为比例先按人算，再对有数据的玩家等权平均。表内的合并分子、分母用于核数。若每个人遇到的机会不同，把它们直接相除会得到另一个统计量。

## 每次都检查的三个问题

1. **重玩还有新发现吗？** 五局以内逐局列出。更长的实验单列首局，再按第 2–5、6–10 局等分段，保留最后的短段。各段给出有新互动的局数、可评估重玩的局数和每局首次用出的互动数。窗口按局汇总，分数按玩家平均。允许中途退出时要看各段剩下多少人。
2. **变强的是角色还是玩家？** 一局内只比较同一次尝试到达的前后两个同类阶段。记录每次操作实际收益的均值和提升局数。跨局学习用保留或清空记忆的陌生地图对照。能走到后期的人本身就经过筛选。
3. **多想一步，谁能受益？** 按熟练度列出配对胜率差、样本数和区间。一个组的区间跨过零时，收益方向仍不确定。要证明两组收益确有差异，还需要直接检验组间差值。

报告把缺少的证据列在「还有哪些问题答不了？」里。各组的玩法偏好在实验前设定。观察某种偏好下的行为，无法推算真实市场中有多少人喜欢这款游戏。

**不确定性。** 分数的 95% 模拟区间用固定种子，将共享地图的玩家和他们的全部尝试作为一整块，有放回抽样 4,000 次，取 2.5% 和 97.5% 分位数。有效块少于 `thresholds.interval_clusters`、重抽后有效比例太低或没有可估计的变异时不显示区间。胜率差是另一个统计量。完整且均衡的样本沿用原对照的重抽次数和总体种子。分组复用相同抽样方法，按水平和偏好派生独立种子。样本不完整时对有效配对按块重抽。这些区间只反映给定模型下的抽样波动。

**多批对照。** 不把重复参与者算成新人。主表优先使用无故障且覆盖人数更多的批次。同等条件下依次考虑独立复测、轮数、局序和名称。其余批次单列，选择过程不比较哪组效果更大。

## 接入某个游戏的结算规则

可信的本地适配器可在 `adapters/<domain>/display.py` 定义下面的回调。默认使用连续达标。若游戏没有适合解释为爆发的事件，将 `mode` 设为 `off`。仅在游戏记录了对应事件时使用下面的示例。

```python
def experience_rules(manifest):
    return {
        "mode": "multi_rule",
        "stage": "遭遇",
        "activity": "收益",
        "region": "区",
        "first": 1,
        "last": 3,
        "kind": "regular",
        "event": "follow_up",
    }
```

- `multi` 检查一次主动操作实际结算的 `feedback.impact > 0` 和 `feedback.targets >= 2`。`multi_rule` 还要求同一手的 `feedback.rules` 非空。每场最多计一次。缺少必要反馈时整场不参与计算。`event` 可额外检查同一手是否有指定事件。
- `first` 和 `last` 要对应两个不同的 `stage.district`。`kind` 只选择可比较的阶段类型。没有可比阶段就省略这三项。
- `last_scene` 可记录首次挑战失败后、再次到达目标之前的阶段数。`cause_labels` 可将日志里的场景和败因组合翻译成玩家看得懂的名字。保留原始记录供复核。

## 文件与接口

| 位置 | 内容 |
|---|---|
| `report/index.html` 和 `report/SUMMARY.md` | 总表、主要发现、解释边界与实验建议 |
| `report/experience.html` | 离线筛选、计算依据、回放、个人建议 |
| `analysis/experience.json` | 完整指标、规则、窗口、对照批次、分组与逐人结果 |
| `analysis/experience-scores.csv` | 八项得分、分母、诊断与缺失原因 |
| `analysis/experience-groups.csv` | 总体、熟练度、玩法偏好和交叉分组 |
| `analysis/experience-players.csv` | 逐人得分、原始次数、常见开局和建议 |
| `analysis/experience-windows.csv` | 各组按局序汇总的趋势 |

外部 Agent 读 `brief.experience`。`scores` 给出分数、原始比例、计数、区间和缺失原因。`groups` 包含各组配对差值。`findings`、`trend`、`within_run` 和 `gaps` 分别给出发现、重玩趋势、局内成长和证据缺口。`files` 是当前机器上的实际路径。详情见 [Agent 使用约定](agent.md)。

## English

Open `report/index.html` and choose **体验**. The first table shows all eight measures. Follow the link to `report/experience.html` to compare skill levels and play styles or pick one player. Select a row for the formula, sample size and available replays. The generated report uses Chinese labels.

Two scores measure paired wins. For learning and planning, a score of 70 means the treatment won 70% of the pairs **where the outcome changed**. Always check the percentage-point difference across all pairs. A score needs at least ten changed outcomes. The other rates give each eligible player equal weight. Higher challenge and frustration risk mean more losses and more repeated failures respectively. A dash means the measure lacks evidence. The lab leaves human replay intent unscored.

Use `python3 lab.py report --experiment relay-smoke --all` to build these files from saved logs. Replace `relay-smoke` with your experiment. For an external agent, read `experience` in the output of `brief --json`. Start with `findings` and `gaps`, then check `scores`, `trend`, `within_run` and `groups` against the replays. To share results, use the CSV files in the table above and review them for private data first.
