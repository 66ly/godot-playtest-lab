# 游戏设计健康诊断

假设一个刚接触游戏的人至少应该赢两成。普通难度里多想一步也应该有用。怎样知道改动能同时做到这两件事？

先把两件事分别写进目标，再去看每组模拟玩家做了什么。报告会告诉你哪一项偏离了预期、哪些数据还不够、下一次可以只改哪一条规则。每个问题都保留自己的单位。你可以随时从结果回到对局或配对数据。

[English](#english) · [设计与验收计划](design-health-plan.md) · [单项机制对照](health-experiment.md) · [三类证据](experience.md)

## 第一次使用

在实验室根目录运行。这个例子使用仓库中的贪吃蛇，288 名模拟玩家各玩 5 局，主实验共 1,440 局。另跑记忆、前瞻和基线对照，不把它们算成新玩家。

```sh
python3 lab.py play --project fixtures/snake --preset design \
  --config templates/snake-health-run.json --targets templates/snake-health.json \
  --controls core --deep --workers 3 --id snake-design
python3 lab.py health --experiment snake-design --verify
```

打开 `experiments/snake-design/report/health.html`。可以只看偏离目标的检查，展开查看分母、区间、不同解释和复测办法。按能力和玩法偏好各有一张表。两张表统计同一批模拟玩家，不可相加。点开一组可以核对每项证据。

正常的 `play`、`run` 和完整 `report` 也会生成诊断。没有目标时先用适配器提供的设计假设，再没有就用通用示例。报告会注明来源。请根据游戏类型和目标玩家修改，示例没有行业标准的含义。

## 如何理解百分比

**实测值**描述某件事出现的频率或某个条件带来的差异。例如，入门组在 360 局里输掉 315 局，失败率为 87.5%。前瞻对照中只有前瞻一方赢的有 33 对，只有另一方赢的有 15 对，240 对同胜或同败。把全部 288 对算进去，净胜率差为 `(33 − 15) ÷ 288 × 100 = 6.25` 个百分点。这组开局的区间跨过零，不能认定多想一步必然有用。

**证据覆盖率**等于能够评估的项目数除以全部目标数，包含区间跨界的项目。**目标达成度**等于已确认达标的项目数除以全部目标数。两者都保留未测到的目标。比如 10 个目标中 4 个达标，1 个偏离，2 个跨界，3 个缺证据，覆盖率为 70%，达成度为 40%。未确认任何达标或偏离时，达成度留空。请先看分项，尤其是硬性目标。增减项目就会改变分母，使用不同目标清单的两个版本不宜直接比较。

| 报告状态 | 默认判定 | 下一步 |
|---|---|---|
| 已达标 | 估计值和整个 95% 模拟区间都在目标内，含边界 | 换地图或换人群复核 |
| 偏离目标 | 估计值和整个区间都越过同一侧边界 | 看失败样本、反向案例和其他解释，再试一次单因素改动 |
| 待核实 | 区间碰到或跨过目标边界 | 补独立种子块，保留原目标 |
| 证据不足 | 机会、记录、独立开局、可比条件或实际策略调用不足 | 查缺失原因。空白不能当作零 |

一项明确偏离的硬性目标会标成 P0，其他明确偏离标成 P1，跨界项为 P2。同级沿用清单顺序，首页先列前五项。即使达成度很高，也要单独解决 P0。没有目标的读数只供探索，无法提高达成度。

## 给自己的游戏设目标

复制 [贪吃蛇目标](../templates/snake-health.json) 后修改。新实验用 `play --targets 文件` 或 `run --targets 文件` 在试玩前把清单存入实验计划。也能在配置文件里提供 `health_targets`，两种入口只选一个。下面是一份精简的有效配置。

```json
{
  "version": "design-targets-1",
  "name": "入门难度",
  "description": "希望第一次玩就能看到获胜的机会，也给愿意思考的玩家留点空间。",
  "checks": [
    {"metric":"faults","unit":"%","max":0,"scope":"observed","critical":true},
    {"metric":"challenge_learn","unit":"%","max":80,"name":"入门玩家的整体失败率是否在八成以内？"},
    {"metric":"planning_usual","unit":"pp","min":3,"name":"普通玩家多想一步能多赢吗？"},
    {"metric":"discovery_taste_draft","unit":"%","min":30,"name":"偏好构筑的玩家重玩时会用到新组合吗？"}
  ]
}
```

- 每项用唯一的 `metric`，填写 `unit` 和至少一个边界 `min`、`max`。百分数写 80，胜率差写 3 并用 `pp`。不接受反向区间、重复 ID 和未声明的单位。
- `scope` 默认是 `interval`。默认至少要有 30 条符合条件的观测及配置规定的独立种子块，初始配置为 6 块。可设置 `min_samples` 和 `min_blocks`。块数不能低于估计器要求。没有足够多改变胜负的配对时只描述结果。记忆与前瞻默认至少需要 10 对改变胜负。
- `scope: "observed"` 用于检查这批记录本身。比如一次崩溃就要排查。默认至少一条观测和一个块，不外推到总体。尚未跑完时暂停判断，已触发的零容忍硬限制会当场标明。
- `critical` 表示硬性目标。`name`、`dimension`、`rationale`、`alternative`、`action`、`verify` 可以写成自己的问题、归类、依据、其他解释、试改和复测步骤。`audience` 仅是展示文字。要换分母，请用实际分组指标，报告优先显示数据对应的组名。
- 小样本先确认能否测到。在看过结果后改目标，报告会标成回顾性分析。准备验证时另开新 ID 和新种子，先登记再运行。

### 不用重打就能改目标

```sh
python3 lab.py health --experiment snake-design --catalog
cp experiments/snake-design/analysis/health-targets.json review.json
# 编辑 review.json 后运行
python3 lab.py health --experiment snake-design --targets review.json
python3 lab.py health --experiment snake-design --full --json
python3 lab.py health --experiment snake-design --defaults
```

`--targets` 改变本次报告采用的目标。后续重建会保留它。`--defaults` 恢复原先登记的目标，若从未登记则恢复默认清单。原始对局、策略和清单不会被改写。只读核对用 `health --verify`。检查旧实验时，先运行 `report --experiment ID --all`。要从原始记录重算缓存，再加 `--refresh`。完整审计用 `audit --experiment ID --deep`，会逐局检查可选行动等证据与记录是否一致。

## 指标怎么选

运行 `health --experiment ID --catalog` 获取这批记录可用的 ID、单位、分母和局限。条数为零说明没有可评估的样本。场景编码由适配器提供。

| 设计问题 | 主要指标 | 读数边界 |
|---|---|---|
| 玩家有选择吗 | `no_play`、`one_effect`、`cosmetic`、`agency`、`agency_strict`、`no_choice` | 先核对常规操作和等价结果，再看参考收益接近的选择。参考收益只代表当前评估 |
| 提前规划有用吗 | `planning`、`planning_gap`、`search`、`greedy`、`fresh_planning` | 前瞻与即时、高手与普通组、搜索与贪心、贪心与随机分别比较。空白记忆实验另列 |
| 成长来自哪里 | `growth`、`mastery`、`fixed` | 分开读局内每手收益、跨局记忆和固定进度的记忆效应。进度和胜利条件不同时不可相减推断永久强化 |
| 熟悉以后还有变化吗 | `discovery_early`、`discovery_late`、`discovery_change`、`familiar_late` | 首局只建档，首尾变化要求同一人在两段都实际参与。熟悉的打法也可能是熟练的表现 |
| 选项和构筑集中吗 | `build_top`、`build_effective`、`archetype_top`、`archetype_effective` | 菜单出现次数、选择次数、局末分类和分组胜负分别列出。有效种类数为 exp(−Σ p ln p)，不表示强度 |
| 资源紧张吗 | `shelf_none`、`shelf_all`、`self_cost` | 入店余额与整组可同时购买的价格比较。购买力、实际交易、行动自损彼此独立 |
| 节奏、失败和提示如何 | `turns`、`turns_boss`、`challenge`、`friction`、`warning`、`payoff_strict`、`notice` | 只数玩家回合。到达首领的人是筛选过的样本。重复败因和预告不足是值得回看的信号 |
| 数据可靠吗 | `faults`、`no_decision`、`forced` | 分清异常、中断、没有可评分选项和强制等待 |

对 `challenge`、`planning`、`mastery`、`agency`、`payoff`、`discovery`、`friction` 可追加能力后缀，如 `_learn`，或偏好后缀，如 `_taste_strategy`。偏好由模型指定，不能当作真人喜欢该游戏的比例。

比较时，共用地图序列的身份和每个身份的整段历史一起抽样。重复使用同一组地图，不能增加独立样本数。区间仅描述模型下的抽样波动。多个检查分别判断，不保证所有 95% 区间同时覆盖真值。优先级用于筛查，不代替独立复验。

同类游戏分位和问卷预测各自保留原有验证条件。模拟玩家按计划重复游戏，无法据此判断真人是否会主动再来一局。要验证某条规则，请看[单项机制对照](health-experiment.md)。

## Agent 与本机适配器

`brief --experiment ID --json` 的 `health` 和 `play` 返回的 `brief.health` 包含总览、目标来源、分组、优先项、缺失证据、对照和文件地址。先读 `available`，再读 `overall.blocked`、`priorities` 和 `gaps`。完整输出用 `health --full --json`。离线文件包括 `report/health.html`、`report/HEALTH.md`、`analysis/health.csv`、`analysis/health.json` 和 `analysis/health-targets.json`。

需要专属指标时，在实验室中受信任的 `adapters/<domain>/health.py` 提供下列可选接口。未声明 domain 时用适配器 ID。不要从待测项目自动加载脚本。每次升级后用已保存的对局复算。

- `observe(run)` 接收一局原始记录，返回可序列化的精简观测。商店用 `{"shops":[{"step":3,"cash":10,"prices":[4,8]}]}`，每次访问只记购买前的一份余额和同组商品。无法确认时省略。
- `archetype(row)` 按局末可见记录返回一个互斥类别，无法区分时返回 `None`。报告给出分类覆盖率。`label(method)` 可替换菜单编码的显示名称。
- `measurements(manifest, overview, rows, experience)` 返回新增指标。用 `UNITS` 声明 ID 和单位，不能替换标准指标。`row["trace"]["adapter"]` 是自己的精简观测。计数型指标可调用 `playtest.health.signals.rate`，每局提供分子、机会数和示例步骤。`LABELS` 可以为场景代码设置可读名字。
- `targets(manifest)` 可返回一份示例清单或 `None`。验证前请用显式文件登记。

`python3 lab.py health-check --json` 在不启动游戏的情况下跑已知答案的自检。它覆盖合成缺陷、正常对照与证据不足情形。自检通过不能说明系统能预测真人体验。

## English

Use the Snake commands at the top to run the example. Open `report/health.html` in the experiment directory. The report separates measured behavior, evidence from comparable games and independently validated human predictions. It also checks your own design goals. Read the counts first. Coverage includes checks whose intervals overlap the target boundary. Attainment counts confirmed passes only. Both use all registered goals as the denominator. Missing evidence never raises attainment.

Copy the Snake target template for a new game. Supply it with `play --targets FILE` before a run. Inspect the metric names, units and denominators with `health --experiment ID --catalog`. A retrospective `health --experiment ID --targets FILE` keeps the original plan intact. Use `--defaults` to restore it. A percentage point measures an absolute difference between rates. Keep tied pairs in the denominator.

The default interval check needs 30 observations and six independent seed blocks. The entire 95% interval must meet the target. Crossing a boundary calls for another test. Use `"scope":"observed"` for requirements about the recorded batch alone, such as zero crashes. A confirmed critical miss overrides other successes. Individual intervals do not guarantee joint coverage across a long checklist.

Run `health-check` to exercise the diagnostic logic on known outcomes. For a rule change, preregister one primary effect and separate guardrails with `intervention`. Choose `--planning` to keep each version’s learned history or `--fresh-planning` to reset memory and use the initial save in both versions. Check the effect on both winning and effort before recommending the change.
