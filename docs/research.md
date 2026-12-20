# 六篇研究能支持哪些推断

本文记录初版模型所依据的方法、公式、对照、结果与局限。前四篇有正式发表记录，后两篇按核实到的预印本处理。以所读版本为准，未复现原论文的全部训练或原始统计。公开代码只读，游戏、用户数据与实验记录不出本机。论文与数据不随工具重新分发。

## 1 · 初看规则与真正游玩要分开

Katherine M. Collins、Cedegao E. Zhang、Lionel Wong、Mauricio Barba da Costa、Graham Todd、Adrian Weller、Samuel J. Cheyette、Thomas L. Griffiths、Joshua B. Tenenbaum，[Nature 655, 598–607，2026](https://www.nature.com/articles/s41586-026-10722-1)，同行评审。PMC 跳转检查页，实际读取[出版 PDF](https://www.nature.com/articles/s41586-026-10722-1.pdf)。见图 2–4、Methods 的 Zero-shot、Funness model 和 Fitting regression 段、扩展图 4。

121 种双人棋盘游戏。看规则和空棋盘后，238 人估计结果，另一组 257 人筛余 246 人在**玩之前**评预计乐趣 0–100。另有 302 人的真人对战实验，正文称 40 种游戏，对局后评的是换对手再玩的预期。仓库演示注释写 41，不能把注释当成正文实验数。浅的是选一步时的搜索，整条采样仍可走到终局。启发式看连接、阻挡及中心，通过 Boltzmann 分布选动作。用胜负平分布距理想的 1/2、1/2、0 的搬运距离衡量偏离，用对均匀随机者的胜率衡量思考收益，以平均步数及平方容许非线性。每个特征用 120 次模拟，约为 20×6。

结果预测 R² 0.81，预计乐趣的游戏均值拟合 R² 0.57，分半参照 0.60。后者不是个人准确率。去掉无限棋盘后的泛化比较按 118 个游戏分两半，各 59 个。读过 [analysis/funness](https://github.com/collinskatie/intuitive-game-reasoning/tree/main/analysis/funness) 的 main_funness_model.R、setup_helpers.R、post_play.R 和 [demo.ipynb](https://github.com/collinskatie/intuitive-game-reasoning/blob/main/demo.ipynb)。代码拟合 humans_mean，保留 emd、challenge、长度和长度二次项。演示读取 human_payoff 按规则取 payoff 数组，对战记录含落子和棋盘序列，预期、对局与观看实验各有不同数据层。核对了目录与读取字段，没有下载完整个体档。采用有限注意、随机选择与独立预算对照。单人任务没有先手公平分布，不移植人类回归系数，不把短关卡直接判好。

## 2 · 同一个行为可能对三类体验有相反含义

Chris Pedersen、Julian Togelius、Georgios N. Yannakakis，[IEEE CIG 2009，132–139](https://doi.org/10.1109/CIG.2009.5286482)，同行评审会议论文。已读[马耳他大学馆藏的八页全文](https://www.um.edu.mt/library/oar/bitstream/123456789/22955/1/Modeling_player_experience_in_Super_Mario_Bros.pdf) III.C、IV、VI、VII、表 I–II。命令行直取遇到 404，改由网页文献接口读取完整页码。

16 种关卡组合，181 人参与，报告采用前 120 人、240 对、480 次试玩。同人以两种顺序玩一对关卡。比较关卡间隙、方向变化及跳跃、停留、死亡等行为。四选一允许 A、B、同样有该体验、两者都没有。文中相关分析的样本仅计明确偏好，挑战有 78.7%，挫败有 62.9%，不能把余下回答强行分给 A 或 B。不能据此声称其训练代码对所有平局采用特定损失函数。

演化单神经元的权重，用偏好次序选特征并做三折交叉验证。乐趣、挑战和挫败的分类表现分别为 69.18%、77.77%、88.66%。站立时间对挑战与挫败符号不同，挑战还有顺序效应。结果来自特定平台游戏，不当作跨游戏精度。这里保留四类标签及缺失，分维度、按人和内容隔离验证，以带正则的差分逻辑回归替代进化搜索。平局与无偏好分开计数，不训练为输或赢。

## 3 · 让动机改变动作

Christoffer Holmgård、Michael Cerny Green、Antonios Liapis、Julian Togelius，[IEEE Transactions on Games 11(4)，352–362，2019](https://www.antoniosliapis.com/papers/automated_playtesting_with_procedural_personas_through_mcts_with_evolved_heuristics.pdf)，同行评审，实际读作者十页排版，按 V、VI、式 2–5、表 II–IV、图 5–6 定位。

MiniDungeons 2 里跑者追出口并扣步数，其余强调击杀、宝藏或交互的比例。示例是 0.7 主目标加 0.3 出口进展，死亡再罚 5。十步随机展开后回传。用六张地图演化树策略，与使用相同角色效用的 UCB1 比较。十一张图各 50 局，进化跑三次选最佳，评估地图与训练地图有交集。进化后收藏者拿到 35% 的宝藏，跑者 10%，两者胜率 54% 和 100%。部分地图很少区分动机。论文讨论明确无真人受试。这里只要求同能力换偏好后在可选择时产生行为差异。保留受限预算和可解释权重，不用代理奖励自证愉悦，也不把选最好的策略当人口分布。

## 4 · 模拟结果与真人流失之间缺一层校准

Shaghayegh Roohi、Christian Guckelsberger、Asko Relas、Henri Heiskanen、Jari Takatalo、Perttu Hämäläinen，[PACM HCI 5，CHI PLAY，文章 231，2021](https://doi.org/10.1145/3474658)。同行评审，读[作者 PDF v1](https://arxiv.org/pdf/2107.12061)，§4.1–4.3、§5.1–5.2、§6–8、表 1–2。

Angry Birds Dream Blast 的 95,266 名玩家，168 关。个人过关指标为所需尝试次数的倒数，未过为零。流失指试过该关后停玩至少七天的人占比。扩展模型把技能、坚持及无聊倾向带到下一关，留下的人构成会变。对照 PPO、MCTS 变体、线性和人口模拟预测。F3P 用所有局过关、最佳 15% 剩余步数、最佳 5% 清除目标。每关 20 次搜索不足以稳定估计尾部，另用 1,000 次 DRL。

12 组配置、五折验证，扩展 MCTS-F3P 的过关和流失 MSE 为 0.01419 与 0.00007，原扩展 DRL-F16 为 0.01953 与 0.00008。改进主要在过关，且只有一个历史版本。这是有真人标签的关级误差。本工具分开到达率、条件胜率和主动重试，记录强制重开与未到达。没有七天追踪数据就不给流失预测。

## 5 · 进步是否能带到陌生局面

Weihao Cheng，[PlayCraft，arXiv 2611.26624v1，2026-11-19](https://arxiv.org/pdf/2611.26624v1)，预印本。§3.2、§4.1–4.3、式 1–3、表 1–3 及 Limitations。读 [player/play.py 的 model_memory](https://github.com/xt4d/PlayCraft/blob/main/player/play.py) 与 [play_record.py](https://github.com/xt4d/PlayCraft/blob/main/player/play_record.py)。上一局的日志与最新有效 lessons 分开，发生错误时不能悄悄造出一次学习。

同一局际对话保留经验，环境每局重置。十款游戏，初始、Code、Policy 和 PlayCraft 版本，三档设置每档三次独立运行，每次十局。对每个游戏与方法用 90 个结果的最大值归一，增益是末三局均值减前三局均值乘 100，斜率是带截距的最小二乘斜率乘 100。先按运行计算，再跨游戏等权。三档宏平均增益为 13.7、31.5、34.3 个百分点，低档斜率并未胜过初始版。代理像不像人仍未证实。

采用逐人增益与斜率，短序列用不相交窗口。事前冻结进度比例，避免两版分别除以自己的最大值。追加同一进度下记忆开关、原种子与留出种子。不把换版本、永久成长、重复路线或重新挑选存活者算作可迁移学习。

## 6 · 回放可查，评审与执行分离

Jiajun Chen、Haoyu Wu、Mingda Jia、Xihui Liu，[Recursive Game Creator，arXiv 2610.08621v2，2026-10-16](https://arxiv.org/pdf/2610.08621v2)，预印本。§3.2–3.3、§4.1、§4.4、表 1 和 3。读[策略接口说明](https://github.com/IMBALDY/RecursiveGameCreator/blob/main/docs/player-policy.md)、[评审提示](https://github.com/IMBALDY/RecursiveGameCreator/blob/main/src/game_agent_lite/prompts/reviewer.md)和 [loop.py 的 promotion](https://github.com/IMBALDY/RecursiveGameCreator/blob/main/src/game_agent_lite/loop.py)。

可执行策略读取暴露的状态，记录动作、事件、耗时和终止。评审另看轨迹与图像，隐去源码和版本顺序，可平局或无法判断。双顺序都偏好候选且证据有效才晋级来自仓库实现，不能从一篇论文推成通则。45 个 GameCraft 任务中该系统一至三轮总体分从 72.70 升到 77.89。专家表中的平均时间由 1.50 增至 12.41 分钟，不能分离内容量、质量与样本选择。采用独立离线评审、配对和反序匿名复核，保留事件定位，禁止自动改游戏。未看到的反馈标为未测。

## 工程基准与可检验映射

Godot 4.7 官方[命令行](https://docs.godotengine.org/en/4.7/tutorials/editor/command_line_tutorial.html)、[数据目录](https://docs.godotengine.org/en/4.7/tutorials/io/data_paths.html)、[随机数](https://docs.godotengine.org/en/4.7/tutorials/math/random_number_generation.html)。本机核过 --version、--help。只约定固定输入和测试入口，不假设同种子跨引擎版本完全一致。

| 依据 | 数学假设和性质 | 本地模块 | 验收要点 |
|---|---|---|---|
| 1 图 3–4 | 随机选择沿用 Boltzmann 形式，深浅任务差是迁移 | policy、analysis | 换预算，固定偏好与初态，不读取隐藏状态 |
| 2 III.C / 表 II | 四类反馈沿用，成对逻辑拟合是替代模型 | calibration | 平局和无偏好保留，人和内容防泄漏 |
| 3 式 2–5 | 偏好影响注视和动作是迁移，六类权重是自定 | policy、profiles | 双目标分化，单通道无伪差 |
| 4 表 2 | 关卡和人分母分开是迁移，本地重试规则自定 | engine、analysis | 失败、停止、故障、未到达互斥 |
| 5 式 1–3 | 十局增益斜率沿用，尺度和对照是改写 | metrics、controls | 旧图背诵与纯数值解锁均不算迁移 |
| 6 §3.2–3.3 | 固定接口、回放和反序复核迁移 | bridge、replay、compare | 首次分歧、顺序冲突、证据有效性 |
| 本项目 | 后果去重、阈值、反事实和风险判据属于工程假设 | metrics、diagnosis | 等价按钮、换皮、预警、空转、自动胜利反例 |

以上六篇均取得全文。没有独立核实两篇 2026 年 arXiv 稿件有同行评审定稿，未将其按正式发表处理。不同研究没有共同量尺，以上数值仅用于核对原文。
