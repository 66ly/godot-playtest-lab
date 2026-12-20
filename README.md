# Godot Playtest Lab

[English](README.en.md) · **简体中文**　│　[下载 ZIP](https://github.com/66ly/godot-playtest-lab/archive/refs/heads/main.zip) · [示例报告](demo/README.md) · [接入自己的游戏](docs/adapter.md) · [Agent 与 Skill](docs/agent.md)

让同一批模拟玩家反复试玩 **Godot 4** 游戏。比较一次设计改动，找到结果发生变化的那一局，再回到引擎里重放那一步。

**一个例子**　玩家总是错过信标，是没看见，还是来不及？在随仓库提供的三车道小游戏 Signal Relay 中，提前显示信标后，模拟达成率从 **2.50%** 升到 **88.75%**。但有提示的 612 次错过中，有 **270 次已经选对了车道**。[只延长反应时间](demo/README.md#延长窗口后)，达成率就升到了 **96.25%**。

[![配对报告。相同的飞船、闸门和 393 毫秒延迟下，隐藏提示的玩家右转受损，看到提示的玩家左转取得信标。](demo/preview.png)](demo/README.md)

**先看报告，无需安装。** [在 GitHub 阅读结果和反例](demo/README.md)，或[下载单文件 HTML](https://github.com/66ly/godot-playtest-lab/raw/refs/heads/main/demo/index.html) 后用浏览器打开。可切换中英文，逐门查看全部 1,440 对记录。若浏览器只显示源码，请保存为 `index.html` 或解压 ZIP 后双击 `demo/index.html`。

## 快速开始

运行模拟需要 **Python 3.9+**、**Godot 4 标准版**和支持 `resource`、`fcntl` 的 POSIX 环境。已在 macOS、Godot 4.7.1、Python 3.9 和 3.12 上验证。Python 只用标准库，无需 pip、API 密钥或在线服务。普通实验报告与 CLI 帮助目前以中文为主。

```sh
git clone https://github.com/66ly/godot-playtest-lab.git
cd godot-playtest-lab
python3 tools/demo.py --check
```

也可[下载源码 ZIP](https://github.com/66ly/godot-playtest-lab/archive/refs/heads/main.zip)，解压后进入包含 `lab.py` 的目录。`--check` 只需 Python，会从演示记录重新计算达成率和区间。

从 [Godot 官网](https://godotengine.org/download/) 下载安装引擎。工具依次查找 `--godot`、环境变量 `GODOT`、PATH 中的 `godot4` 或 `godot`，以及 macOS 的默认应用路径。若找不到，请把 `GODOT` 设为可执行文件的绝对路径。

```sh
python3 lab.py doctor --project fixtures/relay --steps 6
python3 lab.py play --project fixtures/relay --preset smoke \
  --id relay-smoke --workers 2 --controls memory --deep
```

用浏览器打开本地文件 `experiments/relay-smoke/report/index.html`。在 macOS 上可运行 `open experiments/relay-smoke/report/index.html`。`smoke` 先跑 24 个身份各 2 局，再单独跑 192 局记忆对照。它用于检查接入和回放，样本不足以判断设计优劣。

- **中断后继续**　运行 `python3 lab.py finish --experiment relay-smoke --workers 2`。改变配置或代码后，请用新 ID。
- **重做上图的 A/B 实验**　运行 `python3 tools/demo.py`，打开 `outputs/relay/index.html`。再次运行会复核已有批次，`matches_bundled_data` 表示结果是否与仓库样本一致。
- **亲自试玩**　在 Godot 项目管理器里导入 `fixtures/relay/project.godot`。用 ← ↑ → 选择左、中、右车道，6 道门内收集 5 个信标，结束后用空格重开。手动版每门 80 帧，配对实验每门 42 帧。

## 报告里有什么

| 你想知道 | 在哪里查 |
| --- | --- |
| 哪类玩家卡住了，哪一局开始好转？ | `report/index.html` 按能力、偏好和局序筛选。[查看普通报告截图](demo/lab.png) |
| 当时能看到什么，选了什么，发生了什么？ | `report/players/<ID>.html` 逐步查看观察、候选、实际输入、原生事件和记忆更新。 |
| 换一个动作能不能挽回？ | `branch` 固定前缀，换一次合法动作，再配对运行后续。 |
| 经验能带到陌生关卡吗？ | `controls`、`pairs`、`replicate` 比较相同起点下保留和清空记忆的表现。 |
| 如何交给同事或外部 Agent 分析？ | `report/SUMMARY.md`、`analysis/overview.json`、`analysis/episodes.csv` 和 `brief --json`。 |

例如，在同一份 `relay-smoke` 中找到第二扇门的碰撞，随后从本地规则快照重放两次。

```sh
python3 lab.py events --experiment relay-smoke --player usual-arcade-001 \
  --epoch 1 --turn 2 --event gate --json
python3 lab.py replay --run relay-smoke__usual-arcade-001__0001 \
  --decision 2 --project @frozen --repredict --repeat 2 --json
```

## 接入自己的游戏

```sh
GAME="/absolute/path/to/YourGame"
python3 lab.py inspect --project "$GAME" --brief --json
python3 lab.py scaffold --project "$GAME" --name river
```

**首次接入需要编写小型适配器。** 未识别的项目会停在静态检查，`play` 返回 `inspect_only`，不会拿示例数据替代你的游戏。`scaffold` 在 `drafts/river/` 生成草稿。参照 [Signal Relay 的实现](adapters/relay/pt_adapter.gd)，将开局、观察、合法动作、结算接到原游戏规则上，再按[接入指南](docs/adapter.md)审查并用 `doctor` 检查。

自动运行面向已审查的 Godot 4 GDScript。依赖 Autoload、C#、原生扩展或外部服务的游戏可能需要独立的离线入口。只运行你信任的代码。临时工作目录和独立存档目录不能代替操作系统沙箱。

## 模型与实现

1. [Godot 驱动](playtest/driver.gd) 在独立无窗口进程中运行适配器选定的原生场景和规则。游戏负责物理、事件和胜负。
2. [Python 模拟玩家](playtest/policy.py) 在可见候选中分配注意力，按收益、偏好、风险、记忆和有限规划采样，再模拟延迟和误操作。可用 [JSON](config/default.json) 调整参数。
3. [实验与统计](playtest/stats.py) 把能力和偏好交叉成 24 组。每个身份保留完整经历，版本比较共享内容和策略随机流。区间按种子块整体重采样。
4. [本地报告](playtest/report.py) 用 HTML、CSS 和 JavaScript 展示证据。每条记录都可追溯到身份、局序与输入。外部 Agent 可用 JSON 接口读证据、找反例并撰写解释。

| 预设 | 每组身份 × 每人局数 | 主实验局数 | 适用场景 |
| --- | ---: | ---: | --- |
| `smoke` | 1 × 2 | 48 | 检查适配、记录和重放 |
| `pilot` | 3 × 5 | 360 | 探索候选问题 |
| `full` | 20 × 25 | 12,000 | 预先确定问题后的分组比较 |

表中为默认全组、固定重玩的计划数。对照另计。模拟能暴露设计风险，**乐趣、可读性和留存需要真人验证**。[模型与公式](docs/model.md) · [指标字典](docs/metrics.tsv) · [六篇研究与局限](docs/research.md) · [真人反馈](docs/feedback.md)

## 把它当作 Skill 使用

[`skills/godot-playtest-lab`](skills/godot-playtest-lab/SKILL.md) 提供 Agent 指令和脚本入口。可将整个目录链接到支持本地 Skill 的宿主。例如在仓库根目录，以下命令只在目标不存在时创建 Codex 链接。

```sh
mkdir -p "$HOME/.codex/skills"
target="$HOME/.codex/skills/godot-playtest-lab"
if [ ! -e "$target" ] && [ ! -L "$target" ]; then
  ln -s "$PWD/skills/godot-playtest-lab" "$target"
fi
python3 skills/godot-playtest-lab/scripts/lab.py --root
```

> 用 $godot-playtest-lab 试玩这个目录里的 Godot 游戏，比较新手和熟练玩家的失败原因。给我能重放的例子、反例和下一轮实验建议。

其他 Agent 可直接调用 `python3 /path/to/lab.py play --project . --preset smoke --json`。[调用范例、返回值与错误处理](docs/agent.md)

## 开发与数据

从仓库根目录运行 `python3 -m unittest discover -s tests -v`。测试使用随附的示例项目和合成反馈。更多命令见 [CLI 速查与排错](docs/cli.md)。

`archives/` 可能包含游戏源码，`experiments/`、`comparisons/`、`drafts/` 和 `feedback/` 可能包含本机路径、行为记录或反馈。它们和新建的本地适配器默认被 Git 忽略。向外分享前请检查文件内容和暂存区。
