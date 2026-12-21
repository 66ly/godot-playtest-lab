# 达成两个目标，玩家就开心吗？

[English](#english) · [查看复算汇总](puzzles.json) · [回到贪吃蛇](../README.md#贪吃蛇试玩报告)

在 Chu、Zheng 和 Fan 的[推箱子研究](https://cogtoolslab.github.io/pdf/chu_cogsci_2025.pdf)中，250 名玩家各试了 8 道题。一组 124 人评价乐趣，另一组 126 人评价难度，量尺均为 1–10。按作者的排除表处理后有 2,000 次试玩，24 道题。我们用[公开数据](https://github.com/cogtoolslab/fun-puzzles_cogsci25/tree/53500c83ca9dada22de3f6031d74771a4800a0cc/data/study2)核对了论文配套汇总的 48 个均值。

## 同样推好两个箱子，后来发生了什么

- 最后只放好两个箱子、未通关的 443 次试玩，平均乐趣为 **4.40 / 10**。
- 通关的 316 次试玩，平均乐趣为 **8.36 / 10**。

这些都是乐趣组的记录。同一个人可以贡献多次。两类局面都经历过的 95 人中，有 90 人通关时的平均评分更高。这里还混有题目难度和个人水平等因素，不能据此断言通关造成了评分差异。

## 用另一组人的行为预测一道新题的平均评价

下面是我们在公开记录上做的附加检验。预测乐趣时，只从难度组取通关率和至少放好两个箱子的比例。预测难度时交换两组。按原实验的 A、B、C 题组轮流留出，每次 16 题训练，8 题验证。每轮都核对训练与验证的玩家、题目没有重叠。每道题权重相同。

| 用什么预测 | 乐趣平均绝对误差 | 难度平均绝对误差 |
| --- | ---: | ---: |
| 训练题平均分 | 1.209 | 1.078 |
| 至少放好两箱的比例 | 1.138 | 0.867 |
| 通关率 | **0.686** | 0.382 |
| 通关率和两箱达标率 | 0.698 | **0.375** |

误差越小越好。在这 24 道题上，加入两箱达标率后，预测乐趣的平均误差从 0.686 变成 0.698。预测难度时误差略低。差距很小，无法证明哪个模型普遍更好。这正是报告为每道问卷题单独比较基准的原因。

使用的是[同一个岭回归实现](../playtest/experience/ratings.py)，输出上限改为原研究的 10 分。这里的自变量来自另一组**真人**。要验证模拟玩家是否有相同的预测价值，还需要他们玩过这些题的记录。这项检验不会给贪吃蛇或其他作品生成真人评分或分位。

## 复算

Python 3.9+，无需 Godot 或额外依赖。在仓库根目录运行。只有显式加 `--download` 时才会联网读取三份固定版本的 CSV。

```sh
python3 tools/check_puzzles.py --download
```

已有[作者的仓库副本](https://github.com/cogtoolslab/fun-puzzles_cogsci25/tree/53500c83ca9dada22de3f6031d74771a4800a0cc)时，可以用 `python3 tools/check_puzzles.py --local /path/to/fun-puzzles_cogsci25`。也可以将[试玩](https://github.com/cogtoolslab/fun-puzzles_cogsci25/blob/53500c83ca9dada22de3f6031d74771a4800a0cc/data/study2/production2_testTrials.csv)、[排除表](https://github.com/cogtoolslab/fun-puzzles_cogsci25/blob/53500c83ca9dada22de3f6031d74771a4800a0cc/data/study2/production2_exclusions.csv)和[题目汇总](https://github.com/cogtoolslab/fun-puzzles_cogsci25/blob/53500c83ca9dada22de3f6031d74771a4800a0cc/results/csv/study2/production2_puzzle-summary.csv)分别命名为 `trials.csv`、`exclude.csv`、`summary.csv`，把 `--local` 指向所在目录。

脚本核对 SHA-256 和汇总结果。`cross_cohort` 是上表的逐折误差。`cohorts.*.holdout` 是另一个问题，利用本人已经玩完的结果解释当次评分。后者按次加权，有 7 次缺少箱数，乐趣组可比 989 次，难度组 1,004 次。跨组分析保留所有有效评分，只在计算输入时排除缺箱数的记录。仓库只收录复算代码和汇总。

## English

Can reaching two goals tell us how much fun a level is? In [Chu, Zheng and Fan’s study](https://cogtoolslab.github.io/pdf/chu_cogsci_2025.pdf), 250 people played eight Sokoban puzzles each. One group rated enjoyment and another rated difficulty. In the enjoyment group, 443 attempts that ended with two boxes in place and no win averaged 4.40/10. The 316 solved attempts averaged 8.36/10. This is an association.

We used one group’s play to estimate the other group’s mean ratings per puzzle. Each of three folds held out eight layouts and all their players. Over 24 layouts, mean absolute error for enjoyment was 1.209 with the training mean, 1.138 with the two-box rate, 0.686 with the solve rate, and 0.698 with both features. Adding the second feature gave no improvement here. For difficulty, the error fell slightly from 0.382 to 0.375. These results are exploratory.

Run `python3 tools/check_puzzles.py --download` to check the three pinned files and reproduce [the aggregates](puzzles.json). The inputs here come from humans. This exercise tests the method and does not calibrate a simulator or another game. See [validation requirements](../docs/validation-guide.md#english).
