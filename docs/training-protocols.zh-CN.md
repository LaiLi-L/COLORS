# 训练协议

[English](training-protocols.md) · [数据目录](classic-training.zh-CN.md) · [训练示例](../examples/protocol_training.py) · [提交成绩](leaderboard.zh-CN.md)

训练前先选定评测目标。每份标准成绩绑定一个目标套件、一个数据版本、一套训练协议和一份策略摘要。

| 协议 | 候选训练来源 | 选取规则 |
| --- | --- | --- |
| **Independent** | 目标套件 | 默认使用本套件全部注册训练初态。 |
| **Joint** | 六套 Benchmark | 以目标套件为准，剔除与其留出条件冲突的整组初态。其余初态保留所有指令。 |

每次 Joint 训练对应一个评测目标。换目标时重新生成清单，按新清单训练。直接拼接六套训练数据得到的权重不能标为 Joint。

## 选择数据版本

原版 7,640 条示教使用 `edition="1.0"`。扩充版读取器默认使用 `edition="1.2"`，共 20,520 条示教，包含修订的托盘轨迹。生成清单使用安装包内的任务登记表和采集时实际采用的布局，无需仿真、图像或联网。

| 评测目标 | Independent 1.0 | Joint 1.0 | Independent 1.2 | Joint 1.2 | Joint 1.2 初态数 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cubes-Colors | 1,000 | 7,640 | 3,000 | 20,520 | 5,440 |
| Primitives-Color&Shape | 180 | 764 | 2,880 | 4,414 | 2,002 |
| Primitives-Color&Shape&Space | 180 | 2,192 | 2,880 | 13,320 | 3,544 |
| Primitives-Order | 120 | 7,640 | 2,880 | 20,520 | 5,440 |
| Primitives-Length | 160 | 7,520 | 2,880 | 17,640 | 5,200 |
| Primitives-Contrasts | 6,000 | 7,496 | 6,000 | 16,952 | 3,656 |

每行单独选取，不同行可重复使用同一条示教。以 Contrasts 1.2 为例，20,520 条候选中有 2,304 条直接命中留出条件，另有 1,264 条与它们共享初态。保留的 16,952 条中，120 个测试组合的暴露数为 0。

## 读取清单

```python
import colors

plan = colors.training_plan("colors_matched", "joint", edition="1.2")
plan.write("contrasts-joint.json")
print(plan.demonstrations, plan.checksum)
print(plan.manifest()["breakdown"]["colors_pairs"])

data = plan.open(root="DATA")
scene = next(data.scene_refs())
for batch in data.iter_chunks(scene, steps=20, stride=20):
    print(batch["obs"]["language"], batch["actions"].shape)
```

全部文件在 `DATA` 下时可省略 `original_root`。1.0 的 `root` 指向经典套件目录，若 Contrasts 单独存放，就通过 `original_root` 指定。1.2 的各套文件放入相应子目录，12 个托盘修订文件放入 `DATA/Primitives-Contrasts`。其他 108 个 Contrasts 文件可以继续从 `ORIGINAL` 读取。

```sh
colors-bench train-plan --suite colors_pairs --edition 1.0
colors-bench train-plan --suite colors_matched --protocol joint --edition 1.2 --out plan.json
python -m examples.protocol_training --plan plan.json --root DATA --single
```

示例从每个有剩余数据的来源读取一条允许的示教。省略 `--single` 则各读一整组。示例中的 `epoch` 按初态打乱，各工作进程分到互不重叠的初态。策略观测中不含任务和来源编号。计算预处理统计量、抽样权重和训练时都使用同一份清单。若另划验证集，同一初态的所有指令应分在一起。

用 `colors.read_training_plan("plan.json")` 从冻结的登记表重建清单。读取器核对目标、数据版本、训练来源、受保护的评测回合、任务绑定和保留顺序。手工改动后即使重算摘要也会被拒绝。逐条读取和批量读取都核对实际任务与选定引用是否一致。

每条引用为 `(source, task_id, demo_id)`。通过 `data.refs()` 或 `data.scene_refs()` 遍历，然后调用 `data.open_demo(*ref)`、`data.get_demo_task(*ref)` 或 `data.same_scene(*ref)`。同一 HDF5 文件里可能同时有已保留和已排除的行，训练时始终通过清单读取。底层 `load_training` 仍按两个编号读取一个套件的完整训练集。

## 留出规则

各套都保护验证、分布内和测试回合使用的布局，包括方块换位对照。位置按毫米取整，忽略物体名称与排列，左右镜像视作同一布局。检查依据是取整后的坐标集合，跨过取整边界的邻近布局可落入不同组。

| 套件 | 额外规则 |
| --- | --- |
| Cubes-Colors | 六个颜色词和抓取动作在训练与测试中共用，换位对照改变物体位置。 |
| Color&Shape | 场景内任何物体都不能出现 6 个测试和 6 个验证颜色形状配对，包括干扰物。 |
| Color&Shape&Space | 每个指令步骤都排除 60 个测试和 60 个验证目标颜色、形状、落点组合。 |
| Order | 排除 12 种留出的四步顺序。改写指令时仍按实际动作顺序判断。 |
| Length | 只允许一至两步，含留出子序列的长程序也会被剔除。 |
| Contrasts | 每个指令步骤都排除 120 个留出的目标颜色、形状、落点组合。 |

颜色类别、形状、空间关系和目标参照物由任务登记表定义。明暗变化、指令措辞和物体名称不会产生新组合。Order、Length 和 Contrasts 的验证集采用已见语义和独立布局。任意一条命中就移除整个初态组，以保留完整对照。若目标套件本身违反留出条件，生成清单会直接报错。

清单中的 `breakdown` 按来源给出候选数、保留数、直接排除数和同初态连带排除数。`check-mix` 仍用于查看过滤前的交叉暴露，生成训练清单使用 `train-plan`。

如需消融实验，可为 Joint 指定 `sources=["colors_pairs", "colors_matched"]`，并从中选择目标套件。来源必须包含目标，过滤后还需至少一个其他来源有可用数据。正式 Joint 榜单统一使用六套候选来源。

## 绑定评测

用 `colors.evaluate_suite(..., training_plan=plan)` 保存评测。评测目标必须与清单一致，续跑时也会核对同一份清单。清单覆盖读取器内的注册示教。其他数据来源和预训练情况随模型一并披露。
