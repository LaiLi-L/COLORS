# 用自己的策略评测

[Independent 与 Joint 训练协议](training-protocols.zh-CN.md) · [提交模型成绩](leaderboard.zh-CN.md)

[配对系列评测与统计口径](paired-evaluation.md) · [Primitives-Contrasts 数据](matched.md)

[安装](getting-started.md) · [训练数据](dataset.md) · [套件与分区](benchmark-roadmap.md) · [Cubes-Colors 协议](../protocols/cubes-colors-0.1.md)

## 确认要测的能力

先确定训练分区和评测协议。用验证分区选择检查点，记录预处理、动作单位、模型与权重摘要。Cubes-Colors 设有训练和测试两个分区，可从训练种子中预留验证布局并记录划分，或预先指定检查点。主测与换位结果仅用于最终报告。

```python
import colors
from collections import Counter

name = "colors_pairs"
print(colors.describe(name).splits)
plan = colors.evaluation_plan(name)
print(Counter(c.split for c in plan))  # id 60, test 60
print(plan[0].record())
```

任务编号相对于各自分区。比如训练条目 0 和测试条目 0 代表不同任务。用 `colors.load(name, split="test")` 检视测试条目，用 `colors.evaluation_plan(name)` 确认实际评测的全体回合。传入 `split="val"` 可以单独跑有验证分区的套件。

## 策略输入与动作

实现 `reset()` 清空每回合的动作队列与历史，`act(obs)` 每 50 ms 仿真时间接收一个新观测并返回一个控制量。模型一次预测多个动作时，由适配器负责缓存与重规划。记录预测窗口、实际执行步数、图像处理、采样种子、归一化与夹爪映射。对同一套测试保持这些设置不变。

使用[动作块适配器](../examples/chunk_policy.py)可分别指定预测和执行步数。先按[时钟检查示例](action-chunks.md#check-the-action-clock)在一条训练示教上核对首帧、相机、夹爪和动作顺序，再接入模型。

| 字段 | 格式 | 语义 |
| --- | --- | --- |
| `obs["rgb"]` | uint8，224 × 224 × 3 | 当前桌面相机的正向 RGB，已等比例缩放并补边 |
| `obs["proprio"]` | 18 个数 | 七个臂关节和两指的位置，随后是对应速度 |
| `obs["language"]` | 英文字符串 | 当前指令 |
| 返回动作 | 7 个有限数值，范围为 [−1, 1] | robosuite OSC_POSE 的三个平移、三个旋转和一个夹爪控制量，正值闭爪 |

策略每步接收表中的三个观测字段。任务清单、回合编号、物体真值、目标顺序和接触记录由评测器保留。策略与评测器在同一 Python 进程中运行，适配器须隔离这些信息。使用腕部相机时，另列双相机实验结果。

## 单题、整套与中断

安装 `sim`，准备好实现上述接口的 `policy`。先在训练任务上调试适配器，再固定推理配置，运行完整评测。

```python
import colors

train = colors.load("colors_pairs", split="train")
print(colors.evaluate(train[0], policy))

options = dict(out="runs/pairs-01", policy_id="model-hash-and-controller-settings")
partial = colors.evaluate_suite("colors_pairs", policy, limit=2, **options)
print(partial["completed"], partial["missing"])  # 2, 118

report = colors.evaluate_suite("colors_pairs", policy, resume=True, **options)
print(report["groups"]["id"]["strict_rate"])
print(report["groups"]["test"]["strict_rate"])
```

首次运行选择空目录。省略 `limit` 即执行全部回合。传入 `stop_file="runs/stop-pairs"` 后，运行器发现该文件时会在下一回合前停止。续跑时移开文件，加载原检查点，复用推理配置并传入相同的 `policy_id`。这个 ID 由调用者提供，建议包含检查点与推理配置的摘要。评测器会据此核对已完成记录的任务、协议、观测约定和语言变体。

回合按固定的打乱顺序执行，汇总时恢复清单顺序。部分运行报告完成数、缺项和逐题记录。非法动作、策略异常和推理超时计为失败。外部推理服务负责设置超时并抛出 `TimeoutError`，否则调用可能持续阻塞。仿真、存储或渲染异常会中断运行。排除故障后重试原题，三元组合相机标定失败时先检查渲染环境。

```sh
colors-bench check-evaluation runs/pairs-01
```

`check-evaluation` 检查文件摘要、动作与状态长度、数值轨迹、任务绑定和初始图像，再根据逐帧状态重算判分。若要在另一台机器上从初态实际执行训练示教的动作，使用 `colors-bench replay-demo`。

## 分母与配对

| 条件 | 报告方式 |
| --- | --- |
| CUBES-COLORS | `groups.main` 中的 60 次抓取，`paired.same_image` 中 20 组三问全对，`paired.swap_check` 中 20 对换位前后全对。另列 `groups.swap`。 |
| 颜色 × 形状 | 分布内与未见配对各 60 次。标准划分从训练目标与干扰物中排除全部留出配对。混合训练时先[检查留出组合](benchmark-roadmap.md#合并训练集前先查重)。 |
| 颜色 × 形状 × 空间 | 分布内与留出各 60 个语义单元，每单元 3 个场景族，每族 3 个干扰档位。完整运行的 `contrast` 在每个单元内按场景族重抽 2,000 次，三个档位一起抽。区间估计当前折内的布局变异。 |
| 顺序 | 3 个场景各有 24 种排列。已见与留出各 36 个直接指令。设置 `paraphrases=True` 加入 72 条改变提及顺序的同义指令。按场景与实际动作次序匹配，单列 `paired.paraphrases`。 |
| 长度 | `by_length` 分列 1、2、3、4 步。全部 64 题共享一个评测布局。每步预算 200 个控制周期。 |
| 独立诊断 | 各套件提供 `diagnostic` 分区，分别测同一初态的四问、十个目的地和两种堆叠干预。 |

共同字段为首个目标选择 `first_correct`、过程 `process`、终态 `final`、两者同时成立的 `strict`。终态正确但过程失败记作 `masked`。每组同时记录无选择、选错首个物体、策略异常和失败原因。同一场景的相关题目不独立，跨套件不汇成一个成功率。
