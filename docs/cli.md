# CLI 速查与排错

[首页](../README.md) · [示例实验](../demo/README.md) · [适配器](adapter.md) · [Agent 调用](agent.md) · [模型](model.md)

在实验室根目录运行 `python3 lab.py --help` 或 `python3 lab.py <命令> --help`。本页用实时小游戏 Signal Relay 演示，实验名为 `relay-smoke`。也可在游戏目录使用实验室脚本的绝对路径。相对项目路径以调用方当前目录为准，默认实验目录在实验室下。

## 开始与恢复

```sh
python3 lab.py inspect --project fixtures/relay --brief --json
python3 lab.py doctor --project fixtures/relay --steps 6
python3 lab.py catalog --project fixtures/relay --exact
python3 lab.py play --project fixtures/relay --preset smoke --id relay-smoke --workers 2 --controls memory --deep
python3 lab.py status --experiment relay-smoke
python3 lab.py brief --experiment relay-smoke --json
```

| 命令 | 会做什么 | 中断后 |
| --- | --- | --- |
| `play` | 检查、保存本地规则副本、登记主实验、运行选定对照、生成报告并核对 | `finish --experiment relay-smoke --workers 2` |
| `run` | 单独登记和执行主实验，可筛选模拟身份和指定种子文件 | `resume --experiment ID --workers 2` |
| `report` | 从现有轨迹重新构建报告 | `report --experiment ID` |
| `audit` | 核对计划、身份、分母和文件。`--deep` 进一步核对事件和网页数据 | `audit --experiment ID --deep` |

`play` 的 `--controls` 可选 `none`、`memory`、`core`（默认）或 `all`。`core` 包含记忆、规划和基线。只有适配器提供了可信的后续预览，才有条件解释规划收益。固定时钟或玩家反应延迟可能消耗了额外操作时间，比较时要注明时间单位。

实验 ID 对应一个确定的设计。改变游戏、策略、配置或对照计划时要换 ID。相同设计中断可续跑，已完整保存的局会复用。`--out` 可指向游戏目录外的新路径。使用自定义位置后，后续命令传 `--experiment "/path/to/experiment"`。自定义输出目录需自行管理 Git 忽略规则。

## 设计健康诊断

- `play --targets FILE` 和 `run --targets FILE` 在试玩之前登记目标。
- `health --experiment ID` 从现有报告提取判断，缺少或过期时重建。`--verify` 只核对。`--full` 返回全部读数，`--catalog` 查看指标编号和单位。
- `health --experiment ID --targets FILE` 重新判定，`--defaults` 恢复原目标。两者都不再启动游戏。
- `health-check` 跑已知结果的合成样例。详见[诊断手册](health.md)。
- `intervention --out DIR` 运行已登记的机制实验。登记、复核与挂接见[实验流程](health-experiment.md)。

## 同类基准和真人体验预测

`reference` 从完成深度核对的实验导出匿名内容汇总。`validate` 可以用 `--peers` 比较同类游戏，用 `--feedback` 和 `--stimuli` 单独检验问卷预测，或用 `--clear` 清除验证结果。输入与样本要求见[操作说明](validation-guide.md)。

## 看模拟行为和改动建议

用 `python3 lab.py report --experiment relay-smoke --all` 从原始记录生成八项体验诊断。新实验运行 `play` 时自动生成。打开 `report/experience.html`，或者读 `brief --experiment relay-smoke --json` 的 `experience` 字段。详见[指标说明](experience.md)和[公开示例](../demo/experience.md)。

## 从总体找到一步

```sh
python3 lab.py query --experiment relay-smoke --player usual-arcade-001 --epoch 1 --limit 2
python3 lab.py events --experiment relay-smoke --player usual-arcade-001 \
  --epoch 1 --turn 2 --event gate --json
python3 lab.py evidence --run relay-smoke__usual-arcade-001__0001 --decision 2 --all
python3 lab.py replay --run relay-smoke__usual-arcade-001__0001 \
  --decision 2 --project @frozen --repredict --repeat 2
```

- `--turn` 是游戏提供的回合或操作窗口，`--decision` 是整局决策序号。一次输入可以触发多个事件。`--limit` 只限制示例条数。
- `events` 结果里的 `observed_episodes` 是满足场景、回合和动作条件的局数。`matched_events` 是在这些局中符合事件筛选的事件数。零次命中时先看有没有观察机会。
- `evidence` 只读日志。`replay` 重新启动 Godot 并执行前缀，`--repredict` 还会重算策略。`@frozen` 读取本机的规则快照，仍需要匹配的引擎和实验室实现。

## 单步干预及跨局对照

```sh
python3 lab.py branch --run relay-smoke__usual-arcade-001__0001 \
  --decision 2 --criterion different --repeat 3 --project @frozen
python3 lab.py pairs --experiment relay-smoke --name agent-memory \
  --contrast transfer --player usual-arcade-001 --json
```

第一个命令换一次合法动作，再运行配对延续。应同时报告改善、恶化和没有改变的次数。第二个命令定位在同一起点保留或清空策略记忆后出现的首个差异。对照的步骤编号从对照起点重新计算。

在未见内容上重复测试时，先登记计划再运行。新流程与主实验保存在不同子目录，不会把复测经历写回主实验。

```sh
python3 lab.py replicate --experiment relay-smoke --suite both --rounds 2 --name fresh --plan-only
python3 lab.py replicate --experiment relay-smoke --name fresh --workers 2
python3 lab.py replicate --experiment relay-smoke --name fresh --verify
```

## 自定义玩家与内容

[混合偏好](../config/custom.json) 配置增加 `hybrid`，按 2 比 1 混合策略与构筑权重。`duo` 每组两名身份，每人三局。[六个种子](../config/seeds-demo.json) 按复本、局序排列，跨能力共享。以下命令仅选择混合偏好，四档能力共 24 局。

```sh
python3 lab.py run --project fixtures/relay --preset duo \
  --config config/custom.json --seeds config/seeds-demo.json \
  --taste hybrid --id relay-hybrid --workers 2
```

想试验主动退出规则时，查看 [voluntary.json](../config/voluntary.json)。真正的自愿重开需要通过[独立反馈](feedback.md)验证。

## 版本对照

[示例脚本](../tools/demo.py) 的主流程等价于以下三个命令，另有专门为 Signal Relay 编写的离线演示导出和计数复核。已经生成这两批记录时，只需运行最后的 `compare`。

```sh
python3 lab.py play --project fixtures/relay --preset check --config config/relay-a.json \
  --id relay-hidden --workers 3 --controls none --deep
python3 lab.py play --project fixtures/relay --preset check --config config/relay-b.json \
  --id relay-visible --workers 3 --controls none --deep
python3 lab.py compare --a relay-hidden --b relay-visible --json
```

比较你自己的游戏版本时，让两个本地副本各用一个实验 ID。身份、种子序列、起点、单位、策略与预算需要匹配。一次只改变一个因素。`comparisons/<A>-vs-<B>/summary.json` 的差值按 B 减 A 计算。`excluded` 列出排除数，`post_start_different` 标出首局后记忆或存档发生分化的配对数。匿名评审文件含内部映射，请不要整目录分发。

## 常见问题

| 现象 | 处理方式 |
| --- | --- |
| `Godot executable missing` | 在 macOS 可执行 `export GODOT="/Applications/Godot.app/Contents/MacOS/Godot"`，再执行 `"$GODOT" --version`。其他路径同理。 |
| `inspect_only` 或 `blockers` | 先读静态检查和[接入指南](adapter.md)。缺少可信适配器时不会开始模拟。 |
| `budget_steps` | `doctor` 只重放有限前缀。主实验里则表示预算截断，不能当成正常输赢。 |
| 区间显示 N/A | 查看有效分母和独立种子块数。默认至少 6 个块，块间无可估方差也不显示区间。 |
| `source changed`、`worker code changed` 或 `manifest changed` | 使用匹配版本复核，或另开新 ID。保留旧实验的原始计划。 |
| 找不到 JSON 输出 | 检查退出码和 stderr。使用 `--json` 可将成功输出压为一行。`inspect_only` 也会产生可解析的 stdout。 |
| 浏览器只显示 HTML 源码 | 先保存文件或解压 ZIP，再从本地打开。常规报告依赖同目录中的 `assets/`、`data/` 和 `players/`，只有专门导出的示例可单独打开。 |
