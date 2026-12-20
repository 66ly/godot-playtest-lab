# 给另一个 Godot 项目接入试玩

每个项目只在实验室的 `adapters/<名称>` 下增加配置和原生适配器。已经验证的最小例子是 [Signal Relay 源码](../fixtures/relay/relay.gd)、[配置](../adapters/relay/adapter.json) 和 [完整适配器](../adapters/relay/pt_adapter.gd)。它使用 Godot 物理碰撞、连续移动与信号。

## 先从已跑通的例子入手

在实验室根目录执行。`doctor` 对比同进程第二次开局和全新进程，总共跑三次相同输入预算的策略。相同不等于信息边界已验证。`budget_steps` 在 `doctor` 检查中表示到达约定前缀，在实际实验中是截断。

```sh
python3 lab.py inspect --project fixtures/relay --brief
python3 lab.py doctor --project fixtures/relay --seed 7611 --steps 12
python3 lab.py play --project fixtures/relay --preset smoke --controls memory --workers 1 --deep
```

## 接入流程

在自己的可信源码上运行下面两条命令。将 `GAME` 换成实际项目。`scaffold` 将检查结果、配置草稿、接口骨架、核对清单放入 `drafts/river`，尚未注册，不启动目标游戏。也可以用 `--out` 指定新的空路径。

```sh
GAME="/absolute/path/to/YourGame"
python3 lab.py inspect --project "$GAME" --brief
python3 lab.py scaffold --name river --project "$GAME"
```

1. 读项目规范、入口、测试、UI 预览、数据、存读档和异步信号。先确定一个真实循环的单位。Demo 终点与预算终点要分开。写下目标受众、进度单位、失败条件以及至少一项能推翻设计假设的观察。
2. 修改 `drafts/river/adapter.template.json`。只挑选原规则实际依赖的子目录或文件进入 `copy`。`project.godot` 自动加入。`suffixes` 控制目录内后缀。不要把存档、凭据、联网客户端、平台 SDK 和用户素材全集带入临时游戏。
3. 修改 `pt_adapter.gd`。能复用真实场景就直接实例化，能调用实际命令就传回原对象。不要移植一套近似物理或简化结算结果。不能提取纯规则时，等真实动画、碰撞、计时器和最终结算信号。无法无渲染运行的部分要记录未测，并另做窗口验证。
4. 复核后在 `adapters/river` 放入实现和命名为 `adapter.json` 的配置。额外的 GDScript 依赖以 `pt_` 开头。保持这个目录只含可信的本地适配器。已有实验依赖这些文件的哈希，改版后注册新批次。切勿在目标游戏目录增加测试入口或改导出设置。
5. 核对同种子确定性、重开无残留、不可见状态盲测、合法输入和真实屏幕。验证后用 smoke 检查全组合。失败时读 `inspect` 返回的 `blockers` 和局记录的 `error.pending`，解决接入问题再开始下一批。

```sh
python3 lab.py inspect --project "$GAME" --adapter river
python3 lab.py doctor --project "$GAME" --adapter river --steps 12
python3 lab.py play --project "$GAME" --adapter river --preset smoke --controls none --deep
```

### 配置约定

| 字段 | 语义 |
|---|---|
| `match` | 相对文件名到该文件必须包含的文本。条件全部成立才匹配。建议至少有项目名和唯一入口函数。多适配器命中时显式给 `--adapter`。 |
| `copy`、`suffixes` | 本地临时工程白名单。禁止越界路径与符号链接。引擎导入缓存不会从用户项目沿用。 |
| `default`、`scenarios` | 默认场景 ID 和支持的场景文字。`config.scenario_options` 作为 `scenario.options` 传给原生接口。 |
| `phases`、`primary` | 预计覆盖的交互阶段和目标偏好 ID。偏好应与实际玩法有关。 |
| `roles`、`fps` | 可轮换角色 ID 与物理时间窗的固定帧率。角色以身份号轮换，跨组相同。实时游戏先核对原项目物理 tick。这个值不能用于缩短事件时间。 |
| `supported`、`unsupported`、`instructions` | 明确受测的真实节点、未验证边界和实验约束。报告会展示。 |
| `audited` | 仅在读过全部相关路径、确认不会触发外部行为后记录特定脚本的文件指纹。不能仅为通过扫描而添加。内容变动需复查。 |
| `fragments` | 可选。从已拷贝的 GDScript 提取无外部副作用的原生声明，完整附加到同一工程内的已审查辅助脚本，例如复用 HUD 提示计算。 |
| `domain` | 可选。复用已有可信适配器的领域统计和展示模块。默认使用自己的目录。 |

自动运行面向 Godot 4 GDScript。现有检查遇到 Autoload、需要执行的 C#、原生扩展或未审核的外部行为会拒绝自动启动。对这类项目只做静态定位，另行准备经检查的本地离线入口。不要在原工程里关闭服务来省事。进程使用临时项目、私有 HOME 与隔离数据目录，启动握手会检查 `user://`。这些是项目级防护，**不提供操作系统级的恶意代码隔离或网络封锁**。只运行拥有权限且信任的本地代码。

### 运行时 API

`playtest/driver.gd` 是自动放入私有工程的 `SceneTree`。工作进程用标准输入输出交换单行 JSON，前缀为 `@@PT1 `。单条发往引擎的消息限约 1 MB。适配器继承 `RefCounted`，公开 `var tree` 供框架赋值。错误返回 `{"error":"具体原因"}`。命令 ID 和字典键用字符串，输入预算不含未来种子。

| 调用 | 返回值与检查 |
|---|---|
| `probe()` | 不改状态。说明时钟、前缀复现或快照能力。 |
| `reset(scenario, seed, profile)` | 从原入口开局，清掉上局节点、延时事件与闭包。`profile` 只有角色 `hero` 和本次可用进度 `carry`。返回 `hash`、`opening`、`stage_limit`、`role`、`progress` 等起点摘要，供核查。 |
| `observe(player_id)` | 必填 `scene`、`phase`、`stage`、`turn`。建议有 `title`、`limit`、`hp`、`cap`、`threat`、`can_plan`。用场景 + 阶段号标记一次任务，回合号按玩家实际决策窗口递进。只传可见线索、合法记忆和公开目标。 |
| `actions(observation)` | 返回当前可尝试的动作数组。用私有表保存 ID 对应的原引擎对象。不要提前筛掉玩家尚不知道会失败的选项。 |
| `plan(ids, width)` | 公开预览或玩家可以推演的分布。返回动作 ID 到 `{value, tested, next, path}` 的表。无预览返回空字典并将 `can_plan` 置为假。禁止使用后验事件、未来掉落和随机状态。 |
| `step(id, budget)` | 交给真正的输入或指令接口。按 `budget.lag_ms` 与 `budget.step` 控制反应与步骤，必要时 `await` 真实信号。返回下表结算。无效输入返回 `input_error`。 |
| `diagnostics()` | 至少有 `state` 和 `origin`。可给出 `carry` 与 `progress` 供终局检查点继承，保持本地安全数据格式。对策略单向隔离。 |
| `snapshot()`、`restore(key)` | 能力可选。没有精确快照就返回带原因的错误。框架的正式反事实统一用相同起点、逐手核对前缀，在独立进程里替换一次输入。 |
| `dispose()` | 可选。释放旧世界，断开信号，停止待处理回调。再次 reset 也要清理。 |

### 候选和结算

每个动作需有唯一字符串 `id`、可读 `title`、`kind`、语义 `method`、后果等价类 `effect`、显著度 `sal`、感知基础收益 `base`、非负风险 `risk`、操作代价 `cost`、六维数值 `feat`。六维顺序是布局、协同、爆发、探索、积累、简明。它们用于**选择动作**，不直接用于评价玩家的体验。不要以按钮 ID 充当后果等价类。可换皮的物件沿用相同策略语义。

`kind=play` 代表主动核心操作，`tool` 与 `pass` 参与机会统计，`build` 标记构筑，其余为菜单等辅助决策。`item` 是可选语义标签。公开预览可提供 `hit`、`loss` 和按项目单位定义的 `reference`，评估器据此核对意外损失和竞争性选择。未知时省略，禁止用实际结算补回预览。连续控制可用有限时间窗的动作序列，明确离散化会遗漏哪些操作。

`step` 的 `status` 在进行中为 `""`，自然胜负为 `win` 或 `loss`，主动停止、Demo 结尾、开发中内容终点与固定窗口结尾分别为 `stop`、`demo_end`、`content_end`、`window_end`。返回 `progress` 时应在 0 到 1 之间，提前声明单位。单段另记 `stage_result`。正式预算截断、控制器卡住和进程退出由框架另分，不计为落败。

`events` 是按真实发生顺序排列的结算数组，每项至少保留类型及原始原因。框架给出父决策和 `D编号/E编号`，不会凭时间相邻伪造因果。按可观测范围返回 `before`、`after`、`impact`、`loss`、`targets`、`rules`、`game_ticks`、`forced`、`attack`、`warned` 和 `cause`。`loss` 为行动前减行动后，恢复允许负值。`attack` 是确实受到的伤害，`warned` 是预先可匹配的部分，两者都用伤害单位。可选指标缺测须在报告中说明。学习接口仅接收 `impact, status, stage_result, loss, rules` 与当时公开的动作，不能给它传诊断或未来状态。

### 交付前检查

- 保持可见状态、记忆和策略随机数相同，换掉影响未来但暂不可见的状态。比较所有选项、预览、最终动作和分布。随后确认隐藏变量确实会改变后面的结果。示例见 [可见性对照](../tools/bench.py)。
- 用一条真实正常界面操作核对开局、提交、伤害或进度。分别报告输入层、原生指令层与未测 UI。窗口验证不能只靠控制器返回值。
- 新增策略维度前先设计无差异反例。复制等价按钮不应让有效选择变多，换色不应增加新机制数量，固定路线不能伪造策略分化。
- 可选 `domain.py` 扩展离线统计，`display.py` 和 `viewer.js` 扩展本地回放，`postflight.py` 的 `run/after/brief` 扩展一键审计。插件是受信任的本地代码，由实验室维护，只从实验室安装目录载入。新项目不必写插件。
- 还没有适配器时，`play` 返回 `state=inspect_only` 和 `launched=false`。不得用夹具运行结果代替这个项目。`--json` 适合外部 Agent 解析。
