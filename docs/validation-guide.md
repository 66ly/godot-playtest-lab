# 从模拟行为到同类基准和真人预测

[English](#english) · [八项行为指标](experience.md) · [真人问卷](feedback.md)

`play` 自动生成三层报告。第一层只需要模拟日志。第二层需要你选定同类游戏，第三层需要本作的真人问卷。后两层可以分开使用。没有相应资料时，页面会列出缺口。

## 导出可比较的内容

先跑完实验，再从通过深度核对的结果里导出一份汇总。下面用示例的 `snake-pilot` 演示。请在实验室根目录运行，给每次导出一个新路径。

```sh
python3 lab.py report --experiment snake-pilot --all
python3 lab.py audit --experiment snake-pilot --deep
python3 lab.py reference --experiment snake-pilot \
  --genre turn-snake --game orchard --protocol fruit5-36moves --content original \
  --out reviews/orchard-original.json
```

- `--genre` 是玩法类型。`--game` 是跨版本不变的作品代号。同一游戏的移植、换皮、分支和关卡请用同一个代号。
- `--protocol` 是研究者事先约定的比较口径。棋盘、操作预算、奖励尺度、胜负条件、可见信息、体验事件和问卷含义都要可比。程序能核对字段，无法替你判断玩法是否真的可比。
- `--content` 是内容代号。问卷使用 `content_a` 和 `content_b` 对应它。请在拆分前合并同一个关卡或内容家族的别名。
- 四个代号只用英文字母、数字、下划线和连字符，长度为 1–64。使用匿名代号。导出只含代号、指标、比较条件和校验摘要，没有路径、原始对局、答卷或玩家 ID。校验摘要能检出意外改动，不能证明来源可信。请只用可信且有权使用的数据。

## 看同类分位

把其他游戏通过 `reference` 导出的 JSON 放在单独的 `reviews/peers/` 目录。代号和协议由你提供，工具不会扫描其他项目，也不会联网找分数。

```sh
python3 lab.py validate --experiment snake-pilot \
  --genre turn-snake --game orchard --protocol fruit5-36moves --content original \
  --peers reviews/peers/*.json
```

想先检查排除规则，可以用 `--peers reviews/orchard-original.json`。这是目标游戏自己的记录，匹配数应为零。

同一游戏、相同源码快照、不同类型和协议的记录先排除。重复出现的游戏或快照整组排除，避免挑选其中最有利的版本。还要匹配模拟玩家构成、每人局数、行动预算、指标定义和相应对照设计。每项单独统计可用的游戏数。缺前瞻对照的游戏仍可用于对比失败率。

每款游戏一票。达到 10 款时给出中位数、中间 50% 和经验分位。分位为 `100 × (低于本作的游戏数 + 0.5 × 并列数) ÷ 可比游戏数`。失败率在 P80 说明相对容易失败。不能据此说品质超过 80% 的游戏。10 款是显示门槛，远不足以代表整个市场。`benchmark.excluded` 会列出被排除的本作、协议不符和重复记录数。

## 验证真人问卷

`calibrate` 仍然专门检验 A/B 偏好。`validate` 使用[问卷](feedback.md)的四项 1–7 分回答，对乐趣、挑战、挫败和当下再玩意愿逐项建模。没有直接测量掌握感、策略深度、发现感或自主感，也不预测次日留存。

1. 提前规划保留哪些玩家、哪些独立内容用于验证。每份内容按上节方法导出一个 JSON，放在 `reviews/stimuli/`。训练和验证的内容来自同一作品、同一协议。当前要预测的新内容不应出现在该目录中。
2. 收集自愿提供的匿名反馈，按[问卷说明](feedback.md)用 `collect` 合并，或遵循 `templates/human_feedback.csv`。一个人可以比较多对。训练集和验证集不能有共同的参与者或内容。建议事前填好 `split`。全部留空时，按固定哈希分组，跨组配对剔除，数量见 `predictions.mixed`。
3. 把下面的实验名和代号换成当前要预测的内容。所有问卷内容代号都必须与导出的 JSON 一一对应。CSV 里的模拟特征可以留空，已有值须与 JSON 相符。只检查流程时可加 `--synthetic`，输入每行必须标记 `synthetic`，永远不会给出真人预测。

```sh
python3 lab.py validate --experiment next-level \
  --genre turn-snake --game orchard --protocol fruit5-36moves --content next \
  --feedback reviews/answers.csv --stimuli reviews/stimuli/*.json
```

**如何判定通过。** 预测目标是新内容的平均问卷回答。对每道题，同一人在同一内容上的多次回答先平均，再按人平均，最终每份内容一票。少于 3 人评价的内容不参与该题。至少要有 16 份训练内容和 10 份验证内容，两个集合各至少有 8 名独立参与者。这些下限是软件的保守显示规则，不是心理量表常模，也不能替代样本量设计。

模型只使用通关率、新互动、有效选择数和意外损失四项模拟输入。按训练内容做标准化，拟合带截距的岭回归，平方误差求和，系数惩罚为 1，截距不惩罚，输出限制在 1–7。训练均值和同设定的单特征通关率回归是两个基准。不会用验证集调参。每道题必须同时满足以下条件。

- 在相同验证内容上，模型的平均绝对误差小于两个基准。
- 超过一半的验证内容上，模型的绝对误差同时小于两个基准。
- 目标内容的四个输入逐项落在训练范围内。逐项检查仍不能保证组合常见。

通过的题目报告预测均值和验证误差。P90 表示留出内容绝对误差的第 90 百分位，不能当成预测区间或统计显著性。请保留独立的最终复测集，尤其是在看过这些结果后调整过模型时。跨游戏预测还需要整款游戏留出，本版本不会把一款游戏的校准直接迁移给另一款。

## 复查和撤销

`validate` 按本次提供的全部资料替换当前结果。若要同时保留两层，请在同一条命令中传入 `--peers`、`--feedback` 和 `--stimuli`。报告只保留汇总、验证误差和输入校验摘要。普通重建会沿用与发现、算法和目标匹配的结果。目标或算法变化后需重新执行验证。问卷或参考文件更新后请主动重新运行，程序不会自动读取外部文件。

```sh
python3 lab.py brief --experiment snake-pilot --json
python3 lab.py audit --experiment snake-pilot
python3 lab.py validate --experiment snake-pilot --clear
```

`--clear` 恢复只报告模拟行为的状态，不删除对局、问卷或参考文件。

## English

`play` always reports observed behavior. A peer rank and a prediction of human ratings need separate evidence. The commands above are local and opt-in.

1. Run `report --all` and `audit --deep` on a completed experiment. Export one `reference` per game or questionnaire stimulus. Use a stable game code across versions. Agree on the genre, protocol, victory conditions, reward scale, observation budget and meaning of each task before collecting data. The tool checks structural compatibility. You are responsible for semantic comparability and content families.
2. Pass `--peers` to `validate` for a rank. The tool excludes the target, duplicate games and builds, and incompatible records. Each measure needs 10 independent titles. The percentile counts titles below the target plus half the ties. A high percentile for losses means more losses. It says nothing about quality.
3. For a new level in the **same game**, pass `--feedback` and `--stimuli` with one audited reference for every content code in the questionnaire. Keep the prediction target separate. Split by both participant and content before testing. The four 1–7 questions cover enjoyment, perceived challenge, frustration and immediate willingness to replay. Other dimensions remain uncalibrated. Synthetic inputs never produce a human estimate.
4. Each person has one vote per content and each content has one vote in the fit. Minimums per question are 3 raters per content, 16 training contents, 10 held-out contents and 8 separate people per split. These are reporting safeguards. Ridge regression uses four simulation features standardized on training data, a free intercept and a unit penalty. It must beat the training mean and a win-rate-only model on mean absolute error and on a majority of held-out contents. The target must lie within each feature’s training range. P90 is an observed error quantile. No individual feelings, retention or cross-game predictions are inferred.
5. Each validation replaces previous inputs. Supply both sets together to keep both. The report preserves aggregate results and checksums only. Revalidate after changing the inputs. Use `validate --experiment ID --clear` to remove the results while keeping the source files.

See [the public puzzle experiment](../demo/puzzles.md#english) for a worked comparison of baselines.
