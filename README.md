# Godot Playtest Lab

[English](README.en.md) · [下载 ZIP](https://github.com/66ly/godot-playtest-lab/archive/refs/heads/main.zip) · [下载离线演示](https://github.com/66ly/godot-playtest-lab/raw/refs/heads/main/demo/index.html) · [体验评分示例](demo/experience.md) · [接入自己的游戏](docs/adapter.md)

让同一批模拟玩家试玩你的 Godot 4 游戏。[比较两个版本的通关率](docs/cli.md#版本对照)，再回放同一关，找出玩家从哪一步开始做了不同的选择。

**选对了方向，为什么还会输？** 在示例游戏 Signal Relay 里，玩家要在三条航道间切换，沿途收集信标。提前标出信标和障碍物的位置后，模拟通关率从 2.50% 升到了 88.75%。玩家仍有 612 次错过信标，其中 **270 次选对了航道，飞船却没赶上**。我们保留提示，把每道门的通行时间从 0.7 秒延长到 0.9 秒，通关率升到了 **96.25%**。[查看实验数据](demo/README.md)

[![同一扇门前，两次输入都用了 393 毫秒。没有提示时飞船向右撞上障碍，有提示时向左拿到信标。](demo/preview.png)](demo/README.md)

## 跑一次示例

只想看结果？解压 ZIP，双击 `demo/index.html`，就能离线查看 1,440 对回放。要复核数据，在仓库根目录运行 `python3 tools/demo.py --check`。这两步都不用安装 Godot。

要运行模拟，需要 Python 3.9+、[Godot 4 标准版](https://godotengine.org/download/) 和支持 `resource`、`fcntl` 的 POSIX 系统。已在 macOS 上用 Godot 4.7.1 测试。模拟在本机运行，无需安装 Python 第三方包或申请 API 密钥。

```sh
git clone https://github.com/66ly/godot-playtest-lab.git
cd godot-playtest-lab
python3 lab.py doctor --project fixtures/relay --steps 6
python3 lab.py play --project fixtures/relay --preset smoke \
  --id relay-smoke --workers 2 --controls memory --deep
```

如果下载了 ZIP，在 `lab.py` 所在目录运行最后两条命令。找不到引擎时，把环境变量 `GODOT` 设为可执行文件的绝对路径。

**打开 `experiments/relay-smoke/report/index.html`。** 这次试跑包括 48 局主实验和 192 局记忆对照，用来检查游戏和回放能否正常运行。想复现上面的通关率，按[提示实验的步骤](demo/README.md#复现)运行。

想亲自试试？用 Godot 打开 `fixtures/relay/project.godot`，按 ←、↑、→ 选左、中、右道，结束后按空格重开。

## 怎么读报告

在[另一批 360 局的试玩](demo/experience.md)里，有 95% 的局能连续过两道门。但要通关，得在六道门里拿到五个信标。按水平拆开看，66 局失败中有 60 局来自入门组。

| 想查什么 | 在实验目录里打开 |
| --- | --- |
| 哪些玩家卡住了？ | `report/index.html` 按水平、玩法偏好和局次筛选。[查看截图](demo/lab.png) |
| 重玩还有新发现吗？多想一步对谁有用？ | `report/experience.html` 对照八项指标。点维度名看[计算方法](docs/experience.md)、样本量和回放。 |
| 当时还能怎么走？ | `report/players/<ID>.html` 逐步查看可见选项、输入和后果。[查一次操作并重放](docs/cli.md#从总体找到一步) |
| 下一版先改什么？ | `report/SUMMARY.md` 列出主要发现、证据局限和建议验证的改动。 |

[模拟玩家](playtest/policy.py)根据可见信息、偏好和过往经验做决定，也会迟疑或按错键。[Godot](playtest/driver.gd) 运行游戏原有的逻辑，判定碰撞和胜负。默认有 4 档水平、6 种偏好，合计 24 组。每个版本使用相同的关卡种子，便于逐局对照。

| [预设](config/default.json) | 主实验局数 | 用途 |
| --- | ---: | --- |
| `smoke` | 48 | 检查接入和回放 |
| `pilot` | 360 | 找出值得追查的问题 |
| `full` | 12,000 | 按事先选定的问题比较各组 |

表中局数按全员玩满计算，对照另计。偏好由模型预设。玩家觉得好不好玩、愿不愿意再来一局，需要[真人试玩](docs/feedback.md)验证。

## 接入自己的游戏

每款游戏需要一个适配器，告诉实验室如何开局、玩家能看到什么、可以做什么。没有匹配的适配器时，`play` 会返回 `inspect_only`，只做静态检查。

```sh
GAME="/absolute/path/to/YourGame"
python3 lab.py inspect --project "$GAME" --brief --json
python3 lab.py scaffold --project "$GAME" --name river
```

参照[示例适配器](adapters/relay/pt_adapter.gd)补全 `drafts/river/` 里的草稿，再按[接入指南](docs/adapter.md)注册并试跑。目前支持 Godot 4 GDScript，依赖 C#、Autoload、原生扩展或在线服务的项目可能需要单独的离线入口。临时目录无法隔离游戏代码的系统权限，请只运行可信项目。

## 让 Codex 试玩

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

已有实验时，其他助手可运行 `python3 lab.py brief --experiment relay-smoke --json`，从 `experience` 读取分数、趋势、建议和文件路径。[Skill](skills/godot-playtest-lab/SKILL.md) · [Agent 调用指南](docs/agent.md)

## 测试与数据

用 `python3 -m unittest discover -s tests -v` 运行测试。分享前检查暂存区。`archives/` 可能包含游戏源码，实验、草稿和反馈目录也可能含有本机路径或个人记录。Git 默认忽略这些目录和新增的本地适配器。

[命令与排错](docs/cli.md) · [模型与公式](docs/model.md) · [指标字典](docs/metrics.tsv) · [研究依据](docs/research.md)
