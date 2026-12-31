# 套件与数据划分

同一张桌面上，机器人会跟着指令换目标吗？当颜色、形状和位置都见过，它能完成新的组合吗？六套基准分别改变目标颜色、属性组合、动作顺序或序列长度。每套独立报告结果。

## 套件名称与分区

显示名采用 `主题-测评特质`。`Cubes` 表示交互物体都是方块，`Primitives` 表示多种几何体。组合特质用 `&` 连接，按颜色、形状、空间的顺序书写。例如 `Primitives-Color&Shape&Space` 检验三项属性的组合泛化，`Primitives-Order` 则检验动作顺序。名称描述受控变化，六轴分数描述任务设计难度。

`colors.describe(suite_id).title` 返回显示名。Python、命令行、任务配置和示教分片使用固定的 `suite_id`，各套件的协议版本与分区独立维护。

| 套件与 ID | 改变的条件 | 分区与回合 | 对照设计 |
| --- | --- | --- | --- |
| Primitives-Contrasts<br>`colors_matched` | 同图换词和固定指令换位 | 每条训练指令 50 次示教，验证 120 个回合，评测 360 个八问场景 | [三元组留出与对照组](matched.md)，[双成功与分歧](paired-evaluation.md) |
| Cubes-Colors<br>`CUBES-COLORS` | 同一初态下分别指定三种颜色 | 20 组三色组合，每组 150 条训练示教、3 次主测、1 次换色 | 训练和测试共用颜色组合与色序，初态坐标不同。换色对照固定指令和坐标，交换目标与干扰块的颜色，检验策略是否依赖固定位置。 |
| Primitives-Color&Shape<br>`colors_pairs` | 指定一个颜色与形状的组合和一个目的地 | 训练 180、验证 60、已见 60、留出 60 | 训练场景中的目标和干扰物都排除验证、测试留出的配对。合并训练集时重新检查全场景的配对覆盖。 |
| Primitives-Color&Shape&Space<br>`colors_core` | 留出颜色、形状与目的地构成的三元组 | 训练 180、验证 60、已见和留出各 540 | 每个留出目标的三种二元组合都在训练中出现。固定布局，按目标与同形干扰物的明暗差设置三档视觉条件。 |
| Primitives-Order<br>`colors_order_language` | 固定目标终态，改变四步操作的先后 | 训练与验证各 12 个偶排列，布局不同。测试 3 个布局，每个布局各有 12 个已见和 12 个留出排列 | 对同一次序改写指令，先提及后执行的动作，比较两种表述下的实际操作顺序。 |
| Primitives-Length<br>`colors_length` | 固定物体与布局，将一至两步指令延长到三至四步 | 训练 16、验证 16、短序列 16、长序列 48 | 64 条评测指令共用一个布局。每步分配 200 个控制周期，按序列长度分别统计结果。 |

另外三个套件提供 53 道诊断题。`colors_questions` 在同一初态下依次指定四个目标，`colors_compass` 让同一物体前往十个目的地，`colors_twins` 要求先移动物体，再将另一物体叠到它上面。用 `colors-bench list --all` 查看全部套件和生成器。

## 查看任务和评测回合

```python
import colors

name = "colors_pairs"
suite = colors.load(name, split="train")
print(suite.n_tasks, suite.get_task(0).language)
print(colors.describe(name).splits)
print(len(colors.evaluation_plan(name)))
```

`get_task(i)` 的编号相对于当前分区。`evaluation_plan` 展开各套件的评测条件，包含同一初态下的多条指令和换色对照。用 `colors-bench check-catalog` 检查本机任务目录。

## 合并训练集前先查重

[Independent 和 Joint](training-protocols.zh-CN.md) 分开计分。Independent 使用目标套件自身的训练分区。Joint 按评测目标从六套示教中去除冲突的整组初态。以下命令检查过滤前的重叠，再为指定目标生成训练清单。

```sh
colors-bench check-mix --edition 1.2 --suite colors_pairs --train colors_pairs colors_core
colors-bench train-plan --edition 1.2 --suite colors_pairs --protocol joint --out pairs.json
```

例如，单独使用 `colors_pairs` 时，六个测试配对都从训练场景中留出。加入 `colors_core` 的训练分区后，这六个配对都能在训练中看到。选择训练集时可据此区分已见组合和新组合。

每种语义组合计一次。配对检查全场景，三元组检查指令目标与目的地。多步方案逐项比较颜色、形状、关系和目的地，区分平台与各个垫子，忽略场景内编号。长度测试还检查连续子序列及超过两步的训练回合。合并多套数据时按命中组合取并集。

`--json` 列出命中的训练任务号、示教号、回合 ID 和测试样例。`--fail-on-overlap` 在发现留出组合、测试布局或超长训练序列时返回退出码 1。布局按毫米量化，忽略物体顺序，并检查横向镜像。

检查范围是所选套件完整的训练清单。若采用自定义采样或额外预训练数据，请另记实际使用的数据来源，将已出现的组合和仍然留出的组合分组报告。

[下载示教](dataset.md) · [接入策略与评测](evaluation.md) · [六轴难度评分](../protocols/generator-0.3.md#套件级评分)
