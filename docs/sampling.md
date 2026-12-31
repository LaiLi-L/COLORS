# Sampling shared scenes

[Training guide](classic-training.md) · [中文说明](#中文说明) · [Independent and Joint](training-protocols.md)

## Read a training window

Start with `colors-bench fetch --suite Cubes-Colors --shard 0 --root DATA`. One cube reset supplies three instructions. Sample the complete group to compare responses to the language cue while keeping the first observation fixed.

```python
import colors

data = colors.load_training("Cubes-Colors", root="DATA")
refs = data.same_scene(0, 0)
assert len(refs) == 3
for row in data.iter_chunks(refs, steps=20, stride=20, wrist=True):
    print(row["task_id"], row["demo_id"], row["obs"]["language"])
    print(row["actions"].shape, row["mask"].sum())
```

`data.scene_refs()` walks a complete suite in recording order. A group can span files. Download every file needed by the selected group before opening its observations. See [paired batches](matched.md#paired-training-batches) for a four-prompt example.

## Sample a training plan

Choose the target and protocol first. A Joint plan filters the sources for that target. Derive preprocessing statistics, sample weights and training batches from the same selection. Keep all instructions for a reset together when splitting workers or making a validation set.

```python
plan = colors.training_plan("Primitives-Contrasts", "joint")
plan.write("contrasts-joint.json")
train = plan.open(root="DATA")
for scene in train.scene_refs():
    for row in train.iter_chunks(scene, steps=20, stride=20):
        print(row["source"], row["task_id"], row["demo_id"])
    break
```

For a complete collection, [protocol_training.py](../examples/protocol_training.py) shows deterministic shuffling and worker partitioning. Source and task IDs identify examples for analysis. Model inputs follow the [evaluation protocol](evaluation.md).

## 中文说明

先按评测目标选择[单套或联合训练清单](training-protocols.zh-CN.md)，再按完整初态组抽样。方块任务的同一初态对应三条不同颜色指令，配对套件的初态对应四条或八条指令。把同一初态的示教分给同一个训练进程，划分验证集时也应整组保留。用[动作窗口](action-chunks.md#中文说明)返回的掩码排除尾部填充。
