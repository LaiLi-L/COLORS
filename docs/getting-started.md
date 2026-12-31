# 运行 COLORS Benchmark

[English](installation.md) · [首页](../README.zh-CN.md) · [任务表](tasks.md) · [示教](dataset.md) · [配对实验](matched.md) · [评测](evaluation.md)

在 [Studio Web 的任务库](https://laili-l.github.io/COLORS/downloads/COLORS-Studio-Web.html#library)可以直接编辑九套任务的副本。离线使用时，在[官网](https://laili-l.github.io/COLORS/#studio)点「下载离线版」。要在相同的编辑器中运行仿真，请[从源码安装](#从源码安装)。v1.2.0 的 wheel 包含 Studio Beta，[快速上手包](https://github.com/LaiLi-L/COLORS/releases/download/v1.2.0/COLORS-Quickstart-1.2.0.zip)可离线打开。浏览本地项目页可打开 [index.html](index.html)，保留相邻目录。

## 训练数据 1.2

```sh
python -m pip install "colors-bench[data] @ https://github.com/LaiLi-L/COLORS/releases/download/v1.2.0/colors_bench-1.2.0-py3-none-any.whl"
colors-bench fetch --suite CUBES-COLORS --edition 1.2 --shard 0 --root DATA
```

```python
import colors

plan = colors.training_plan("CUBES-COLORS", "independent", edition="1.2")
data = plan.open(root="DATA")
scene = next(data.scene_refs())
for row in data.iter_chunks(scene, steps=20, wrist=True):
    print(row["obs"]["language"], row["actions"].shape, row["mask"].sum())
```

[训练清单](training-protocols.zh-CN.md) · [完整套件与托盘更新](classic-training.zh-CN.md) · [提交成绩](leaderboard.zh-CN.md)

按任务下载默认选择第 0 条示教所在的分片。用 `--demo-id` 可指定另一条示教。

## 选择安装范围

建议新环境用 **CPython 3.11**。基础功能需要 Python 3.10 或更新版本。数据和仿真依赖固定版本的 NumPy，建议使用 Python 3.10 至 3.12。示教文件通过[数据集入口](dataset.md)单独下载。

| 用途 | 安装范围 | 验收命令 |
|---|---|---|
| 查询任务、比较配对指令、导出离线 Studio | 基础 | `python -m colors doctor` |
| 读取 HDF5、动作和相机画面 | `data` | `python -m colors doctor --data` |
| 回放示教、运行机械臂、评测策略 | `sim` | `python -m colors doctor --data --sim` |

### 从发布页安装

在新环境运行以下命令，下载配对系列第 0 题的 50 条示教并启动 Studio。第一个分片约 43 MB。中断后可重跑同一条命令续传。

```sh
python -m pip install "colors-bench[data] @ https://github.com/LaiLi-L/COLORS/releases/download/v1.2.0/colors_bench-1.2.0-py3-none-any.whl"
colors-bench fetch --suite colors_matched --task-id 0
colors-bench demos --suite colors_matched --task-id 0 --verify
colors-bench studio --open
```

### 已下载 wheel

新建并激活一个独立环境。Windows PowerShell 中运行

```powershell
py -3.11 -m venv colors-env
.\colors-env\Scripts\Activate.ps1
```

Linux 或 macOS 中运行

```sh
python3.11 -m venv colors-env
. colors-env/bin/activate
```

进入 wheel 所在目录，从以下命令中选一条。若下载的是其他版本，请替换文件名。

```sh
python -m pip install colors_bench-1.2.0-py3-none-any.whl
python -m pip install "colors_bench-1.2.0-py3-none-any.whl[data]"
python -m pip install "colors_bench-1.2.0-py3-none-any.whl[sim]"
```

在源码目录也可以选用 `python -m pip install .`、`python -m pip install ".[data]"` 或 `python -m pip install ".[sim]"`。通过 pip 在 Windows 上安装仿真依赖后，先运行 `python -m colors doctor --prepare-windows`。这条命令会按 MuJoCo 3.2.3 安装记录核验 DLL，补齐 robosuite 1.5.1 需要的文件，保留已有文件。

## 从源码安装

在新目录获取当前源码。已有源码时直接进入项目根目录。

```sh
git clone --depth 1 https://github.com/LaiLi-L/COLORS.git
cd COLORS
```

先安装 [uv](https://docs.astral.sh/uv/)，再从项目根目录选用一行命令。安装脚本按 `uv.lock` 同步，保留已经安装的额外依赖。首次安装需要软件源或已有缓存。

| 安装范围 | Windows PowerShell | Linux 或 macOS |
|---|---|---|
| 基础 | `.\setup.ps1 -BaseOnly` | `sh setup.sh --base` |
| 只读数据 | `.\setup.ps1 -DataOnly` | `sh setup.sh --data-only` |
| 仿真和测试 | `.\setup.ps1` | `sh setup.sh` |
| Linux 或 WSL 离屏仿真 | | `sh setup.sh --headless` |

新环境默认 Python 3.11。可用 `-Python 3.12` 或 `--python 3.12` 指定版本。安装脚本会保留已有环境的 Python 次版本。需要换版本时，可通过 `UV_PROJECT_ENVIRONMENT` 指定新目录。

### Windows · PowerShell

```powershell
.\setup.ps1
.\.venv\Scripts\python.exe -m colors doctor --sim
.\.venv\Scripts\python.exe -m colors list --series all
```

默认环境下可双击 `Start COLORS Studio.cmd`。源码仿真安装已包含 DLL 准备步骤。系统临时路径含花括号时，脚本只在安装期间使用项目的 `.cache/build-temp`。下文的 `colors-bench` 可替换为本环境中的 `python -m colors`。

### Linux · 桌面

```sh
sh setup.sh
.venv/bin/python -m colors doctor --sim
sh studio.sh
```

### 无显示 Linux 或 WSL

在 Linux 终端运行。离屏安装跳过桌面输入组件 `pynput` 和 `evdev`。启动脚本默认使用系统的 EGL 与 Mesa 软件渲染。

```sh
sh setup.sh --headless --python 3.12
sh scripts/headless.sh doctor --data --sim
sh scripts/headless.sh demo --suite CUBES-COLORS --task-id 0 --seed 43 --no-video
```

若仅有 wheel，可在当前 Linux 环境直接运行 `MUJOCO_GL=egl EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 python -m colors doctor --sim`。已有其他渲染配置时，脚本保留显式设置的 `MUJOCO_GL`。需要硬件 EGL 时可设置 `LIBGL_ALWAYS_SOFTWARE=0`。

### 同一份源码跨系统使用

Windows 默认安装到 `.venv`。如果它是 POSIX 环境，Windows 会另建 `.venv-windows`。新建的 WSL 环境使用 `.venv-linux`。Linux 和 macOS 可继续使用原来的 `.venv/bin/python`，遇到 Windows 环境则分别选 `.venv-linux` 和 `.venv-macos`。系统专属目录存在时优先使用它，实际路径见安装输出。

`UV_PROJECT_ENVIRONMENT` 可指定安装目录，设置后在同一终端中运行安装和启动命令。使用已有解释器时，`COLORS_PYTHON` 优先决定桌面启动器和离屏脚本使用哪个 Python，不会触发安装。

```sh
export UV_PROJECT_ENVIRONMENT="$HOME/.venvs/colors"
sh setup.sh --headless
sh scripts/headless.sh doctor --sim
```

macOS 请选用与处理器架构匹配的 Python，先验证基础或数据功能。需要仿真时，确认固定版本的依赖提供对应平台的 wheel，再在桌面会话执行 `python -m colors doctor --sim`。本版尚无 macOS 仿真实测结果。

## 验证安装

```sh
colors-bench doctor
colors-bench list --series all
colors-bench compare --split id --task-id 0 --axis color
colors-bench check-catalog --suite colors_matched
colors-bench studio --offline studio.html
```

基础自检覆盖六套基准、三套诊断、协议、工作台资源和 25 种 STL、STEP 模型。`--data` 在内存中写入并读回压缩 HDF5、动作和 PNG。`--sim` 在独立进程中重置 Panda、渲染 224 × 224 图像，执行 200 步控制并核验 201 个状态。加 `--json` 可获得机器可读的报告。离线 Studio 请导出到新文件。

源码版自检还会显示该场景的 [MuJoCo 工作区](https://mujoco.readthedocs.io/en/3.2.3/modeling.html#memory-allocation)使用峰值和容量。每个仿真环境为接触、约束和临时计算预留 32 MiB。报告中的 `physical.peak_arena_bytes` 和 `physical.arena_bytes` 只统计这部分，电脑还需为 Python、模型、渲染和数据留出空间。

仿真演示完成后打开终端输出的 `index.html`。使用 `--no-video` 可直接查看关键帧。需要编码视频时，请安装 FFmpeg 并将其加入 PATH。用 `COLORS_TRAINING_DATA` 指向包含六个套件文件夹的数据目录。

## 选一条指令

任务编号从 0 开始，指定分区后再选题。省略分区时，`task` 和 `demo` 对六个训练套件选 `test`，对三个诊断入口选 `diagnostic`。`--demo-id` 自动指定训练分区和实录中的指令、初态。以下命令只查询任务，无需下载 HDF5。

```sh
colors-bench task --suite CUBES-COLORS --task-id 0 --variant green --out green.json
colors-bench task --suite colors_length --split test --task-id 0
colors-bench task --suite colors_order_language --split id --task-id 0 --variant paraphrase
colors-bench task --suite CUBES-COLORS --task-id 0 --demo-id 49 --json
```

把 `green.json` 导入 Studio，或安装仿真依赖后执行 `colors-bench demo --config green.json`。导出时使用新文件名。Python 可调用 `colors.load_task(colors.task_reference("colors_length", 0, split="test"))`。调用 `colors.load` 时用 `split` 选择分区。

只读任务目录无需仿真依赖。在已安装基础包的环境中执行第一段即可。

```python
import colors

suite = colors.load("CUBES-COLORS")
task = suite.get_task(0)
print(task.colors)                      # ('red', 'green', 'blue')
green = task.for_color("green")
print(green.language)                   # Pick up the green cube and hold it.
swapped = task.swap_target("green")
print(swapped.colors, swapped.language) # 红色移到中间，指令仍指定红色
```

安装仿真依赖后可重置环境。每次调用 `reset` 都会返回首帧观测和回合信息。

```python
with colors.make(green) as env:
    first, meta = env.reset(seed=43)
    moved, _ = env.reset()          # 同样的色序，下一组坐标
    same, _ = env.reset(seed=43)    # 重现第一组坐标
    obs, reward, done, truncated, info = env.step([0.0] * 6 + [-1.0])
```

第一次省略种子使用任务自带的种子。之后省略种子依次递增。指定 `seed` 可重复布局。调用 `suite.get_task_init_states(i)` 可取当前目录条目的固定初态，用 `env.reset(options={"state": state})` 恢复该条目。不要同时指定 `state` 和 `seed`。

## 使用 Studio

首次打开时界面为英文、深色主题。在右上角的 English 菜单选择“中文”，用旁边的太阳与月亮滑块切换明暗。浏览器允许本地存储时会记住选择。界面语言不影响基准的英文指令、任务编号或导出配置。按 F 聚焦场景，按 Esc 返回。网格和物体标签可单独隐藏。

在[本地首页](index.html)选择套件和任务，再按“在 Studio 中打开本题”。切到示教命令时，链接改为对应训练任务的示教 0。任务 ID 和示教 ID 都从 0 开始，与命令行和 Python 相同。链接包含版本和回合 ID，打开时会用本机任务表校验。

当前[任务库](studio.md#中文说明)收录六套基准、三套诊断。选择任一套件、分区和题号，点「编辑副本」即可修改场景。Primitives-Contrasts 的训练题可以选择 50 个示教初态之一，点「对照」可查看共享该初态的其他指令。注册配置保存协议引用、分区、题号、变体和回合 ID。CUBES-COLORS 副本支持拖拽、边长、坐标、目标颜色、初始扰动与种子。自定义 JSON 使用整数毫米。开启扰动时，编辑器设置的是锚点，仿真会按种子生成初态。将扰动设为 0 可固定位置。

本机版在浏览器连接本机 Python 进程。它可以渲染和播放新仿真，经典套件仿真预览每秒 4 帧，配对系列仿真预览每秒 20 帧。控制和判分每秒 20 步。默认地址只对本机开放。退出时在启动终端按 Ctrl+C。同一服务的 `/generator` 路径提供任务生成器。

在训练分区的“训练示教”中选择记录，查看指令和初态、复制下载命令或导出引用。选择“任务定义”可返回原任务。本机版的“播放本地示教”使用 `data` 依赖校验并读取本地 HDF5。切换桌面和腕部相机时，两路画面保持同步。夹爪数值对应当前画面之后的动作，末帧标为“无动作”。“运行脚本专家”从所选初态重新仿真并显示判分。

```sh
colors-bench studio --open
colors-bench demo --config docs/downloads/cubes.json --no-video
```

第二行是独立命令。也可以在 Python 中调用 `colors.load_task("docs/downloads/cubes.json")`。通过 wheel 安装时，将路径替换为下载的 [JSON 文件](downloads/cubes.json)路径。加载器同时核对任务编号和回合 ID。

## 自定义场景

下面用六个常用英文色名创建一个自定义场景。场景可放 1 至 5 个方块，目标色恰好出现一次。省略 `sizes` 时，方块边长默认为 40 mm。

```python
import colors

task = colors.CubeTask(
    colors=("orange", "blue", "green", "red", "purple"),
    target_color="red",
    positions=((-0.22, 0.06), (-0.11, 0.06), (0, 0.06), (0.11, 0.06), (0.22, 0.06)),
    sizes=(0.036, 0.040, 0.044, 0.040, 0.038),
    jitter=0.005,
)
with colors.make(task) as env:
    obs, _ = env.reset(seed=43)
    print(obs["language"])
```

坐标、边长和扰动幅度均以米计。x 正向向右，y 正向远离观察者。边长范围为 32 至 48 mm。`jitter=0` 固定坐标。构造器会检查工作区和抓取间距。自定义布局的可抓性需单独测量。

## 接入自己的策略

```python
# policy.reset() 清除跨回合状态
# policy.act(obs) 返回一个长度为 7 的动作
verdict = colors.evaluate(green, policy)
report = colors.evaluate_cubes(policy)
print(report["main"], report["same_image"], report["swap_check"])
```

完整评测在每个回合前重置策略，并以可复现的顺序混排 80 条指令。策略只能使用 [公开观测](dataset.md)。报告按标准清单顺序返回，逐回合结果在 `report["rows"]` 中。自定义 `seed` 用来检查其他布局，记录结果时须注明种子。

[评测指南](evaluation.md)介绍整套运行、中断续跑和分组计分。
