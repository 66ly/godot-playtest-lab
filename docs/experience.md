# 体验诊断怎么看

打开 `report/index.html` 里的「体验」。先看动作、胜负和重玩记录，再看有无可比游戏和可信的问卷验证。点「分组、个人记录和算法」进入 `report/experience.html`。选熟练度、玩法偏好或单个玩家，点指标名看样本、算法和相应回放。下方的基准和真人预测只描述完整样本。

八项体验问题各自对应一项观测。比如失败率从 20% 升到 50%，首先能确定的是模拟玩家输得更多。他们是否更喜欢这样的难度，还要看设计目标、重试情况和[真人反馈](validation-guide.md)。报告不计算总分。

## 从已有日志生成

在实验室目录运行下面的命令。把 `relay-smoke` 换成自己的实验名或路径。重新生成报告不需要再跑一遍游戏。

```sh
python3 lab.py report --experiment relay-smoke --all
python3 lab.py audit --experiment relay-smoke
python3 lab.py brief --experiment relay-smoke --json
```

新建实验用 `play`。需要研究跨局学习和多想一步的价值时，选 `--controls core`。`--deep` 还会生成可用的配对回放。要扩大陌生地图上的配对样本，可预先定好 `replicate` 的轮数。请在实验前确定要验证的问题、最小有用差异和样本量。探索性结果适合找下一次该测什么。

## 八项行为指标

| 想了解什么 | 日志实际测到什么 | 分母与边界 |
| --- | --- | --- |
| 成长感 | 同一模拟玩家在同一张陌生地图上，保留经验和清空记忆的胜率差 | 所有结果可比的完整配对。同局升级收益另列 |
| 爽感 | 默认统计两个相邻阶段都成功的局。游戏也可以定义单手多目标反应 | 至少有两个阶段的结果可判断。另算目标恰好在连续两步达成的比例。多目标模式见下文 |
| 自主感 | 合并后果相同的操作后，至少有两种不同结果的参考收益相近 | 可计算参考收益的决策。先按局平均，再按人平均。另将容差减半重算 |
| 策略深度 | 玩家、种子、记忆和观察预算不变，开启和关闭额外前瞻的胜率差 | 所有可比配对。如果从未实际推演，保留空值 |
| 发现感 | 首次使用某种方法、规则或其组合的重玩局占比 | 有此前记录且本局有主动操作的重玩。第一局只建档 |
| 挑战感 | 单局失败率 | 自然出现胜负的局。崩溃、超时和截断不算失败 |
| 挫败风险 | 同一人再次在相同场景因相同原因失败 | 从该玩家第二次能归因的失败开始，只有一次失败时留空 |
| 重玩意愿 | 模型选择继续的次数占比 | 只有允许停止的实验才有选择次数。真人再玩意愿单独验证 |

**两项胜率差都用百分点。** 记实验条件独赢为 A，对照独赢为 B，结果相同为 C。`100 × (A − B) ÷ (A + B + C)`。例如多想一步独赢 9 对，反向独赢 1 对，62 对同胜或同败。全部 72 对的胜率差是 +11.11 个百分点。只看 10 对有分歧的结果会得到 90%，回答的是另一个问题。报告在胜负改变少于 10 对时标注样本提示，保留实际差值。未测试与测到零有区别。

**比例的权重。** 除自主继续按选择次数计算，其余行为比例先按人算，再对有数据的玩家等权平均。合并计数用于复核。不同玩家遇到的机会数不同，合并计数相除会得到另一个统计量。

**换个定义会怎样？** `sensitivity` 在原始日志上复核目标时序和可选路线。普通模式只改变两个目标间是否允许隔步。多目标模式优先检查指定的接续事件，未指定时检查是否至少三个目标。选择的参考收益容差由 `competitive` 降到一半，原有操作、等价后果合并、分母和权重保持不变。不会挑数值更高的结果作为主指标。

## 每次都检查的三个问题

1. **重玩还有新发现吗？** 五局以内逐局列出。更长的实验单列首局，再按第 2–5、6–10 局等分段，保留最后的短段。各段给出有新互动的局数、可评估重玩的局数和每局首次用出的互动数。窗口按局汇总，主表按玩家平均。允许中途退出时要看各段剩下多少人。
2. **变强的是角色还是玩家？** 一局内只比较同一次尝试到达的前后两个同类阶段。记录每次操作实际收益的均值和提升局数。跨局学习用保留或清空记忆的陌生地图对照。能走到后期的人本身就经过筛选。
3. **多想一步，谁能受益？** 按熟练度列出配对胜率差、样本数和区间。一个组的区间跨过零时，收益方向仍不确定。要证明两组收益确有差异，还需要直接检验组间差值。

报告把缺少的证据列在「还有哪些问题答不了？」里。各组的玩法偏好在实验前设定。观察某种偏好下的行为，无法推算真实市场中有多少人喜欢这款游戏。

**不确定性。** 行为比例的 95% 模拟区间用固定种子，将共享地图的玩家和他们的全部尝试作为一整块，有放回抽样 4,000 次，取 2.5% 和 97.5% 分位数。有效块少于 `thresholds.interval_clusters`、重抽后有效比例太低或没有可估计的变异时不显示区间。对两项胜率差，完整且均衡的样本沿用原对照的重抽次数和总体种子。分组复用相同抽样方法，按水平和偏好派生独立种子。样本不完整时对有效配对按块重抽。这些区间只反映给定模型下的抽样波动。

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

| 输出 | 内容 |
| --- | --- |
| `report/experience.html` | 可按熟练度、玩法和个人筛选的离线报告 |
| `report/SUMMARY.md` | 三层结论、主要发现、反例和下一次测试 |
| `analysis/experience.json` | 完整记录、公式、人数、证据定位、原始计数和验证摘要 |
| `analysis/experience-scores.csv` | 八项行为、单位、抽样区间、敏感性和同类分位 |
| `analysis/experience-groups.csv` | 总体、熟练度、玩法偏好、交叉分组 |
| `analysis/experience-players.csv` | 逐人记录、常用动作、缺失原因和复核建议 |
| `analysis/experience-windows.csv` | 按局序的变化 |
| `analysis/experience-validation.csv` | 四道题的预测、验证样本、误差及缺失原因 |

`brief.experience.model` 为 `experience-2`。单独运行 `brief` 时读返回对象的 `experience`。`behavior` 中的 `value` 和 `interval95` 已按 `unit` 缩放，`display` 可直接显示，`estimate` 是未缩放比例或差值。`sensitivity` 的 `base` 和 `alternative` 为原始比例。`benchmark.metrics` 给出每项游戏数、分位及参考分布，`median` 和 `iqr` 为未缩放值。`predictions.questions` 只给通过验证的问卷题返回 `estimate`。`context` 仅供理解外部研究。

旧 `scores` 仅保留核对计数。`score` 已停用，值为 `null`。配对的 `numerator` 和 `denominator` 仍是独赢数和胜负改变数，实际胜率差请读 `behavior`。`groups[].contrasts` 里的 `net` 和 `net_interval95` 仍是未缩放的胜率差。`groups[].behavior` 给出显示值。用 `files` 获取当前路径。旧实验不必重跑游戏，按上面的命令从日志重建即可。

[外部 Agent 使用约定](agent.md) · [验证和撤销](validation-guide.md)

## English

The first table reports rates and paired win-rate differences. An effect of +4 percentage points means four additional wins per hundred comparable pairs. It includes pairs with identical outcomes. For rates, each eligible player counts equally. The choice measure first averages over runs. Voluntary continuation uses choice opportunities. Required runs have no observed voluntary continuation rate.

`sensitivity` checks consecutive actions or stricter multi-target events and halves the allowed gap between competing outcomes. The 95% simulation intervals resample shared seed blocks. They capture simulation variability, not uncertainty about a human experience. Missing evidence remains null.

Read `experience.behavior` for measurements and units, `experience.benchmark` for optional peer percentiles and `experience.predictions` for separately validated questionnaire predictions. Legacy `score` fields are null. `experience.files` lists local paths. Run `python3 lab.py report --experiment ID --all` to regenerate from archived logs. See the [validation guide](validation-guide.md#english).
