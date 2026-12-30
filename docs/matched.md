# Primitives-Contrasts

[Protocol](../protocols/matched-1.0.md) · [Paired scores](paired-evaluation.md) · [中文说明](#中文说明)

What does the robot do when only *red* becomes *blue*? Both demonstrations below start from the same image. Each object has a distractor of the same color and a distractor of the same shape.

[![Two synchronized demonstrations with the red and blue cubes](demos/colors_matched.jpg)](demos/colors_matched.mp4)

**[Try all eight training prompts](https://laili-l.github.io/COLORS/recordings.html#study=control)**. The player opens at the first close command. Click **Shape** to substitute a rectangular block for the cube, or **Destination** to change where it goes. The other two factors and the control step stay fixed. Use ← and → to inspect the adjacent frames.

### Reproduce the scene

Extract the [offline kit · 7.7 MB](https://laili-l.github.io/COLORS/downloads/COLORS-One-Scene.zip) and open `index.html` in a desktop browser. It includes Studio Beta, the comparison player, the eight demonstrations and printable layouts. [Check the initial images and grasp commands](replay-checks.md#change-the-destination) from the source tree.

[Download the scene · 7.2 MB](https://laili-l.github.io/COLORS/downloads/samples/colors_matched-control-8.zip) for eight HDF5 episodes, videos, a Studio task set and a [standalone reader](scene-sample.md). For batches from full training shards, see [PyTorch action chunks](action-chunks.md).

The eight prompts use a fully crossed training layout. All eight combinations occur in training. The ID and held-out evaluation scenes use the split defined in the [protocol](../protocols/matched-1.0.md). The player renders the intervening 20 Hz frames from simulator states between the recorded 1 Hz camera pairs.

| Object | Raised platform | Front right of the marker |
| --- | --- | --- |
| Red cube | Task 4, demo 26 | Task 3, demo 27 |
| Red rectangular block | Task 14, demo 26 | Task 13, demo 27 |
| Blue cube | Task 44, demo 26 | Task 43, demo 27 |
| Blue rectangular block | Task 54, demo 26 | Task 53, demo 27 |

**Paired CSV** contains both tool positions, jaw openings and gripper commands for each shared control step. Distances are in millimeters and use the displayed coordinates rounded to 0.1 mm. The last observation of a completed episode has an empty command.

Select **Open both in Studio** or **Open all 8 in Studio** to [edit the set together](studio.md#edit-a-pair-or-a-whole-scene). **All 8 tasks** downloads the exact demonstration references, including the demo number, for offline Studio or Python.

```python
import colors

tasks = colors.load_task_set("colors_matched-control-8.json")
assert len(tasks) == 8 and all(t.objects == tasks[0].objects for t in tasks)
for task in tasks:
    print(task.language)
```

## Training coverage

[Explore Primitives-Contrasts](https://laili-l.github.io/COLORS/?suite=colors_matched#benchmark) or [compare two destinations at the first close](https://laili-l.github.io/COLORS/recordings.html#study=control&task=4&with=3&step=55&view=desk). Six colors × four shapes × ten destinations give 240 instructions. Training includes 120 of them, with 50 demonstrations each. The other 120 are held out. Every pair of attributes occurs on both sides of the split.

The same 6,000 demonstrations can be counted by reset. On 780 layouts the expert answers four prompts each. On 360 more it answers all eight. For every training instruction the target appears in each of the four slots 12 or 13 times.

[Independent](training-protocols.md) uses this suite alone. Joint retains 16,952 demonstrations in edition 1.2 or 7,496 in edition 1.0. Both Joint plans exclude every held-out Contrasts command. The table shows how many held-out instructions would enter training if you added complete training splits from other suites. Each distinct color, shape and destination triple counts once, irrespective of layout.

| Training splits | Seen in training | Still held out |
| --- | ---: | ---: |
| Primitives-Contrasts alone | 0 | 120 |
| Add Primitives-Color&Shape | 70 | 50 |
| Add Primitives-Color&Shape&Space instead | 74 | 46 |
| All six benchmarks | 101 | 19 |

Run this check before downloading demonstrations. Add `--json` for the individual training and evaluation references.

```sh
colors-bench check-mix --suite colors_matched --train colors_matched --fail-on-overlap
colors-bench check-mix --suite colors_matched --train colors_matched CUBES-COLORS colors_pairs colors_core colors_order_language colors_length
```

## Inspect a controlled pair

Install with `python -m pip install .` from the source package. This example needs no simulator or recordings.

```python
import colors

task = colors.load("colors_matched", split="id")[0]
other = colors.compare(task, "color")
assert task.objects == other.objects
print(task.language)
print(other.language)

moved = colors.compare(task, "position")
assert moved.language == task.language
assert moved.objects != task.objects
```

Use `color`, `shape`, `space` or `position` as the comparison axis. In [Studio Beta](https://laili-l.github.io/COLORS/downloads/COLORS-Studio-Web.html#library), select **Primitives-Contrasts** and the same split and task ID as in Python. **Seen** corresponds to `id` and **Held out** to `test`. Click **Compare** beside the instruction to open that task as A. Export A or B as JSON and pass the file to `colors.load_task`. For training recordings, **Compare → Training data** shows all four or eight prompts for the selected start.

```sh
colors-bench list --series all
colors-bench compare --split id --task-id 0 --axis space
colors-bench task --suite colors_matched --split test --task-id 0 --out task.json
colors-bench check-catalog --suite colors_matched
```

## Read the data

The 6,000 training demonstrations cover 1,140 initial scenes. Each scene carries four or eight instructions with identical reset states and initial camera views. The [collection protocol](../protocols/matched-1.0.md) specifies the pre-grasp motion, alignment and tilt checks applied to each demonstration.

Install the [data package](installation.md#install-from-the-release) and run the commands below. Each [release shard](https://github.com/LaiLi-L/COLORS/releases/tag/v1.0.0) holds 50 demonstrations for one training instruction. The CLI downloads `matched-index.json` and checks SHA-256 hashes. Repeating a command resumes an interrupted transfer. The first task takes about 43 MB. All 120 shards together take 5.17 GB.

```sh
colors-bench fetch --suite colors_matched --task-id 0 --root data
colors-bench demos --suite colors_matched --task-id 0 --root data --verify
```

Use `--all` in place of `--task-id 0` to fetch the complete suite. An explicit `root` takes precedence over `COLORS_MATCHED_DATA` and `COLORS_DATA`. The [gallery](recordings.html#suite=colors_matched) shows demo 0 for every instruction.

```python
import colors

train = colors.load("colors_matched", split="train")
with train.open_demo(0, 1, root="data") as demo:
    batch = demo.decisions(wrist=True)
    print(batch["obs"]["language"])
    print(batch["obs"]["rgb"].shape)        # (10, 224, 224, 3)
    print(batch["obs"]["wrist_rgb"].shape)  # (10, 224, 224, 3)
    print(batch["actions"].shape)           # (10, 20, 7)
    trajectory = demo.trajectory()
    print(trajectory["obs"]["proprio"].shape)  # (200, 18)
```

Each ten-second trajectory contains 200 seven-dimensional OSC pose and gripper actions. At each integer second from 0 to 9, the recorded observations precede that second’s 20 controls. The extra frame at 10 seconds is the terminal state. For example, the image at 4 seconds precedes action 80 and its chunk covers actions 80 through 99. No terminal frame is used as an action label.

| Stored in each file | Per task | Camera times | Access |
| --- | ---: | --- | --- |
| Controls, simulation state, robot state | 50 trajectories | 20 Hz control clock | `trajectory()` for policy inputs and actions |
| Table and wrist keyframes | 50 trajectories | 0, 1, …, 10 seconds | `decisions(wrist=True)` |
| Additional dense table and wrist frames | Demo 0 | Every 50 ms, including terminal | `read(wrist=True)` |

With `python -m pip install ".[sim]"`, `read(start, stop, wrist=True)` reconstructs missing camera ticks from the saved joint and object state in an isolated MuJoCo world. Each view uses the same 480 × 320 camera and 224 × 224 letterboxing as the evaluation API. Existing camera ticks come from the file. No interpolation or repeated keyframes are used. On a data-only installation use demo 0 for dense windows or `decisions()` on any demo.

```sh
colors-bench demos --suite colors_matched --root data --task-id 0 --verify
colors-bench replay-demo --suite colors_matched --root data --task-id 0 --demo-id 1 --pixels all
colors-bench materialize --root data --task-id 0 --demo-id 1 --out dense.hdf5
```

`materialize` exports one dense trajectory to `data/demo_0` in a new HDF5 file. The group attributes retain the source task and demonstration numbers. `replay-demo --pixels all` checks every **stored** camera pair against an independent action replay. On demo 0 that means 201 pairs. On the other demos it means 11 pairs.

## Paired training batches

Fetch the four shards in the first shared scene before reading the batch. For larger runs, use `colors-bench fetch --suite colors_matched --all --root data`.

```python
from colors import fetch_demos
from colors.matched_data import decision_batch, iter_decisions, same_scene

refs = same_scene(0, 0)  # all (task_id, demo_id) references for this reset
for task_id, _ in refs:
    fetch_demos("colors_matched", task_id, root="data")
rows = decision_batch(0, 0, root="data")
for row in rows:
    print(row["obs"]["language"])

for batch in iter_decisions(0, root="data"):
    assert batch["actions"].shape == (10, 20, 7)
```

A scene spans several task files. `decision_batch` checks the shared initial images and robot state. `iter_decisions` verifies a task file once and streams its 50 demonstrations. To reproduce the video, compare task 4 and task 44 at demonstration 26. Both use scene `grid-train-control-003-00-a00-r0`.

## Storage layout

Every shard has a `data` group with `demo_0` through `demo_49`. Each demo stores `actions`, `time`, `dones`, `rewards`, `robot_states`, `states`, `obs`, `terminal` and `cameras`. `cameras/step` gives the exact integer control indices for `agentview_rgb` and `eye_in_hand_rgb`. Only demo 0 also has the dense image datasets under `obs` and `terminal`. `states` contains simulator time, 37 positions and 33 velocities. Keep it, group metadata and episode IDs outside the policy. Only images, language and the selected robot observations belong in policy inputs.

## 中文说明

[下载离线体验包](https://laili-l.github.io/COLORS/downloads/COLORS-One-Scene.zip)，解压后用桌面浏览器打开 `index.html`。也可从当前源码运行[初态与抓取检查](replay-checks.md#中文说明)，验证八题样例或完整训练集。

[打开八条训练指令的对照回放](https://laili-l.github.io/COLORS/recordings.html#study=control)。首次闭爪时，A 抓红色方块，B 抓蓝色方块。点「形状」可单独改抓长方体，点「放置目标」可单独更换落点。按 ← 和 → 逐帧查看，下载「双轨迹 CSV」比较两个末端在同一控制步的位置。点「用 Studio 打开全部八题」可[批量编辑](studio.md#同步编辑一组对照题)，点「八题 JSON」可下载原始示教引用。这八条均来自训练集，正式评测另用独立布局。

本系列把 6 种颜色、4 种几何形状和 10 个目的地组成的 240 种指令均分为训练可见和评测留出两半。训练包含 120 条语义指令，每条 50 次示教。验证集含 30 个独立布局，每个布局 4 条指令，共 120 个回合。主评测包含 360 个八问场景，每条指令执行 12 次。用 `colors.compare` 改一个词或在指令不变时轮换物体位置。

运行 `colors-bench fetch --suite colors_matched --task-id 0 --root data` 下载第 0 题，也可通过 `COLORS_MATCHED_DATA` 指定默认目录。全部示教保留 20 Hz 的动作和状态。每条指令的第 0 条示教还提供 20 Hz 双相机实帧。其余示教按 1 Hz 存双相机实帧，`decisions()` 将每对画面与随后一秒的 20 个动作对齐。安装仿真依赖后可以按原状态逐步渲染，使用 `materialize` 导出独立的双相机全帧文件。

### 训练覆盖

按初态统计，780 个布局各有 4 条指令，360 个布局各有 8 条指令，合计 6,000 条示教。每条训练指令的目标在四个位置各出现 12 或 13 次。可在[同一初态下只换落点](https://laili-l.github.io/COLORS/recordings.html#study=control&task=4&with=3&step=55&view=desk)，对照两条示教从闭爪到放置的动作。

[Independent](training-protocols.zh-CN.md) 使用本套件的训练集。Joint 在数据版 1.2 保留 16,952 条，在 1.0 保留 7,496 条，两版均排除全部留出指令。以下统计描述过滤前的交叉暴露。保持训练指令中的颜色、形状和落点不变，即使物体坐标不同，也计为同一种组合。加入 `colors_pairs` 会覆盖 120 种留出组合中的 70 种，改为加入 `colors_core` 会覆盖 74 种。合并六套训练分区后去重，共覆盖 101 种，剩下 19 种仍未见。运行[上面的两条命令](#training-coverage)可在下载前复核，附加 `--json` 可查看命中的示教和评测回合。

[查看配对评测指标](paired-evaluation.md#中文摘要)
