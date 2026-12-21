# Godot Playtest Lab

[English](README.en.md) · 简体中文　|　[下载 ZIP](https://github.com/66ly/godot-playtest-lab/archive/refs/heads/main.zip) · [示例报告](demo/README.md) · [体验评分示例](demo/experience.md) · [接入自己的游戏](docs/adapter.md) · [给 AI 助手用](docs/agent.md)

用 Godot Playtest Lab，你可以让同一批模拟玩家在改版前后各玩一遍你的 Godot 4 游戏。某一关上次没过，这次过了？对照两次回放，就能看到玩家从哪一步开始做出了不同的选择。

仓库里有个小游戏叫 Signal Relay。玩家要在三条航道间切换，穿过六道门，收集至少五个信标。我们想知道，飞船老是错过信标，究竟是因为玩家不知道该往哪走，还是知道了也赶不上？

我们试着提前标出信标和障碍物在哪条航道，模拟通关率从 2.50% 升到了 88.75%。再看回放，剩下的 612 次失误里，**有 270 次方向明明按对了，飞船却没来得及变道**。于是我们保留了提示，[给每道门多留了 0.2 秒](demo/README.md#延长窗口后)。这次的模拟通关率是 96.25%。

[![同一扇门前，两次输入都用了 393 毫秒。没看到提示的飞船向右撞上障碍，看到提示的飞船向左拿到了信标。](demo/preview.png)](demo/README.md)

可以直接[在 GitHub 看这次实验](demo/README.md)，也可以[下载交互报告](https://github.com/66ly/godot-playtest-lab/raw/refs/heads/main/demo/index.html)，在浏览器里逐步对照全部 1,440 对记录。报告支持中英文，离线就能看。若点开链接看到的是源码，把它另存为 `index.html`，或解压仓库 ZIP 后双击 `demo/index.html`。

## 跑一次示例

先把仓库下载到本地。最后一条命令只用 Python 就能从报告里的原始记录重新算出通关率和统计区间。

```sh
git clone https://github.com/66ly/godot-playtest-lab.git
cd godot-playtest-lab
python3 tools/demo.py --check
```

如果你[下载了 ZIP](https://github.com/66ly/godot-playtest-lab/archive/refs/heads/main.zip)，解压后进入有 `lab.py` 的目录，再运行带 `--check` 的那条命令。

要实际运行游戏，请安装 [Godot 4 标准版](https://godotengine.org/download/) 和 Python 3.9 或更高版本。系统需要兼容 POSIX，并提供 Python 的 `resource` 和 `fcntl` 模块。我们在 macOS 上用 Godot 4.7.1 分别搭配 Python 3.9 和 3.12 测过。无需另外装 Python 包，也不用申请 API 密钥或连接在线服务。常规报告和命令行帮助目前以中文为主。

如果工具找不到引擎，把环境变量 `GODOT` 设为可执行文件的绝对路径。查找时，命令行的 `--godot` 优先，其次是 `GODOT`，然后是 PATH 里的 `godot4`、`godot`，最后是 macOS 的默认安装位置。

```sh
python3 lab.py doctor --project fixtures/relay --steps 6
python3 lab.py play --project fixtures/relay --preset smoke \
  --id relay-smoke --workers 2 --controls memory --deep
```

跑完后，用浏览器打开 `experiments/relay-smoke/report/index.html`。在 macOS 上也可以执行 `open experiments/relay-smoke/report/index.html`。

上面的 `smoke` 测试会让 24 名模拟玩家各玩两局，另跑 192 局来比较保留和清空记忆后的表现。这一小批数据适合检查游戏能否正常运行、操作能否记录和回放。要判断改动有没有用，还得多试几批不同的关卡。

- 中途停了，可以用 `python3 lab.py finish --experiment relay-smoke --workers 2` 接着跑。改过代码或配置后，另起一个实验 ID。
- 想复现开头那次对比，运行 `python3 tools/demo.py`，再打开 `outputs/relay/index.html`。重复运行会核对已有结果。返回的 `matches_bundled_data` 会告诉你结果是否和随仓库发布的那份完全一致。
- 想自己玩，在 Godot 里导入 `fixtures/relay/project.godot`。按 ←、↑、→ 分别选左、中、右道，结束后按空格重开。手动玩时每道门有 80 个物理帧，开头的对比实验用的是 42 帧。

## 怎么读报告

在报告首页点「体验」，先看八项分数和最值得改的地方。点「分组、个人得分和算法」，可以按水平和玩法偏好比较，也可以选一个玩家，沿着回放看他是怎么输的。

比如在[这份 360 局的报告](demo/experience.md)里，模拟玩家有 95% 的局能连续过两道门。可一共输了 66 局，光入门组就输了 60 局。两道门之间的顺手程度和整局难度，要分开看。[每项分数怎么算？](docs/experience.md)

| 你想查什么 | 从哪里看 |
| --- | --- |
| 重玩时还有新发现吗？多想一步对谁帮助最大？ | 打开 `report/experience.html`，看分段趋势和不同水平的对照。点维度名称能查到分母和回放。 |
| 谁卡住了？多玩几局有没有好转？ | 在 `report/index.html` 按玩家水平、偏好或局次筛选。[看一张报告截图](demo/lab.png) |
| 玩家当时看见了什么？还有哪些选项？ | 打开 `report/players/<ID>.html`，逐步看备选动作、实际输入、游戏判定和记忆变化。 |
| 换个操作能救回来吗？ | 用 `branch` 重放到那一步，换一个当时能选的动作，再让两种走法各自跑到最后。 |
| 换张新地图，之前的经验还管用吗？ | 用 `controls`、`pairs` 和 `replicate` 让玩家从相同的起点出发，对比保留和清空记忆的结果。 |
| 想把数据交给同事或 AI 助手分析呢？ | 摘要在 `report/SUMMARY.md`，汇总和逐局数据在 `analysis/overview.json` 和 `analysis/episodes.csv`。脚本也可以直接调用 `brief --json`。 |

拿刚才的 `relay-smoke` 试试。第一条命令查一名玩家首局经过第二道门时的记录。你能看到它选了右道，拿到了信标。第二条命令用实验时保存的游戏规则把这一步重放两次。

```sh
python3 lab.py events --experiment relay-smoke --player usual-arcade-001 \
  --epoch 1 --turn 2 --event gate --json
python3 lab.py replay --run relay-smoke__usual-arcade-001__0001 \
  --decision 2 --project @frozen --repredict --repeat 2 --json
```

## 接入自己的游戏

工具需要知道你的游戏怎么开局、玩家能看到什么、哪些操作有效，以及游戏怎样判定结果。每款新游戏都要写一个小适配器。先把下面的路径换成你的项目目录。

```sh
GAME="/absolute/path/to/YourGame"
python3 lab.py inspect --project "$GAME" --brief --json
python3 lab.py scaffold --project "$GAME" --name river
```

`scaffold` 会在 `drafts/river/` 里生成草稿。对照 [Signal Relay 的适配器](adapters/relay/pt_adapter.gd)，接上游戏里已有的逻辑，再按[接入指南](docs/adapter.md)检查代码，用 `doctor` 试跑。找不到匹配的适配器时，`play` 只做静态检查，返回 `inspect_only`，不会启动游戏或用示例数据填充报告。

目前可以自动试玩通过接入检查的 Godot 4 GDScript 项目。如果游戏依赖 Autoload、C#、原生扩展或外部服务，可能需要单独准备一个离线入口。请只运行可信代码。工具把工作文件和存档放在独立的临时目录里，这种隔离不具备操作系统沙箱的保护能力。

## 模拟玩家怎么做决定

[Godot 驱动](playtest/driver.gd) 在后台运行适配器选定的场景。碰撞怎么算、事件何时触发、一局是赢是输，都由游戏自己的代码决定。

[模拟玩家](playtest/policy.py) 只会注意到一部分可见选项。它会权衡眼前的收益和风险，参考自己的偏好和之前几局的经验。如果游戏允许预览后果，它还可以往后多想几步。即使想好了要怎么走，也有可能反应太慢，或者按错键。这些参数都可以在 [JSON 配置](config/default.json) 里调整。

默认配置按 4 档水平和 6 种偏好把玩家分成 24 组。同一个玩家会带着自己的经历进入下一局。比较两个版本时，两边用同一批关卡种子，模拟决策也共用一组随机数。估算结果有多稳定时，[统计程序](playtest/stats.py) 会把用过同一组种子的玩家及其全部对局放在一起，整组抽样。

| 预设 | 每组人数 × 每人局数 | 主实验局数 | 什么时候用 |
| --- | ---: | ---: | --- |
| `smoke` | 1 × 2 | 48 | 第一次接入，检查记录和回放 |
| `pilot` | 3 × 5 | 360 | 先找出值得细看的问题 |
| `full` | 20 × 25 | 12,000 | 已经确定要比较哪些玩家、验证什么改动 |

这些局数按 24 组都参加、每人玩满指定局数计算，对照实验另计。[离线报告](playtest/report.py) 用 HTML、CSS 和 JavaScript 把每条结果连回当时的玩家、局次和操作。AI 助手可以通过 JSON 接口查记录、找反例，再解释为什么会出现这样的结果。

报告里的偏好是模拟开始前设定的。玩家选择了哪条路，可以回放核实。至于提示好不好懂、玩起来有没有趣、明天还想不想玩，要请真人试玩才能知道。

[模型与公式](docs/model.md) · [指标字典](docs/metrics.tsv) · [六篇相关研究](docs/research.md) · [怎么收集真人反馈](docs/feedback.md)

## 让 AI 助手来试玩

[`skills/godot-playtest-lab`](skills/godot-playtest-lab/SKILL.md) 包含给 AI 助手的操作说明和脚本入口。支持本地 Skill 的工具可以直接链接这个目录。用 Codex 的话，在仓库根目录执行下面的命令。目标位置已有安装时会保留原样。

```sh
mkdir -p "$HOME/.codex/skills"
target="$HOME/.codex/skills/godot-playtest-lab"
if [ ! -e "$target" ] && [ ! -L "$target" ]; then
  ln -s "$PWD/skills/godot-playtest-lab" "$target"
fi
python3 skills/godot-playtest-lab/scripts/lab.py --root
```

接下来可以这样问 Codex。

> 用 $godot-playtest-lab 试玩这个目录里的 Godot 游戏，比较新手和熟练玩家的失败原因。给我能重放的例子、反例和下一轮实验建议。

其他 AI 助手也可以直接运行 `python3 /path/to/lab.py play --project . --preset smoke --json`。具体见[调用示例和错误处理](docs/agent.md)。

## 测试与本地数据

在仓库根目录运行 `python3 -m unittest discover -s tests -v`，就能用随附的小游戏和合成反馈跑测试。其他命令见 [CLI 速查与排错](docs/cli.md)。

分享文件前请检查 Git 暂存区。`archives/` 里可能有游戏源码，`experiments/`、`comparisons/`、`drafts/` 和 `feedback/` 里可能有本机路径、操作记录或参与者的反馈。Git 默认会忽略这些目录和你新增的本地适配器。
