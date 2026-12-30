# 训练示教

This guide describes data edition 1.0. For 1.2, see [training data](classic-training.md) and [training protocols](training-protocols.md).

本页说明数据版 1.0。数据版 1.2 请看[示教读取](classic-training.zh-CN.md)和[训练协议](training-protocols.zh-CN.md)。

[配对系列的双频相机与控制步](matched.md) · [经典系列的时间窗口与同图采样](sampling.md)

[安装](getting-started.md) · [套件与分区](benchmark-roadmap.md) · [读取示例](../examples/read_demos.py) · [接入评测](evaluation.md)

## 选择数据

六套基准共 7,640 条训练示教，由读取仿真状态的 Panda 脚本专家采集。每条示教记录英文指令和初始状态。示教与索引采用 [CC BY 4.0](../DATA-LICENSE.md) 许可。

[Primitives-Contrasts](matched.md) 的 [1.0 数据包](https://github.com/LaiLi-L/COLORS/releases/tag/v1.0.0) 包含 120 个 HDF5 文件，每条训练指令 50 条示教，共 6,000 条、1,200,000 个控制步。使用 `matched-index.json` 校验分片。动作和状态均为 20 Hz。每题的第 0 条示教存储双相机 20 Hz 全帧，其他 49 条存储每秒画面和终帧，支持从保存的模拟器状态渲染其余帧。

按题下载会自动安装索引。使用 `--all` 可下载完整配对系列，约 5.17 GB。首次体验可打开[实录库](recordings.html#suite=colors_matched)或下载[单条示教与读取脚本](https://laili-l.github.io/COLORS/downloads/samples/colors_matched-sample.zip)。

```sh
colors-bench fetch --suite colors_matched --task-id 0
colors-bench demos --suite colors_matched --task-id 0 --verify
```

## 经典系列

五套经典基准共 1,640 条双相机示教，包含 424,000 个控制步，按任务分成 66 个 HDF5 文件。下表和下载命令使用经典系列的公开数据。

| 套件 | 训练任务 × 每题轨迹 | 回合数 | 控制步 | 文件名与分片 |
| --- | ---: | ---: | ---: | --- |
| `CUBES-COLORS` | 20 × 50 | 1,000 | 200,000 | `cubes_00_demo.hdf5` 至 `19`，一题一份 |
| `colors_pairs` | 180 × 1 | 180 | 36,000 | `colors_pairs_00_demo.hdf5` 至 `08`，每份 20 题 |
| `colors_core` | 180 × 1 | 180 | 36,000 | `colors_core_00_demo.hdf5` 至 `08`，每份 20 题 |
| `colors_order_language` | 12 × 10 | 120 | 96,000 | `colors_order_language_00_demo.hdf5` 至 `11`，一题一份 |
| `colors_length` | 16 × 10 | 160 | 56,000 | `colors_length_00_demo.hdf5` 至 `15`，一题一份 |

Cubes-Colors 每个任务包含三种目标颜色。默认目标有 16 条示教，另外两个目标各有 17 条。训练时读取每条示教的语言字段。顺序和长度套件各有 10 个训练布局，各指令在每个布局执行一次。

## 按任务下载

安装 `data` 或 `sim` 依赖后，在项目目录执行以下命令。`fetch` 通过 HTTPS 直接下载公开分片，无需登录。

```sh
colors-bench fetch --suite colors_pairs --task-id 21 --dry-run
colors-bench fetch --suite colors_pairs --task-id 21
colors-bench demos --suite colors_pairs --task-id 21 --verify
```

例中的任务 21 位于编号 01 的分片，包含训练任务 20 至 39。将 `--task-id 21` 改为 `--all` 可下载整个套件。`--dry-run` 在本地列出所需文件和传输量。下载时按块校验 SHA-256，中断后重跑同一命令即可续传。需要通过 [GitHub CLI](https://cli.github.com/) 取数时，可设置环境变量 `COLORS_DOWNLOAD=gh`。

也可从 [Release](https://github.com/LaiLi-L/COLORS/releases/tag/v0.3.0) 下载目标 HDF5，运行 `colors-bench fetch --suite colors_pairs --task-id 21 --source ./downloads` 从本地导入。两种方式都会写入所需的索引。数据目录默认为 `runs/demonstrations`。可用环境变量 `COLORS_DATA`、命令行参数 `--root` 或 Python 参数 `root=` 指定目录。手动放置文件时，Cubes-Colors 配套使用 `index.json`，其余四套使用 `demonstrations.json`。

## 读取一条示教

```python
import colors

s = colors.load("colors_pairs", split="train")
print(s.get_task_demonstration(21))
print(s.demo_groups(21))  # ('data/demo_1',)
d = s.get_demo(21, 0, wrist=True)
t = s.get_demo_task(21, 0)
assert d["obs"]["language"] == t.language
print(d["obs"]["rgb"].shape, d["actions"].shape)
```

任务和示教都从 0 编号。`get_task_init_states` 返回任务目录中的初态。`get_demo_task(task_id, demo_id)` 返回该条示教实际使用的指令与布局。`s.demos(task_id)` 逐条读取同一任务的示教，传入 `wrist=True` 可增加腕部图像和末端位姿。

## 按时间窗口读取

主分支源码提供三种读取方式。六套训练数据共用相同的时间定义，所有下标从 0 开始。

| 用途 | 调用 | 返回内容 |
| --- | --- | --- |
| 只看动作与机器人状态 | `episode.trajectory(0, 80)` | 前 80 个动作、时间戳、本体和末端位姿，跳过图像解码 |
| 每秒一次决策 | `episode.decisions(wrist=True)` | 每秒起点的双机位实帧、对应状态和随后 20 个动作 |
| 逐步查看画面 | `episode.read(0, 8, wrist=True)` | 前 8 个控制时刻的状态、双机位画面和动作。配对系列缺失的画面由 `sim` 重建 |

在命令行使用 `python -m examples.read_demos --suite colors_pairs --task-id 21 --controls-only` 查看首次闭爪指令的时刻。将最后一个参数换为 `--decisions --wrist` 可查看双机位动作块。[Python 示例](action-chunks.md#read-controls-or-decisions-without-pytorch)

按控制步读取 `[start, stop)`，第 0 步就是发出第一个动作前的观测。打开时校验分片一次，随后按需解码选中的图像。时间沿用原回合的秒数，返回的动作保持原值。可用同一个句柄读若干段，也可顺序读完整回合。

```python
with s.open_demo(21, 0) as episode:
    first = episode.read(0, 8, wrist=True)
    assert first["time"][0] == 0 and "terminal" not in first
    seen = 0
    for part in episode.windows(32, wrist=True):
        seen += len(part["actions"])
        assert ("terminal" in part) == (seen == len(episode))
    assert seen == len(episode) == 200
```

`windows` 按回合返回连续、互不重叠的窗口。上例最后一段有 8 步，补齐到固定长度时用掩码标记有效步。最后一个窗口额外返回末帧，末帧无对应动作。每个工作进程在自己的上下文内打开文件。

完整示例可执行 `python -m examples.read_demos --suite colors_pairs --task-id 21 --window 32 --wrist`。训练时按回合切分窗口，所有窗口都保留原始时间戳。

主分支的同一脚本可读取六套示教。运行 `python -m examples.read_demos --suite colors_matched --task-id 0 --demo-id 1` 读取原始相机时刻与后续 20 步动作。安装仿真依赖后，加 `--render --window 32` 可读取逐帧观测并保留末尾 8 步。另见 [PyTorch 动作块与策略接入](action-chunks.md#中文说明)。

## HDF5 字段

下表列出经典系列的稠密图像和各套件共用的控制、时间与机器人状态。Primitives-Contrasts 使用 [单独的相机时间表](matched.md)，可通过 `episode.camera_steps` 查询实帧对应的控制步，最后一个编号为末态。

每个分片包含若干 `/data/demo_i` 组。组号相对于文件，使用 `suite.demo_groups(task_id)` 查询对应关系。组属性 `language`、`episode_id`、`num_samples` 分别给出英文指令、回合 ID 和控制步数 T。

| 组内路径 | 形状 | 含义 |
| --- | --- | --- |
| `obs/agentview_rgb`、`obs/eye_in_hand_rgb` | 各 T × 224 × 224 × 3 | 桌面与腕部相机，正向 RGB，uint8 |
| `obs/joint_states`、`obs/gripper_states` | T × 7、T × 2 | 臂关节位置和双指位置 |
| `obs/ee_pos`、`obs/ee_ori`、`obs/ee_states` | T × 3、T × 3、T × 6 | 末端位置、轴角和二者拼接 |
| `robot_states`、`obs/proprio` | T × 8、T × 18 | 末端位姿与双指位置、九关节位置与速度 |
| `actions`、`time` | T × 7、T | OSC_POSE 增量和夹爪控制、动作前的时间（秒） |
| `rewards`、`dones` | 各 T | 末步为 1，其余为 0 |
| `terminal` | 单帧 | 最后一个动作之后的两路图像、本体及末端位姿 |

控制频率为 20 Hz。`obs[t]` 对应执行 `actions[t]` 前的观测。七维动作依次为三维平移、三维旋转和夹爪控制，正值闭爪。`terminal` 单独保存，训练样本只取有对应动作的观测。

## 对接双相机策略

Cubes-Colors 提供 [OpenPI 数据适配器](../colors/openpi.py)，按回合读取桌面图像、腕部图像、八维机器人状态、指令和动作。

```python
from colors.openpi import training_episodes

demo = next(training_episodes(0))
print(demo["prompt"], demo["observation/state"].shape)  # (200, 8)
```

## 回放与校验

[示教核对方法与分套统计](replay-checks.md#中文说明)包含同一初态的双机位画面、抓取阶段的控制命令以及验证和评测布局的交叉检查。

安装 `sim` 后，运行以下命令从示教初态重放全部动作。

```sh
colors-bench replay-demo --suite colors_pairs --task-id 21 --demo-id 0
colors-bench replay-demo --suite colors_pairs --task-id 21 --pixels all --exact
```

默认检查每步本体状态，并比较两路相机的首帧、中间帧和末帧。`--pixels all` 对比所有帧，`--pixels none` 跳过图像对比。`--exact` 要求本体最大绝对误差不超过 1e−9，选中的图像逐像素一致。
