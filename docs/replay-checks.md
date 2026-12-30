# Checking the demonstrations

This page covers data edition 1.0. See [training data 1.2](classic-training.md) for the new collection and [training plans](training-protocols.md) for both editions.

本页对应数据版 1.0。另见[数据版 1.2](classic-training.zh-CN.md)和[两版训练协议](training-protocols.zh-CN.md)。

[中文说明](#中文说明) · [Training data](dataset.md) · [Evaluation protocol](../protocols/matched-1.0.md)

## Change the destination

Open [two demonstrations of the red cube](https://laili-l.github.io/COLORS/recordings.html#study=control&task=4&with=3&step=55&view=desk). At step 55 the gripper starts closing on the same object. Press play to see the paths diverge as the robot moves toward the platform or the front right of the marker.

To check the original arrays, extract the [offline kit](https://laili-l.github.io/COLORS/downloads/COLORS-One-Scene.zip) beside your source checkout and point `--scene` at the folder containing `scene.hdf5` and `tasks.json`. Run the examples from the current source tree.

```sh
python -m pip install -e ".[data]"
python -m examples.check_resets --scene ../One-Scene
```

The [checker](../examples/check_resets.py) binds each instruction to its published task and demonstration. It compares both initial RGB images, the 18 robot measurements and the first close step. The eight prompts give four destination pairs. Within each pair, every command up to and including the first close must match, and later commands must differ.

## Check all training scenes

For the complete Primitives-Contrasts collection, set `--root` to the directory with all 120 task files. Use `--dry-run` on the fetch command to preview the download size.

```sh
colors-bench fetch --suite colors_matched --all --root data
python -m examples.check_resets --root data
colors-bench check-catalog --suite colors_matched
```

The 6,000 demonstrations share 1,140 initial layouts. The 780 four-prompt layouts give each target one instruction. The 360 eight-prompt layouts give each target two destinations, yielding 1,440 controlled pairs. Each of the four target slots occurs 1,500 times. The first close command falls between steps 49 and 62, counting from zero.

With the [simulator installed](installation.md), add `--render-splits` to compare the recorded training images with fresh initial views from each evaluation partition.

```sh
python -m examples.check_resets --root data --render-splits
```

| Partition | Distinct initial camera pairs | Also found in training |
| --- | ---: | ---: |
| Validation | 30 | 0 |
| In distribution (ID) | 240 | 0 |
| Held-out combinations | 240 | 0 |

ID and held-out combinations share 120 layouts by design. The checker matches the two camera views by layout identifier. The image comparison uses exact pixel values on the reference renderer. The catalog check separately compares object colors, shapes and coordinates rounded to millimeters.

## Replay the controls

A fresh MuJoCo environment starts at the recorded training layout. It receives the original seven-dimensional commands at 20 Hz. The evaluator checks the first object grasped and the suite's success condition. Use the task **and** demonstration indices to recover a particular reset.

```sh
colors-bench replay-demo --suite colors_matched --root data --task-id 4 --demo-id 26 --pixels all
```

### Reference replay

The table covers the scripted expert demonstrations distributed with COLORS Benchmark 1.0. Each passing replay reached the strict task goal and grasped the correct object first. [Policy evaluation](paired-evaluation.md) uses separate episodes.

| Suite ID | Files | Control steps | Passing replays |
| --- | ---: | ---: | ---: |
| `CUBES-COLORS` | 20 | 200,000 | 1,000 / 1,000 |
| `colors_pairs` | 9 | 36,000 | 180 / 180 |
| `colors_core` | 9 | 36,000 | 180 / 180 |
| `colors_order_language` | 12 | 96,000 | 120 / 120 |
| `colors_length` | 16 | 56,000 | 160 / 160 |
| `colors_matched` | 120 | 1,200,000 | 6,000 / 6,000 |
| **Total** | **186** | **1,624,000** | **7,640 / 7,640** |

On Windows with MuJoCo 3.2.3, the 18 robot measurements matched at every step and terminal observation. Primitives-Contrasts also matched all 71 stored simulator values. The [camera replay panel](../scripts/replay_matched.py) covered 709 of those 6,000 demonstrations, spanning all 120 instructions and all 50 demonstration indices. All 16,358 stored images in the panel matched pixel for pixel. Each file's SHA-256 matched the dataset index before and after control replay.

`--pixels none` runs control and state checks. The default compares both cameras at the start, midpoint and end. `--pixels all` compares every stored frame. Check the reported position and velocity errors separately from image differences when changing platforms. `--exact` requires state errors at most 1e−9 and identical checked pixels.

## 中文说明

[打开红色方块的落点对照](https://laili-l.github.io/COLORS/recordings.html#study=control&task=4&with=3&step=55&view=desk)。两条指令分别要求把红色方块放到平台上、中心标记右前方。第 55 步两边同时发出闭爪指令，此前和此步的控制完全相同。继续播放可以看到两条路径分开。

下载[离线体验包](https://laili-l.github.io/COLORS/downloads/COLORS-One-Scene.zip)后解压。在当前源码目录运行[八题检查](#change-the-destination)，把 `--scene` 指向包含 `scene.hdf5` 和 `tasks.json` 的目录。检查器逐题核对示教引用、语言、初始双相机画面、18 维机器人状态和首次闭爪时刻。四组落点对照还会检查抓取阶段的控制是否一致、后续控制是否分开。

[完整检查](#check-all-training-scenes)使用配对系列的 120 个训练分片。6,000 条示教覆盖 1,140 个初态，每个物体槽位作为目标各 1,500 次。360 个八题场景提供 1,440 组落点对照。安装仿真依赖后加 `--render-splits`，可将训练画面与验证和评测各分区的初始画面逐一比对。参考环境中，验证和两组评测均未复用训练集的初始画面对。已见组合与留出组合按协议共享 120 个布局，用于在同一画面上做指令对照。

[回放表](#reference-replay)统计六套基准的脚本专家示教。每条回放从记录的初态重新执行控制，同时检查首次抓取对象和严格任务目标。相机抽检覆盖配对系列的 709 条示教，共 16,358 张已存画面。跨平台复现时，可先用 `--pixels none` 核对动作执行与状态，再单独检查渲染差异。
