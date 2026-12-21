# 贪吃蛇 · 下一版先改哪里

[下载可筛选的离线报告](https://github.com/66ly/godot-playtest-lab/raw/refs/heads/main/demo/health.html) · [目标配置](../templates/snake-health.json) · [English](#english)

这款贪吃蛇只有五局短挑战。下表来自一次独立试玩，288 名模拟玩家共玩了 1,440 局。四种能力各 72 人，六种玩法偏好各 48 人，共用 12 组地图序列。先写下 9 个目标，再启动 Godot。这里的门槛专门用来演示判断方法。

**先试着调整新手吃到前两颗果子的路线。** 入门组只赢了 45 / 360 局，低于预期的两成。高手组却赢了 326 / 360 局。可以只调整前两颗果子的生成位置，保留步数限制。用相同开局再测两版，观察入门组能否多赢，同时检查高手组还能不能遇到挑战。这个改动还没有验证。

| 预先登记的目标 | 实测 | 95% 模拟区间 | 判断 |
|---|---:|---:|---|
| 本批没有异常或截断 | 0 / 1,440 | 只查本批 | 达标 |
| 入门组失败率至多 80% | 87.50% | 82.78% 至 92.23% | 偏离 |
| 高手组失败率 10% 至 45% | 9.44% | 3.89% 至 15.00% | 待核实 |
| 提前想一步至少多赢 5 个百分点 | +6.25 个百分点 | −2.43 至 +13.89 | 待核实 |
| 严格条件下仍有接近的选择，至少占 35% | 34.93% | 32.67% 至 37.29% | 待核实 |
| 相邻两步各吃一个果子，至少出现在 10% 的可核对局里 | 10.61% | 5.49% 至 15.69% | 待核实 |
| 第五局还有新互动，至少占 30% | 16.67% | 11.10% 至 23.61% | 偏离 |
| 同场景同因再败率至多 40% | 62.73% | 57.28% 至 68.81% | 偏离 |
| 记住前几局，在新开局至少多赢 2 个百分点 | +1.74 个百分点 | −0.69 至 +4.86 | 待核实 |

9 项都有可评估的记录，1 项已达标，3 项偏离，5 项暂时不能确定。**覆盖率 100%，达成度 11.1%**。改一条目标就可能改变这个比例。它只回答清单里有多少要求已经得到支持。

## 为什么前瞻多赢了还要复测

288 对新开局中，有前瞻的一方独赢 33 对，无前瞻的一方独赢 15 对，另有 240 对同胜或同败。净收益是 `(33 − 15) ÷ 288 = 6.25%`，即胜率多了 6.25 个百分点。换一批地图，结果可能反转。下一次应当沿用原目标，增加独立地图，分别检查入门和熟练玩家。

两种读法都能在报告里复核。先看「逐项检查」读目标和判断。再点「模拟玩家分组」查看受影响的人群。离线示例只含汇总。本地复现还可从报告跳到原始观察、单步回放和配对明细。

## 复现

```sh
python3 lab.py play --project fixtures/snake --preset design \
  --config templates/snake-health-run.json --targets templates/snake-health.json \
  --controls core --deep --workers 3 --id snake-design
python3 lab.py health --experiment snake-design --verify
python3 tools/health_demo.py
```

用同一版引擎核对结果。最后一行会检查公开示例是否与本次生成的汇总一致，不会上传数据。另见[设计诊断手册](../docs/health.md)与[用信标开关检查收益和代价](../docs/health-experiment.md)。

## English

**Start with the first two pieces of fruit.** Beginners won 45 of 360 runs. Experts won 326 of 360. Try changing where the first two pieces can spawn while keeping the move limit. Compare both versions on matched openings. Watch whether beginners win more often and whether experts still face a challenge. This is a proposed test.

The report covers nine targets from a fresh run of Snake. One passed, three missed, and five remained uncertain. All nine had usable evidence. The 11.1% attainment figure counts how many of these specific targets passed. It tells you nothing about what fraction of people enjoyed Snake.

Planning alone won 33 pairs. The short-sighted policy alone won 15. The other 240 outcomes matched. Including all 288 pairs gives lookahead an advantage of 6.25 percentage points. Its 95% simulation interval runs from −2.43 to +13.89 points. Test on more independent maps before claiming that planning helps. See the reproduction commands above and the [design guide](../docs/health.md#english).
