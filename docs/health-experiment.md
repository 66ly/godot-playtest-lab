# 改一条规则之后，游戏好在哪里？

`intervention` 用两份真实的游戏记录检查一项改动。它可以先登记问题和验收条件，再调用 Godot 各跑一遍。也可以回顾已有的两批试玩。**所有差值都按 B 减 A 计算**，A 是原版，B 是改动版。

## 跑一次有取舍的实验

在 Signal Relay 里，船要穿过六道门。提前标出安全通道能帮多少人通关？如果设计师希望每局平均最多多操作一次，这个目标还能满足吗？

先把下面的内容保存为 `relay-goals.json`。这三个目标用来演示如何处理取舍。换游戏时应按实际设计修改。

```json
{
  "name": "提前显示信标能帮助玩家通关吗？",
  "primary": {"metric": "success", "min": 3},
  "guards": [
    {"metric": "success", "ability": "learn", "min": -3},
    {"metric": "decisions", "max": 1}
  ]
}
```

在仓库根目录运行。选择一个尚未使用的输出目录，实验不会修改原游戏。

```sh
python3 lab.py intervention --project fixtures/relay \
  --config-a config/relay-a.json --config-b config/relay-b.json \
  --preset check --design relay-goals.json --out comparisons/beacons --plan-only

python3 lab.py intervention --out comparisons/beacons --workers 3
python3 lab.py intervention --out comparisons/beacons --verify
```

第一步写入计划，检查两个版本只改变了 `scenario_options.warning`。第二步启动原生试玩，中断后可以用同一条命令继续。第三步重新读取两侧原始记录并核对结果，无需再次启动游戏。省略第一步的 `--plan-only` 就会在登记后直接试玩。

这次复现实验共有 288 名模拟玩家，每人各玩两个版本 5 局。12 个独立种子块产生 1,440 对记录。

| 目标 | A 隐藏信标 | B 显示信标 | B 减 A | 95% 模拟区间 | 判断 |
|---|---:|---:|---:|---:|---|
| 总通关率至少提高 3 个百分点 | 2.50% | 88.75% | +86.25 个百分点 | +82.08 至 +90.42 | 达标 |
| 入门组通关率下降不超过 3 个百分点 | 3.33% | 61.67% | +58.33 个百分点 | +45.00 至 +71.67 | 达标 |
| 每局平均增加的操作不超过 1 次 | 4.34 | 5.98 | +1.63 次 | +1.42 至 +1.85 | 偏离目标 |

只有 B 通关的有 1,242 对，两边结局相同的有 198 对，只有 A 通关的有 0 对。玩家更常活到最后一道门，也就有更多机会操作。**这批记录同时支持通关率上升和操作次数增加，无法说明玩家觉得拖沓。** 按预先定下的限制，程序会暂缓推荐 B。接下来可以单独测试缩短每道门的等待时间，或请玩家判断多出来的操作有没有价值。

## 读报告与复盘

- `INTERVENTION.md` 列出验收条件、每项的两个版本、差值、区间、反向样本和回放命令。
- `paired.csv` 保留每个预定配对、双方结局、缺失原因和首次分歧。只有发生可观察差异时才能确认两侧记录有别。菜单变化、输入变化和结算变化分开记录。
- `planning.csv` 保留可用的前瞻对照。缺少能力或条件时，该项会显示证据不足。
- `plan.json` 与 `summary.json` 供脚本和外部 Agent 读取。`card.status` 在命令的 JSON 输出里给出判定，`card.blocked` 表示至少一项限制明确未通过。`ok` 仅表示命令是否成功执行。

可以把实验快照挂到其中任意一侧的设计诊断。原生模式的两个目录分别是输出目录里的 `a` 和 `b`。

```sh
python3 lab.py health --experiment comparisons/beacons/b --intervention comparisons/beacons
```

挂接时检查结果文件的摘要和原实验登记信息。要重新从原始日志核验，请先执行 `intervention --out comparisons/beacons --verify`。多次指定 `--intervention` 可以一次挂接多份实验。每次指定都会替换先前列表。报告和日志包含本机路径或试玩细节，请留在本机。

## 换成自己的游戏

两份配置必须为同一个原生游戏、同一适配器和同一场景明确设置同一个选项，取值不同。选项应为 `scenario_options` 下面的单个数值、字符串或布尔值。确认原生规则真的读取这个开关。把一项机制拆成多个独立开关时，每次只动其中一个。没有开关时需要先在受信任的适配器和隔离的测试版本里接好。不要用脚本伪造结算。

已有两批实验时可以直接传入实验 ID 或目录。这是回顾性分析，目标不具备试玩前登记的效力。

```sh
python3 lab.py intervention --a EXP_A --b EXP_B --design goals.json --out comparisons/check-one
```

身份、模拟策略、随机流、预算、测量定义和首局状态必须匹配。只改源码版本的批次需要在设计文件里用 `source_change` 写明版本差异。此时程序只给描述性结果，不能把变化归因于某个机制。同时改变源码和配置开关的实验会被拒绝。

### 设计文件

`primary` 是一个主要目标，`guards` 是不能牺牲的其他结果。每条目标至少定义一个包含边界的 `min` 或 `max`，可用 `ability` 和 `taste` 指定已登记的人群。无设计文件时，示例目标是通关率至少提高 3 个百分点。如果有入门玩家，还要求其通关率下降不超过 3 个百分点。

| metric | 变化量与单位 |
|---|---|
| `success` | 自然结束的通关率变化，百分点。没有胜负的结局不算失败 |
| `progress` | 适配器提供的归一化进度变化，百分点 |
| `decisions` | 每局输入次数变化，包括非战斗操作 |
| `choices` | 合并相同后果后，每次决策的有效选项数变化，单位为种 |
| `agency` | 有多个近似选择的决策占比变化，百分点 |
| `loss` | 每局操作累计损失的变化，单位为点。须确认游戏的损失字段含义 |
| `unwarned` | 遭受攻击且预警不足的操作占比变化，百分点 |
| `planning` | 相同观察预算下，有前瞻与无前瞻的胜率差在两版之间变了多少，百分点 |

`scope` 默认为 `trajectory`，比较整个试玩过程。首局之后，开局记忆和存档可能已因上一局结果而不同。报告单列首局结果、发生分化的配对数量。若问题只关心同一起点，把 `scope` 设为 `first`，只用首局判断。

`choices` 与 `agency` 需要双方有完整选项、参考收益和后果标识。隐藏信标后，模拟玩家不知道各个选项的收益，这两项在上例中没有可比数据。

前瞻实验适用于 `trajectory`。在原生模式首次登记时加 `--planning`，系统会在两边分别用保留各自记忆的有前瞻和无前瞻策略跑陌生地图。已有实验会匹配同一局次、同一组身份的 `controls` 前瞻对照，优先覆盖人数最多、局次靠后的组合。先在每个版本内算两种策略的差，再按身份算 B 减 A。若任一版从未实际调用前瞻，结果保留为空。即使差值较大，也可能与游戏难度和此前积累的记忆有关。

### 判定条件

每项指标只使用两侧都能测到的配对，保留平局。先按身份平均，再对能力与偏好组合等权。重采样 1,200 次，每次整块保留共享地图的玩家和完整局次。区间描述模拟抽样波动。分组比较用于发现值得复测的现象。

至少需要 30 对观测、6 个独立种子块及可估计的区间。试玩配置的种子块要求更高时以该要求为准。胜率与前瞻增益还要求至少 10 对出现差异。缺失目标所需的配对或样本不足时不作通过判断。估计值和整个区间都在目标内才达标，完全偏出才判为偏离，跨界时需复测。只要一项限制明确未通过，就不能用主要目标的改善抵消。

### 固定开局进度，单独看前瞻

如果开关会让两边的存档或学到的经验很快分化，可以在首次登记时用 `--fresh-planning`。它和 `--planning` 二选一。两边都从**首局开局存档、空白记忆、同一张没有玩过的地图**开始。每名模拟玩家额外运行四局，分别是 A 有前瞻、A 无前瞻、B 有前瞻、B 无前瞻。四条记录都有效才纳入，双方初始状态、存档、记忆或随机种子不匹配时停止。只给了前瞻预算却没有调用原生推演时，前瞻结果留空。

把 `primary` 改成 `{"metric":"planning","min":2}`，表示希望开启规则后，前瞻带来的净胜率提升再增加至少 2 个百分点。报告也列出 A、B 各自的前瞻收益。两版的胜率若相差很大，结果仍可能受胜率上限或下限影响。固定开局不能保证两版后续难度完全相同。

主实验比较的是两版的实际轨迹。额外四局比较的是同一起点上规划是否更有用。不要把两个问题的分母混在一起。只想检查程序能否拒绝没有推演的游戏，可以对 Signal Relay 使用这个选项。

## English

The example near the top registers a real rule change before running either side. `--plan-only` saves the design. Run again with `--out` and a worker count to start or resume. Use `--verify` to reconstruct the result from the recorded runs. A switch must change a single explicit scalar value under `scenario_options`. The report shows B minus A, includes ties, and keeps the primary outcome separate from guardrails.

To compare lookahead, use `--planning` for each version’s accumulated history or `--fresh-planning` for an empty memory and the same starting save. The estimate is (B with lookahead − B without) − (A with lookahead − A without). The four conditions share a map and policy seed. Missing comparisons, or an adapter that never actually simulates a move, cannot establish a planning effect.
