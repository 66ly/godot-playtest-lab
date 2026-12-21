# Godot Playtest Lab

[English](README.en.md) · [贪吃蛇报告](#贪吃蛇试玩报告) · [安装](#安装) · [使用](#使用)

Godot Playtest Lab 是给独立游戏开发者用的本地试玩工具。给你的 Godot 4 游戏接好[适配器](docs/adapter.md)，就能让 **72 名模拟玩家各玩 5 局**，看看谁卡在哪一步、重玩时试了什么新打法。也可以直接跑仓库自带的贪吃蛇。

比如，新手总在第一关输。该把提示提前一点，还是多给两秒？报告会按玩家分组列出失败率、常见败因，以及多想一步能多赢几局。你可以点开回放，看看当时有哪些选择，换一次操作试试，再决定下一版先改哪里。改完后，用同一批玩家和相同的关卡种子[比较两个版本](docs/cli.md#版本对照)。

你也可以先写下设计目标，比如“新手至少赢两成，高手还会遇到挑战”。每次试玩都会生成[设计健康诊断](docs/health.md)，把明确偏离、值得复测和缺少证据的地方分开列出来。

## 谁来玩，玩多少局

模拟玩家有**入门、普通、熟练、高手**四档。每档各有六种玩法偏好，共 24 组。

| 玩家偏好 | 更看重什么 | 玩家偏好 | 更看重什么 |
| --- | --- | --- | --- |
| 策略解谜 | 提前布局 | 叙事探索 | 尝试新路线 |
| 肉鸽构筑 | 组合与配合 | 经营收集 | 积累资源 |
| 动作街机 | 即时爆发 | 休闲消除 | 简单直接的操作 |

| [预设](config/default.json) | 模拟玩家 | 每人局数 | 主实验总局数 | 适合回答的问题 |
| --- | ---: | ---: | ---: | --- |
| `smoke` | 24 | 2 | 48 | 游戏能正常开局、结算和重放吗？ |
| `pilot` | 72 | 5 | 360 | 哪些玩家反复卡在同一处？ |
| `full` | 480 | 25 | 12,000 | 玩到第 20 局，还有人试出新打法吗？ |

表里是默认的主实验局数。每位玩家都带着自己的经验进入下一局。用于比较记忆、规划等因素的对照局另计。

## 它怎么试玩，报告能告诉你什么

每位模拟玩家只能看到游戏允许看到的信息。模型会漏看选项，也会按错键。它把眼前收益、偏好、风险、记忆和前瞻算进每个动作的价值，再用 [Softmax](docs/model.md) 决定选中各动作的概率。Godot 执行实际输入，按游戏规则结算。

报告把三类证据分开。

1. **模拟玩家做了什么。** 看每个人输在哪、有没有换过打法、可选的路线有几条。测规划收益时，让同一名玩家从同一个开局玩两遍，只切换前瞻。胜率差用全部配对来算，连两边都赢、两边都输的也算上。
2. **和同类游戏比，处在什么位置。** 你可以导入同一套规则下的测试记录。每项凑齐 10 款独立的同类游戏，才显示中位数、分位和样本数。没有可比数据时会说明缺什么。
3. **真人可能怎么评价。** 有本作的[匿名问卷](docs/feedback.md)后，可以分别预测乐趣、挑战、挫败和再玩意愿。用没参与训练的玩家和关卡检验模型。如果误差没有稳定低于“报训练均值”和“只看通关率”两个简单办法，报告就保留验证结果，暂不预测。

[八项行为指标与计算公式](docs/experience.md) · [怎样建立同类基准和验证问卷](docs/validation-guide.md) · [用公开推箱子数据复算](demo/puzzles.md)

## 贪吃蛇试玩报告

在这个[回合制贪吃蛇](fixtures/snake/snake.gd)里，玩家要在 7×7 的棋盘上用 36 步吃到 5 颗果子。下面是 `pilot` 的报告摘录和一段回放。主实验跑了 360 局，另跑了 936 局对照。

**撞墙 113 次，有 68 次原本选了安全方向。** 其中一名偏好策略解谜的普通玩家，在第 5 局第 29 步选了右转吃果子，实际按下的却是直行。如果按对了，这局能赢吗？

![左图是第 29 步，直行撞墙，右转能吃到第 4 颗果子。右图是改成右转后的棋盘，剩余 7 步，最短路线要走 9 步。](demo/snake.svg)

把前 28 步原样重放，只把第 29 步换成右转。第 4 颗果子吃到了，但蛇身挡住了往下的路。**只剩 7 步，最短路线却要走 9 步。** 让模型从这里接着玩了 6 次，每次都用完了步数。

**下一版先试什么？** 主实验里，203 局见到了最后一颗果子。其中至少 10 局，即使可以穿过蛇身也来不及了。可以只改最后一颗果子的生成位置，优先放在剩余步数内能到的格子。重跑后检查这种情况少了多少，再看各组的通关率。

### 报告里的八项体验诊断

每个百分比都有自己的分母。比如吃到两颗果子的局有 317 局，能判定前两个阶段结果的有 349 局。先算每人的比例再平均，得到 90.4%。两颗果子之间可以隔很多步。

| 体验问题 | 实际观测 | 结果 | 这批对局说明了什么 |
| --- | --- | ---: | --- |
| 成长感 | 保留记忆的胜率差 | +4.17 个百分点 | 换到陌生开局，72 对里只有 3 对胜负改变，方向还不确定。 |
| 爽感 | 至少吃到两颗果子 | 90.4% | 要求连续两步都吃到，只有 **16.7%**。这两个比例都无法判断玩家有多开心。 |
| 自主感 | 有多种近似选择的决策 | 78.0% | 把两种走法的收益差上限从 1.6 收紧到 0.8，占比降至 **39.7%**。 |
| 策略深度 | 开启前瞻的胜率差 | +11.11 个百分点 | 前瞻独赢 9 对，反向独赢 1 对，同胜或同败 62 对。 |
| 发现感 | 出现新互动的重玩 | 29.2% | 第 2 局有 45.8% 的人试出新互动，第 5 局还剩 19.4%。 |
| 挑战感 | 单局失败率 | 52.8% | 360 局输了 190 局。入门组输掉 84/90 局，高手组输掉 22/90 局。 |
| 挫败风险 | 同场景同因再败率 | 61.0% | 从每人第二次能查明原因的失败算起。重复撞墙最多，共 64 次。 |
| 重玩意愿 | 模型主动继续率 | 未观察 | 实验安排每人玩 5 局，没有提供自主退出的机会。 |

**多想一步究竟值多少？** 看全部 72 对，开前瞻赢了 56 局，关掉赢了 48 局。多赢 8 局，胜率差就是 `8 ÷ 72 = 11.11` 个百分点。这里只有 3 组独立地图种子，值得再测一次。

我们又让 480 名模拟玩家各玩了 25 局。另做前瞻对照，通关率提高了 **8.75 个百分点**。换一批陌生开局再测，仍提高了 **5.83 个百分点**。保留记忆的效果却一负一正，还不能断言玩得越多就越容易赢。

**同类排名和真人评价都还缺证据。** 目前没有 10 款用同一套规则测过的游戏。另一项 [7×7 贪吃蛇实验](https://eprints.gla.ac.uk/395865/2/395865.pdf#page=4)里，18 名真人给回合制玩法的乐趣均分是 5.67 / 7。两款游戏的目标不同，不能直接套用这个分数。

[查看第 29 步和 12,000 局的分组数据](demo/snake.md) · [另一个案例，提前提示能帮到新手吗](demo/README.md) · [下载 Signal Relay 双语离线回放](https://github.com/66ly/godot-playtest-lab/raw/refs/heads/main/demo/index.html)

### 下一版先改哪里

我们又用 12 组新地图测了 1,440 局。这次先定了 9 个目标。入门组只赢了 45 / 360 局，高手组却赢了 326 / 360 局。可以先试着只改前两颗果子的生成位置，看看能不能帮新手起步，同时保住后面的难度。

| 想验证的设计 | 实测 | 95% 模拟区间 | 结论 |
|---|---:|---:|---|
| 入门组失败率不超过 80% | 87.50% | 82.78% 至 92.23% | 偏离目标 |
| 前瞻能让胜率提高至少 5 个百分点 | +6.25 个百分点 | −2.43 至 +13.89 | 还得复测 |
| 第五局至少有 30% 的人用出过新互动 | 16.67% | 11.10% 至 23.61% | 偏离目标 |

[读完整的九项诊断](demo/health.md) · [下载可筛选的离线报告](https://github.com/66ly/godot-playtest-lab/raw/refs/heads/main/demo/health.html) · [查看示例目标](templates/snake-health.json)

## 安装

需要 Python 3.9+、[Godot 4 标准版](https://godotengine.org/download/) 和支持 Python `resource`、`fcntl` 模块的 POSIX 系统。已在 macOS 和 Godot 4.7.1 上验证。模拟在本机运行，无需额外的 Python 包或 API 密钥。

```sh
git clone https://github.com/66ly/godot-playtest-lab.git
cd godot-playtest-lab
```

也可以[下载 ZIP](https://github.com/66ly/godot-playtest-lab/archive/refs/heads/main.zip)，解压后进入 `lab.py` 所在目录。找不到引擎时，把环境变量 `GODOT` 设为 Godot 可执行文件的绝对路径。

## 使用

### 复现贪吃蛇报告

```sh
python3 lab.py doctor --project fixtures/snake --steps 12
python3 lab.py play --project fixtures/snake --preset pilot --workers 3 \
  --controls core --deep --id snake-pilot \
  --question '贪吃蛇里，转弯前多看一步能提高通关率吗？'
```

打开 `experiments/snake-pilot/report/index.html`。点「体验」看主要发现和建议，点「分组、个人记录和算法」查看各组差异。同目录的 `SUMMARY.md` 是文字摘要。要找上图那一局，在 `players/usual-strategy-002.html` 里选第 5 局。[重放这一步](demo/snake.md#重放第-29-步)

重复运行请换一个 `--id`，保留原报告。想亲自玩，用 Godot 打开 `fixtures/snake/project.godot`，方向键走一格，空格重开。

### 检查自己的设计目标

在报告首页点 **设计指标**，就能看到每项的实测值、95% 模拟区间、目标和判断。偏离目标的项目排在前面。你也可以在体验页点 **查看全部指标**，或在 `report/SUMMARY.md` 里直接读表。点指标名，会跳到 `report/health.html` 里对应的样本、算法和复测建议。

下面的命令复现贪吃蛇的第二次实验，共检查 9 项设计目标。

```sh
python3 lab.py play --project fixtures/snake --preset design \
  --config templates/snake-health-run.json --targets templates/snake-health.json \
  --controls core --deep --id snake-design --workers 3
python3 lab.py health --experiment snake-design --verify
python3 lab.py health-check
```

用 `health --experiment ID --catalog` 查指标。`health --experiment ID --targets review.json` 可以用旧记录检查新目标。报告会标明这是事后分析。想验证一项改动能否同时改善通关率和节奏，可以[登记一次单项机制对照](docs/health-experiment.md)。

### 接入自己的游戏

每款游戏需要一个适配器，告诉实验室如何开局、玩家能看到什么、怎样提交操作和判定胜负。先运行静态检查，生成适配器草稿。

```sh
GAME="/absolute/path/to/YourGame"
python3 lab.py inspect --project "$GAME" --brief
python3 lab.py scaffold --project "$GAME" --name river
```

参照[贪吃蛇适配器](adapters/snake/pt_adapter.gd)补全 `drafts/river/`，按[接入指南](docs/adapter.md)注册到 `adapters/river/`。未接入时，`play` 返回 `inspect_only`，不会启动游戏。注册后先跑 48 局检查接入。

```sh
python3 lab.py doctor --project "$GAME" --steps 12
python3 lab.py play --project "$GAME" --preset smoke --controls none
```

目前支持 Godot 4 GDScript。依赖 C#、Autoload、原生扩展或在线服务的项目可能需要单独的离线入口。请只运行可信项目。实验目录和快照可能包含游戏源码、本地路径与玩家记录，分享前请检查。

### 让 Codex 试玩

在仓库根目录运行以下命令。已有安装会保留，最后一行显示实际使用的实验室目录。

```sh
mkdir -p "$HOME/.codex/skills"
target="$HOME/.codex/skills/godot-playtest-lab"
if [ ! -e "$target" ] && [ ! -L "$target" ]; then
  ln -s "$PWD/skills/godot-playtest-lab" "$target"
fi
python3 "$target/scripts/lab.py" --root
```

> 用 $godot-playtest-lab 试玩这个目录里的游戏。新手和高手分别在哪里输？各找一段回放，建议下一版先改一处，并说明怎么验证。

其他助手可以运行 `python3 lab.py brief --experiment snake-pilot --json`，从 `experience.behavior`、`benchmark` 和 `predictions` 分别读取行为、同类位置和问卷预测。`experience.files` 给出本次报告的路径。

[命令与排错](docs/cli.md) · [Agent 接入](docs/agent.md) · [Skill](skills/godot-playtest-lab/SKILL.md) · [指标字典](docs/metrics.tsv) · [研究依据](docs/research.md)
