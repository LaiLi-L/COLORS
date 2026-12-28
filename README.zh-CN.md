<h1 align="center"><img src="docs/wordmark.svg" width="270" alt="COLORS"></h1>

<p align="center"><strong>Compositional Learning of Object Relations and Sequences</strong><br>
机器人桌面操作基准，评测按语言选物、组合属性和执行多步指令的能力。<br>6 套基准　·　7,640 条示教　·　3 套独立诊断</p>

<p align="center">
<a href="README.md">English</a>　·　<a href="https://laili-l.github.io/COLORS/">官网</a>　·　<a href="docs/matched.md">配对实验</a>　·　<a href="#快速开始">快速开始</a>　·　<a href="#套件与分区">套件</a>　·　<a href="docs/dataset.md">示教</a>　·　<a href="docs/evaluation.md">评测</a>　·　<a href="docs/README.md">文档</a>　·　<a href="https://laili-l.github.io/COLORS/downloads/COLORS-Studio-Web.html">Studio Beta</a>　·　<a href="https://github.com/LaiLi-L/COLORS/releases/tag/v1.0.0">下载 1.0</a>
</p>

<!-- matched-heading -->

## Primitives-Contrasts <img align="middle" src="docs/demos/colors_matched-tag.svg" width="132" height="30" alt="2.6 moderate"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/demos/colors_matched-axes.svg" width="306" height="48" alt="Color 1.0, Shape 4.5, Space 1.0, Op. 2.4, Seq. 1.0, Count 1.0"></a><br clear="right">

**同图换词，原句换位**　`colors_matched`　·　1,440 个已见组合回合　·　1,440 个留出组合回合

两台相机记录同一个初态。把指令里的红色改为蓝色，机器人会改抓哪个方块？保持指令不变再轮换物体的位置，还能选对吗？

[![红色方块与蓝色方块的配对示教](docs/demos/colors_matched.jpg)](docs/demos/colors_matched.mp4)

[▶ 播放双视角对照](docs/demos/colors_matched.mp4)　·　[数据读取](docs/matched.md)　·　[协议](protocols/matched-1.0.md)　·　[配对评测](docs/paired-evaluation.md)

<!-- /matched-heading -->

<!-- cubes-heading -->

## Cubes-Colors <img align="middle" src="docs/easy.svg" width="98" height="30" alt="1.2 easy"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/cube-axes.svg" width="306" height="48" alt="Color 1.6, Shape 1.0, Space 1.0, Op. 1.0, Seq. 1.0, Count 1.0"></a><br clear="right">

<!-- /cubes-heading -->

**按颜色抓取**　`CUBES-COLORS`　·　20 个组合　·　60 个测试回合　·　1,000 条示教　·　[六轴评分](protocols/generator-0.3.md#综合难度系数)

同一张桌面，三条指令只换一个颜色词。机械臂需要抓起指定颜色的方块，稳定举持 1 秒。

| Pick up the **red** cube and hold it. | Pick up the **green** cube and hold it. | Pick up the **blue** cube and hold it. |
| :---: | :---: | :---: |
| <a href="docs/cubes/pick-ea0a6d635209339c/clip.mp4"><img src="docs/cubes/pick-ea0a6d635209339c/hold.jpg" width="282" height="188" alt="抓起红色方块"></a> | <a href="docs/cubes/pick-ec9c1559c3dfb3a9/clip.mp4"><img src="docs/cubes/pick-ec9c1559c3dfb3a9/hold.jpg" width="282" height="188" alt="抓起绿色方块"></a> | <a href="docs/cubes/pick-d02d91d65000870e/clip.mp4"><img src="docs/cubes/pick-d02d91d65000870e/hold.jpg" width="282" height="188" alt="抓起蓝色方块"></a> |

点击图片播放 MuJoCo 脚本专家演示。

[换位后抓红色](docs/cubes/pick-296af647b030b9b1/clip.mp4)　·　[同步对照回放](docs/cubes/index.html)　·　[策略相机首帧](docs/cubes/pick-ea0a6d635209339c/input.png)

<!-- suite-cards -->

## Primitives-Color&Shape <img align="middle" src="docs/demos/colors_pairs-tag.svg" width="132" height="30" alt="2.4 moderate"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/demos/colors_pairs-axes.svg" width="306" height="48" alt="Color 1.0, Shape 4.1, Space 1.0, Op. 2.4, Seq. 1.0, Count 1.0"></a><br clear="right">

**颜色与形状**　`colors_pairs`　·　60 个测试回合

在同色异形、同形异色的干扰物中选出指定组合。

[![颜色与形状双相机示教](docs/demos/colors_pairs.jpg)](docs/demos/colors_pairs.mp4)

[▶ 播放示教](docs/demos/colors_pairs.mp4)　·　[六轴评分](protocols/generator-0.3.md#套件级评分)

## Primitives-Color&Shape&Space <img align="middle" src="docs/demos/colors_core-tag.svg" width="132" height="30" alt="2.8 moderate"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/demos/colors_core-axes.svg" width="306" height="48" alt="Color 3.6, Shape 4.2, Space 1.0, Op. 2.4, Seq. 1.0, Count 1.0"></a><br clear="right">

**颜色、形状与方位**　`colors_core`　·　540 个测试回合

根据深浅和形状选物，再移到指定位置。测试覆盖远、中、近三档明暗干扰。

[![颜色、形状与方位双相机示教](docs/demos/colors_core.jpg)](docs/demos/colors_core.mp4)

[▶ 播放示教](docs/demos/colors_core.mp4)　·　[六轴评分](protocols/generator-0.3.md#套件级评分)

## Primitives-Order <img align="middle" src="docs/demos/colors_order_language-tag.svg" width="98" height="30" alt="3.2 hard"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/demos/colors_order_language-axes.svg" width="306" height="48" alt="Color 2.0, Shape 1.0, Space 1.0, Op. 3.0, Seq. 5.0, Count 4.0"></a><br clear="right">

**动作顺序**　`colors_order_language`　·　36 个测试回合

四个物体的落点固定，改变操作顺序，逐步核对执行过程。

[![动作顺序双相机示教](docs/demos/colors_order_language.jpg)](docs/demos/colors_order_language.mp4)

[▶ 播放示教](docs/demos/colors_order_language.mp4)　·　[六轴评分](protocols/generator-0.3.md#套件级评分)

## Primitives-Length <img align="middle" src="docs/demos/colors_length-tag.svg" width="98" height="30" alt="3.0 hard"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/demos/colors_length-axes.svg" width="306" height="48" alt="Color 2.0, Shape 1.0, Space 1.0, Op. 3.0, Seq. 4.5, Count 3.5"></a><br clear="right">

**序列长度**　`colors_length`　·　48 个测试回合

从一至两步训练迁移到三至四步测试。视频展示两步训练示教。

[![序列长度双相机示教](docs/demos/colors_length.jpg)](docs/demos/colors_length.mp4)

[▶ 播放示教](docs/demos/colors_length.mp4)　·　[六轴评分](protocols/generator-0.3.md#套件级评分)

<!-- /suite-cards -->

## 快速开始

[**下载 v1.0.0 入门包**](https://github.com/LaiLi-L/COLORS/releases/download/v1.0.0/COLORS-Quickstart-1.0.0.zip)，内含发布时的 Studio Beta、四份可导入的任务集、一条完整训练示教和 Python 读取脚本。想在电脑上使用最新编辑器，可从[官网下载离线版](https://laili-l.github.io/COLORS/#studio)。需要仿真时请[从源码安装](docs/getting-started.md#从源码安装)。

**一个场景，八条指令**　[在线对照](https://laili-l.github.io/COLORS/recordings.html#study=control)或下载 [7.7 MB 离线体验包](https://laili-l.github.io/COLORS/downloads/COLORS-One-Scene.zip)，解压后用桌面浏览器打开 `index.html`。每次只改颜色、形状或放置目标中的一项，在 Studio Beta 中编辑任务，或用 STL、STEP 和 1:1 摆放图布置实物场景。

**查看实录**　[实录库](https://laili-l.github.io/COLORS/recordings.html)收录 188 条双机位示教。可同步查看桌面与腕部画面、逐步检查 20 Hz 控制轨迹，或下载一条带 Python 读取脚本的 [HDF5 完整示例](https://laili-l.github.io/COLORS/downloads/samples/colors_matched-sample.zip)。

**只换一个词**　[打开一景八问的训练场景](https://laili-l.github.io/COLORS/recordings.html#study=control)，从红蓝方块开始。选择「颜色」「形状」或「放置目标」即可在同一帧对照单个变化。可下载对齐的双轨迹 CSV，或将八题 JSON 直接导入 Studio。

[下载完整场景 · 7.2 MB](https://laili-l.github.io/COLORS/downloads/samples/colors_matched-control-8.zip) · [用 NumPy 和 h5py 读取八条示教](docs/scene-sample.md#中文说明)

**Studio Beta**　打开[网页版](https://laili-l.github.io/COLORS/downloads/COLORS-Studio-Web.html)或[下载离线版](https://laili-l.github.io/COLORS/#studio)。在「任务库」选择套件，点「编辑副本」即可移动物体、调整颜色和形状、修改动作。也可以从[同一场景的八条指令](https://laili-l.github.io/COLORS/recordings.html#study=control)点「用 Studio 打开全部八题」，选择[「任务清单 → 转为可编辑副本」](docs/studio.md#中文说明)。导出 JSON 后可在本机运行整套任务。

**复现实物场景**　在 [Studio 网页版](https://laili-l.github.io/COLORS/downloads/COLORS-Studio-Web.html)点「下载道具」，按当前场景、我的任务集或整套套件备料。选「当前场景 → 1:1 定位纸」，用 A4 或 Letter 纸按 100% 打印，先核对第一页的 100 毫米标尺。[Cubes-Colors STL](docs/downloads/props/CUBES-COLORS-stl.zip) · [Cubes-Colors STEP](docs/downloads/props/CUBES-COLORS-step.zip) · [尺寸与摆放](docs/studio.md#实物道具)

**批量出题**　从新会话进入「任务库 → Cubes-Colors → 编辑全部 20 题」，点击「任务清单 → 全选 → 所有目标 × 四种动作 → 应用」，再选「导出整套」。生成的 240 题共用 20 个初态，每个初态对应 3 个目标、4 种动作。注册任务的编号保持不变。[任务集使用说明](docs/studio.md#中文说明)

**浏览题库**　Cubes-Colors 的套件 ID 为 `CUBES-COLORS`。建议使用新的 Python 3.11 环境。[安装指南](docs/getting-started.md) · [源码包](https://github.com/LaiLi-L/COLORS/releases/download/v1.0.0/COLORS-Source-1.0.0.zip)

```sh
python -m pip install "https://github.com/LaiLi-L/COLORS/releases/download/v1.0.0/colors_bench-1.0.0-py3-none-any.whl"
colors-bench list --series all
colors-bench compare --axis color
colors-bench check-catalog
colors-bench task --suite CUBES-COLORS --task-id 0 --variant green --out green.json
```

将 `green.json` 导入 Studio，或用 `colors.load_task("green.json")` 取得同一条指令。题号从 0 开始，在各自分区内编号。查看全部命令用 `colors-bench --help-all`。运行 `python -m examples.quickstart` 可列出六套基准的评测回合数。

```python
import colors

suite = colors.load("CUBES-COLORS")
task = suite[0].for_color("green")
print(suite.n_tasks, task.language)  # 20  Pick up the green cube and hold it.
print(colors.describe("colors_pairs").splits)
```

**运行仿真**　按[安装说明](docs/getting-started.md)准备 Python 3.11 环境。Windows 用户也可安装 [uv](https://docs.astral.sh/uv/) 后运行 `.\setup.ps1`，再激活 `.venv`。

```sh
python -m pip install ".[sim]"
colors-bench demo --suite CUBES-COLORS --task-id 0
colors-bench studio --open
```

## 套件与分区

套件名由交互物体和测评特质组成。Python 和命令行使用表中的 ID。

| 套件与 ID | 检验内容 | 训练任务 | 示教 | 验证 | 主测 |
| --- | --- | ---: | ---: | ---: | --- |
| Primitives-Contrasts<br>`colors_matched` | 同一初态下改变颜色、形状、目的地，或固定指令换位 | 120 | 6,000 | 120 | 已见 1,440，留出 1,440 |
| Cubes-Colors<br>`CUBES-COLORS` | 六色选三，同图换色词，抓起并保持 | 20 | 1,000 | — | 20 × 3 条指令 |
| Primitives-Color&Shape<br>`colors_pairs` | 留出颜色与形状配对，训练目标与干扰物均按配对划分 | 180 | 180 | 60 | 分布内 60，留出 60 |
| Primitives-Color&Shape&Space<br>`colors_core` | 颜色、形状与空间关系形成新三元组，控制明暗干扰 | 180 | 180 | 60 | 分布内 540，留出 540 |
| Primitives-Order<br>`colors_order_language` | 目标终态相同，四步操作的先后顺序不同 | 12 | 120 | 12 | 已见 36，留出 36 |
| Primitives-Length<br>`colors_length` | 一至两步训练，三至四步外推 | 16 | 160 | 16 | 短序列 16，长序列 48 |

训练与验证按任务条目计数，主测按执行回合计数。Cubes-Colors 的训练与测试共用 [20 个三色组合](docs/tasks.md)，每组色序固定，初始坐标在两个水平方向各随机扰动 ±10 mm。其余套件的留出规则见[套件设计](docs/benchmark-roadmap.md)。

**配对对照**　Cubes-Colors 固定指令与坐标，互换目标和干扰块的颜色，共 20 对，用来区分按颜色和按位置抓取。Primitives-Order 保持操作顺序，改变指令中提到物体的先后，共 72 对。

**独立诊断**　三个 `diagnostic` 分区分别测同图四问 `colors_questions`（40 题）、目标方位 `colors_compass`（10 题）和移动后指代堆叠 `colors_twins`（3 题）。

## 按需读取示教

**配对系列**　从 [v1.0.0](https://github.com/LaiLi-L/COLORS/releases/tag/v1.0.0) 按题下载。120 条指令各有 50 条示教，均保存 20 Hz 控制和状态、1 Hz 双相机实帧和终帧。每条指令的第 0 条示教还自带 20 Hz 全帧。其他示教支持按原始状态重渲染。[读取与导出](docs/matched.md) · [同初态训练](docs/sampling.md)

**经典系列**　五套共 1,640 条脚本专家示教，按 20 Hz 同步记录桌面和腕部画面。安装 `data` 依赖，按训练任务编号即可下载对应的 HDF5 分片，无需登录。也可在 [Release](https://github.com/LaiLi-L/COLORS/releases/tag/v0.3.0) 手动取文件，再用 `--source` 指定本地目录。

```sh
python -m pip install "colors-bench[data] @ https://github.com/LaiLi-L/COLORS/releases/download/v1.0.0/colors_bench-1.0.0-py3-none-any.whl"
colors-bench fetch --suite colors_matched --task-id 0
colors-bench demos --suite colors_matched --task-id 0 --verify
colors-bench fetch --suite CUBES-COLORS --task-id 0 --dry-run
colors-bench fetch --suite CUBES-COLORS --task-id 0
colors-bench demos --suite CUBES-COLORS --task-id 0 --verify
```

```python
import colors

suite = colors.load("CUBES-COLORS", split="train")
demo = suite.get_demo(0, 49, wrist=True)
print(demo["obs"]["language"], demo["actions"].shape)
print(suite.get_demo_task(0, 49).language)
```

按回合读取指令和初态。每个动作与执行前的观测配对，末帧单独保存。[数据格式](docs/dataset.md)和[读取示例](examples/read_demos.py)给出双相机与时间窗口的用法。安装 `sim` 后可用 `colors-bench replay-demo --suite CUBES-COLORS --task-id 0 --demo-id 49` 从记录的初态回放。

[PyTorch 示例](docs/action-chunks.md#中文说明)可直接读取六套基准的 HDF5 文件，按动作块对齐起始画面，并标记末段的补齐位置。

使用当前源码，可[跳过图像解码查看机器人状态](docs/dataset.md#按时间窗口读取)。在 Cubes-Colors 上还可选择[稳定夹持一秒的训练片段](docs/action-chunks.md#中文说明)。

## 接入评测

策略实现 `reset()` 和 `act(obs)`。每步仅接收固定相机 RGB、机器人本体状态与英文指令。用 `colors.evaluate(task, policy)` 调试单题，用 `colors.evaluate_suite("colors_pairs", policy, out="runs/pairs", policy_id="checkpoint-01")` 执行冻结清单，支持中断后重验与续跑。[评测指南](docs/evaluation.md)说明分母、严格判分、异常处理和独立复核。

用[配对评测示例](docs/paired-evaluation.md#中文摘要)比较两个策略在同一批场景上的得分变化，按布局整块重采样，保留块内全部问题和换位。

合并多个套件训练时，用 [`colors-bench check-mix`](docs/benchmark-roadmap.md#合并训练集前先查重) 检查留出组合。例如，`colors_core` 的训练场景包含 `colors_pairs` 留出的全部 6 种颜色与形状配对。

## 相关项目

仿真复用 [robosuite](https://github.com/ARISE-Initiative/robosuite) 和 [MuJoCo](https://github.com/google-deepmind/mujoco)，任务索引参考 [LIBERO](https://github.com/Lifelong-Robot-Learning/LIBERO)。

## 许可

代码采用 [MIT](LICENSE) 许可。自制训练示教与数据索引采用 [CC BY 4.0](DATA-LICENSE.md) 许可。
