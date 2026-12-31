# Replay and verification

[中文说明](#中文说明) · [Training data](classic-training.md) · [Evaluation protocol](../protocols/matched-1.0.md)

## Change the destination

Open [two demonstrations of the red cube](https://laili-l.github.io/COLORS/recordings.html#study=control&task=4&with=3&step=55&view=desk). At step 55 the gripper starts closing on the same object. Press play to see the paths diverge as the robot moves toward the platform or the front right of the marker.

To check the original arrays, extract the [offline kit](https://laili-l.github.io/COLORS/downloads/COLORS-One-Scene.zip) beside your source checkout and point `--scene` at the folder containing `scene.hdf5` and `tasks.json`. Run the examples from the current source tree.

```sh
python -m pip install -e ".[data]"
python -m examples.check_resets --scene ../One-Scene
```

The [checker](../examples/check_resets.py) binds each instruction to its published task and demonstration. It compares both initial RGB images, the 18 robot measurements and the first close step. The eight prompts give four destination pairs. Within each pair, every command up to and including the first close must match, and later commands must differ.


## Replay the controls

Install the [simulation extra](installation.md#install-from-the-release), then fetch and replay a revised tray placement.

```sh
colors-bench fetch --suite Primitives-Contrasts --task-id 9 --demo-id 1 --root DATA
colors-bench demos --suite Primitives-Contrasts --task-id 9 --demo-id 1 --root DATA --verify
colors-bench replay-demo --suite Primitives-Contrasts --task-id 9 --demo-id 1 --root DATA --pixels all
```

A fresh MuJoCo environment starts at the recorded layout and receives the saved seven-dimensional commands at 20 Hz. The evaluator checks the first object grasped and the suite’s success condition. Use both indices to identify a particular reset.

| Check | Interpretation |
| --- | --- |
| SHA-256 | All bytes match the published shard. |
| `strict` | The replay satisfies the process and terminal criteria. |
| `proprio_match` | Robot observations agree with the recording. |
| `cameras` | Measured agreement at recorded timestamps for both views. |

Pixel values can differ across renderers. Use `--exact` to require matching robot states, simulator states and checked pixels. Use `--pixels all` to check every stored camera pair.

## Collection checks

The [training kit](https://github.com/LaiLi-L/COLORS/releases/download/v1.2.0/COLORS-Training-1.2.0.zip) includes `DATA_FILES.csv` and `VALIDATION.json`. The [collection guide](classic-training.md#independent-replay) describes the fixed replay sample, retry coverage and camera comparisons. For a local copy of all six suites, run `python -m examples.verify_training --root DATA` from the extracted kit.

## 中文说明

下载、读取和回放命令使用同一套任务与示教编号。文件校验逐字节核对 SHA-256，回放在新建环境中执行记录的动作。分别查看严格任务成功、本体状态一致性和相机像素差异。`--pixels all` 比较全部已存相机帧，`--exact` 要求所查画面和状态精确一致。完整数据的抽样复核范围见[采集与回放说明](classic-training.zh-CN.md)。
