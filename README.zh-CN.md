<h1 align="center"><img src="docs/wordmark.svg" width="270" alt="COLORS"></h1>

<p align="center"><strong>Compositional Learning of Object Relations and Sequences</strong><br>
机器人桌面操作基准，评测按语言选物、组合属性和执行多步指令的能力。<br>5 套基准　·　1,640 条双相机示教　·　3 套独立诊断</p>

<p align="center">
<a href="README.md">English</a>　·　<a href="#快速开始">快速开始</a>　·　<a href="#套件与分区">套件</a>　·　<a href="docs/dataset.md">示教</a>　·　<a href="docs/evaluation.md">评测</a>　·　<a href="docs/README.md">文档</a>　·　<a href="https://github.com/LaiLi-L/COLORS/releases/tag/v0.3.0">Release</a>
</p>

<!-- cubes-heading -->

## Cubes-Colors <img src="docs/easy.svg" width="76" height="18" alt="1.2 easy"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/cube-axes.svg" width="306" height="48" alt="Color 1.6, Shape 1.0, Space 1.0, Op. 1.0, Seq. 1.0, Count 1.0"></a><br clear="right">

<!-- /cubes-heading -->

**按颜色抓取**　`CUBES-COLORS`　·　20 个组合　·　60 个测试回合　·　1,000 条示教　·　[六轴评分](protocols/generator-0.3.md#综合难度系数)

同一张桌面，三条指令只换一个颜色词。机械臂需要抓起指定颜色的方块，稳定举持 1 秒。

| Pick up the **red** cube and hold it. | Pick up the **green** cube and hold it. | Pick up the **blue** cube and hold it. |
| :---: | :---: | :---: |
| <a href="docs/cubes/pick-ea0a6d635209339c/clip.mp4"><img src="docs/cubes/pick-ea0a6d635209339c/hold.jpg" width="282" height="188" alt="抓起红色方块"></a> | <a href="docs/cubes/pick-ec9c1559c3dfb3a9/clip.mp4"><img src="docs/cubes/pick-ec9c1559c3dfb3a9/hold.jpg" width="282" height="188" alt="抓起绿色方块"></a> | <a href="docs/cubes/pick-d02d91d65000870e/clip.mp4"><img src="docs/cubes/pick-d02d91d65000870e/hold.jpg" width="282" height="188" alt="抓起蓝色方块"></a> |

点击图片播放 MuJoCo 脚本专家演示。

[换位后抓红色](docs/cubes/pick-296af647b030b9b1/clip.mp4)　·　[同步对照回放](docs/cubes/index.html)　·　[策略相机首帧](docs/cubes/pick-ea0a6d635209339c/input.png)

<!-- suite-cards -->

## Primitives-Color&Shape <img src="docs/demos/colors_pairs-tag.svg" width="102" height="18" alt="2.4 moderate"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/demos/colors_pairs-axes.svg" width="306" height="48" alt="Color 1.0, Shape 4.1, Space 1.0, Op. 2.4, Seq. 1.0, Count 1.0"></a><br clear="right">

**颜色与形状**　`colors_pairs`　·　60 个测试回合

在同色异形、同形异色的干扰物中选出指定组合。

[![颜色与形状双相机示教](docs/demos/colors_pairs.jpg)](docs/demos/colors_pairs.mp4)

[▶ 播放示教](docs/demos/colors_pairs.mp4)　·　[六轴评分](protocols/generator-0.3.md#套件级评分)

## Primitives-Color&Shape&Space <img src="docs/demos/colors_core-tag.svg" width="102" height="18" alt="2.8 moderate"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/demos/colors_core-axes.svg" width="306" height="48" alt="Color 3.6, Shape 4.2, Space 1.0, Op. 2.4, Seq. 1.0, Count 1.0"></a><br clear="right">

**颜色、形状与方位**　`colors_core`　·　540 个测试回合

根据深浅和形状选物，再移到指定位置。测试覆盖远、中、近三档明暗干扰。

[![颜色、形状与方位双相机示教](docs/demos/colors_core.jpg)](docs/demos/colors_core.mp4)

[▶ 播放示教](docs/demos/colors_core.mp4)　·　[六轴评分](protocols/generator-0.3.md#套件级评分)

## Primitives-Order <img src="docs/demos/colors_order_language-tag.svg" width="102" height="18" alt="3.2 hard"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/demos/colors_order_language-axes.svg" width="306" height="48" alt="Color 2.0, Shape 1.0, Space 1.0, Op. 3.0, Seq. 5.0, Count 4.0"></a><br clear="right">

**动作顺序**　`colors_order_language`　·　36 个测试回合

四个物体的落点固定，改变操作顺序，逐步核对执行过程。

[![动作顺序双相机示教](docs/demos/colors_order_language.jpg)](docs/demos/colors_order_language.mp4)

[▶ 播放示教](docs/demos/colors_order_language.mp4)　·　[六轴评分](protocols/generator-0.3.md#套件级评分)

## Primitives-Length <img src="docs/demos/colors_length-tag.svg" width="102" height="18" alt="3.0 hard"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/demos/colors_length-axes.svg" width="306" height="48" alt="Color 2.0, Shape 1.0, Space 1.0, Op. 3.0, Seq. 4.5, Count 3.5"></a><br clear="right">

**序列长度**　`colors_length`　·　48 个测试回合

从一至两步训练迁移到三至四步测试。视频展示两步训练示教。

[![序列长度双相机示教](docs/demos/colors_length.jpg)](docs/demos/colors_length.mp4)

[▶ 播放示教](docs/demos/colors_length.mp4)　·　[六轴评分](protocols/generator-0.3.md#套件级评分)

<!-- /suite-cards -->

## 快速开始

**离线体验**　下载并解压[源码包](https://github.com/LaiLi-L/COLORS/releases/download/v0.3.0/COLORS-Source-v0.3.0.zip)，打开 [项目首页](docs/index.html) 对照同一场景下的三次抓取，或查看交换颜色后的抓取轨迹。也可以单独下载 [Studio](https://github.com/LaiLi-L/COLORS/releases/download/v0.3.0/COLORS-Studio-0.3.0.html)，浏览任务、编辑 1 到 5 个方块并导出配置。

**浏览题库**　Cubes-Colors 的套件 ID 为 `CUBES-COLORS`。在项目根目录运行以下命令。

```sh
python -m pip install .
colors-bench list
colors-bench check-catalog
colors-bench task --suite CUBES-COLORS --task-id 0 --variant green --out green.json
```

将 `green.json` 导入 Studio，或用 `colors.load_task("green.json")` 取得同一条指令。题号从 0 开始，在各自分区内编号。查看全部命令用 `colors-bench --help-all`。运行 `python -m examples.quickstart` 可列出五套基准的评测回合数。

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
| Cubes-Colors<br>`CUBES-COLORS` | 六色选三，同图换色词，抓起并保持 | 20 | 1,000 | — | 20 × 3 条指令 |
| Primitives-Color&Shape<br>`colors_pairs` | 留出颜色与形状配对，训练目标与干扰物均按配对划分 | 180 | 180 | 60 | 分布内 60，留出 60 |
| Primitives-Color&Shape&Space<br>`colors_core` | 颜色、形状与空间关系形成新三元组，控制明暗干扰 | 180 | 180 | 60 | 分布内 540，留出 540 |
| Primitives-Order<br>`colors_order_language` | 目标终态相同，四步操作的先后顺序不同 | 12 | 120 | 12 | 已见 36，留出 36 |
| Primitives-Length<br>`colors_length` | 一至两步训练，三至四步外推 | 16 | 160 | 16 | 短序列 16，长序列 48 |

训练与验证按任务条目计数，主测按执行回合计数。Cubes-Colors 的训练与测试共用 [20 个三色组合](docs/tasks.md)，每组色序固定，初始坐标在两个水平方向各随机扰动 ±10 mm。其余四套的留出规则见[套件设计](docs/benchmark-roadmap.md)。

**配对对照**　Cubes-Colors 固定指令与坐标，互换目标和干扰块的颜色，共 20 对，用来区分按颜色和按位置抓取。Primitives-Order 保持操作顺序，改变指令中提到物体的先后，共 72 对。

**独立诊断**　三个 `diagnostic` 分区分别测同图四问 `colors_questions`（40 题）、目标方位 `colors_compass`（10 题）和移动后指代堆叠 `colors_twins`（3 题）。

## 按需读取示教

五套共 1,640 条脚本专家示教，按 20 Hz 同步记录桌面和腕部画面。安装 `data` 依赖，按训练任务编号即可下载对应的 HDF5 分片，无需登录。也可在 [Release](https://github.com/LaiLi-L/COLORS/releases/tag/v0.3.0) 手动取文件，再用 `--source` 指定本地目录。

```sh
python -m pip install ".[data]"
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

## 接入评测

策略实现 `reset()` 和 `act(obs)`。每步仅接收固定相机 RGB、机器人本体状态与英文指令。用 `colors.evaluate(task, policy)` 调试单题，用 `colors.evaluate_suite("colors_pairs", policy, out="runs/pairs", policy_id="checkpoint-01")` 执行冻结清单，支持中断后重验与续跑。[评测指南](docs/evaluation.md)说明分母、严格判分、异常处理和独立复核。

合并多个套件训练时，用 [`colors-bench check-mix`](docs/benchmark-roadmap.md#合并训练集前先查重) 检查留出组合。例如，`colors_core` 的训练场景包含 `colors_pairs` 留出的全部 6 种颜色与形状配对。

## 相关项目

仿真复用 [robosuite](https://github.com/ARISE-Initiative/robosuite) 和 [MuJoCo](https://github.com/google-deepmind/mujoco)，任务索引参考 [LIBERO](https://github.com/Lifelong-Robot-Learning/LIBERO)。

## 许可

代码采用 [MIT](LICENSE) 许可。自制训练示教与数据索引采用 [CC BY 4.0](DATA-LICENSE.md) 许可。
