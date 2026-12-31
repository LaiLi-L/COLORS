# Action chunks at 20 Hz

[中文说明](#中文说明) · [Sampling](sampling.md) · [Training guide](classic-training.md)

## Read one file

Install the [data extra](installation.md#install-from-the-release). The following example uses one Contrasts instruction and its 50 demonstrations.

```sh
colors-bench fetch --suite Primitives-Contrasts --task-id 0 --root DATA
```

## Read controls or decisions without PyTorch

```python
import colors

train = colors.load_training("Primitives-Contrasts", root="DATA")
with train.open_demo(0, 1) as episode:
    steps = episode.trajectory()
    decisions = episode.decisions(wrist=True)
    assert steps["actions"].shape == (200, 7)
    assert decisions["actions"].shape == (10, 20, 7)
    assert decisions["obs"]["wrist_rgb"].shape == (10, 224, 224, 3)
```

The first decision uses the camera pair at step 0 and the actions for steps 0 through 19. The last starts at 180. The terminal observation follows the final command and has no action label.

## Shorten the hold in Cubes-Colors

Use `colors-bench fetch --suite Cubes-Colors --shard 0 --root DATA` with the [shared-scene example](sampling.md#read-a-training-window). The chunk reader keeps a one-second hold after the lift by default for the single-target lift tasks. Use `trim_hold=False` to include the complete trajectory. Both modes read the same stored demonstration.

## Combine demonstrations

```python
for batch in train.iter_chunks([(0, 0), (0, 1)], steps=20, stride=20, wrist=True):
    valid = batch["mask"]
    print(batch["obs"]["language"], batch["actions"][valid].shape)
```

Use the boolean mask in the loss. Sparse camera observations are available every five ticks in the five classic suites and every 20 ticks in Contrasts. `episode.camera_steps` lists the stored indices. Requests for intermediate views need the simulator.

## Check the action clock

```sh
colors-bench replay-demo --suite Primitives-Contrasts --task-id 0 --demo-id 1 --root DATA --pixels all
```

The [replay check](replay-checks.md) executes the original commands at 20 Hz. For an action-chunk policy, choose a prediction horizon and an execution horizon separately. The [policy adapter](../examples/chunk_policy.py) queues commands and resets the queue at the next episode. State the execution horizon when reporting results.

## 中文说明

七维控制命令与动作前的观测对齐。每秒的第一帧对应接下来的 20 步。终态没有对应动作，损失只统计 `mask` 为真的位置。单目标抓起任务默认保留举起后的一秒保持段，传入 `trim_hold=False` 可读取完整时长。相机采样率和策略实际执行的步数分别报告。
