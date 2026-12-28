# 运行 COLORS Benchmark

[首页](../README.zh-CN.md) · [任务表](tasks.md) · [示教](dataset.md) · [评测](../protocols/cubes-colors-0.1.md)

浏览完整项目请本地打开 [index.html](index.html)，保留相邻目录。只需选题和编辑场景时，下载单文件 [COLORS Studio](downloads/COLORS-Studio-0.3.0.html) 后双击打开。两个入口均可离线使用。代码托管平台直接显示 HTML 源码时，请下载后再打开。

## 选择安装范围

从 [Release](https://github.com/LaiLi-L/COLORS/releases/tag/v0.3.0) 下载 wheel，在新的 Python 3.11 环境中按需选择一条命令。基础安装支持查询任务、检查目录和导出离线 Studio。`data` 增加 HDF5 读取，`sim` 包含仿真与数据功能。

```sh
python -m pip install colors_bench-0.3.0-py3-none-any.whl
python -m pip install "colors_bench-0.3.0-py3-none-any.whl[data]"
python -m pip install "colors_bench-0.3.0-py3-none-any.whl[sim]"
```

Windows 用户通过 wheel 安装仿真依赖后，先运行 `colors-bench doctor --prepare-windows`。robosuite 1.5.1 按指定路径加载 MuJoCo DLL。这个选项使用已安装的 MuJoCo 3.2.3 包，核对其安装记录并复制缺失的 DLL，保留已有文件。源码安装的 `setup.ps1` 已包含这一步。

```sh
colors-bench doctor
colors-bench list
colors-bench check-catalog
colors-bench studio --offline studio.html
```

离线文件写入新路径，避免覆盖已有版本。Python 接口和可用分区见[套件与分区](benchmark-roadmap.md)。[训练数据](dataset.md)独立提供。

## 安装仿真环境

使用项目根目录中的 `uv.lock`，先安装 [uv](https://docs.astral.sh/uv/)。首次同步需要下载依赖。仓库自带简单几何体，无需另下场景库。以下命令均从项目根目录运行。

### Windows · PowerShell

```powershell
.\setup.ps1
.\.venv\Scripts\Activate.ps1
colors-bench doctor --sim
colors-bench demo --suite CUBES-COLORS
```

`setup.ps1` 使用 Python 3.11，并在项目虚拟环境内校验 robosuite 需要的 MuJoCo DLL。系统临时路径含花括号时，脚本仅在安装期间改用项目内的 `.cache/build-temp`。已有环境可以直接调用 `.\.venv\Scripts\colors-bench.exe`，无需激活。

### Linux · 桌面

```sh
uv sync --frozen --python 3.11 --extra sim --extra test
source .venv/bin/activate
colors-bench doctor --sim
colors-bench demo --suite CUBES-COLORS
```

### 无显示 Linux 或 WSL

在与 Windows 共用的目录里，使用单独的 Linux 环境。下例需要主机提供 EGL 与 Mesa，跳过离屏模式用不到的键盘插件。

```sh
UV_PROJECT_ENVIRONMENT=.venv-linux uv sync --frozen --python 3.12 --extra sim --extra test --no-install-package pynput --no-install-package evdev
export COLORS_PYTHON=.venv-linux/bin/python
sh scripts/headless.sh doctor --sim
sh scripts/headless.sh demo --suite CUBES-COLORS --task-id 0 --seed 43 --no-video
```

自检会实际创建机器人、渲染和重置环境并执行一条控制序列。演示完成后打开终端输出的 `index.html`。缺少 FFmpeg 时保留可点击的关键帧。安装 FFmpeg 并确保命令在 PATH 中即可编码视频。不同显卡与驱动的渲染结果可能有细微差异，逐像素复核在原运行环境中进行。

## 选一条指令

任务编号从 0 开始，指定分区后再选题。省略分区时，`task` 和 `demo` 对五个训练套件选 `test`，对三个诊断入口选 `diagnostic`。`--demo-id` 自动指定训练分区和实录中的指令、初态。以下命令只查询任务，无需下载 HDF5。

```sh
colors-bench task --suite CUBES-COLORS --task-id 0 --variant green --out green.json
colors-bench task --suite colors_length --split test --task-id 0
colors-bench task --suite colors_order_language --split id --task-id 0 --variant paraphrase
colors-bench task --suite CUBES-COLORS --task-id 0 --demo-id 49 --json
```

把 `green.json` 导入 Studio，或安装仿真依赖后执行 `colors-bench demo --config green.json`。导出时使用新文件名。Python 可调用 `colors.load_task(colors.task_reference("colors_length", 0, split="test"))`。调用 `colors.load` 时用 `split` 选择分区。

只读任务目录无需仿真依赖。使用 `uv sync --frozen` 及 `uv run --frozen python` 即可执行第一段。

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

离线版支持从八个入口选择分区、题号和可用变体。正式配置保存协议引用、分区、任务号、变体和回合 ID。编辑 CUBES-COLORS 时界面会新建自定义副本，可拖动方块，修改边长、坐标、目标颜色、初始扰动与种子。自定义 JSON 使用整数毫米。开启扰动时编辑器设置的是锚点，物理初态还会应用种子。要精确固定位置，将扰动设为 0。

本机版在浏览器连接本机 Python 进程。它可以渲染和播放新仿真，预览每秒 4 帧，实际控制和判分每秒 20 步。默认地址只对本机开放。退出时在启动终端按 Ctrl+C。同一服务的 `/generator` 路径提供任务生成器。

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
