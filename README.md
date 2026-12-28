<h1 align="center"><img src="docs/wordmark.svg" width="270" alt="COLORS"></h1>

<p align="center">
<strong>Compositional Learning of Object Relations and Sequences</strong><br>
A tabletop manipulation benchmark for language-guided object selection and action sequences.<br>
5 benchmark suites · 1,640 dual-camera demonstrations · 3 diagnostic suites
</p>

<p align="center">
<a href="#quickstart">Quickstart</a>　·　<a href="#suites-and-splits">Suites</a>　·　<a href="#demonstrations">Data</a>　·　<a href="#evaluation">Evaluation</a>　·　<a href="https://github.com/LaiLi-L/COLORS/releases/download/v0.3.0/COLORS-Studio-0.3.0.html">Studio</a>　·　<a href="https://github.com/LaiLi-L/COLORS/releases/tag/v0.3.0">Release</a>　·　<a href="README.zh-CN.md">简体中文</a>
</p>

<!-- cubes-heading -->

## Cubes-Colors <img src="docs/easy.svg" width="76" height="18" alt="1.2 easy"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/cube-axes.svg" width="306" height="48" alt="Color 1.6, Shape 1.0, Space 1.0, Op. 1.0, Seq. 1.0, Count 1.0"></a><br clear="right">

<!-- /cubes-heading -->

**Color selection**　`CUBES-COLORS`　·　20 color sets　·　60 test episodes　·　1,000 demonstrations

Change one word in the instruction and keep the initial scene fixed. The robot must pick up the requested cube and hold it for one second.

| Pick up the **red** cube and hold it. | Pick up the **green** cube and hold it. | Pick up the **blue** cube and hold it. |
| :---: | :---: | :---: |
| <a href="docs/cubes/pick-ea0a6d635209339c/clip.mp4"><img src="docs/cubes/pick-ea0a6d635209339c/hold.jpg" width="282" height="188" alt="Pick up the red cube"></a> | <a href="docs/cubes/pick-ec9c1559c3dfb3a9/clip.mp4"><img src="docs/cubes/pick-ec9c1559c3dfb3a9/hold.jpg" width="282" height="188" alt="Pick up the green cube"></a> | <a href="docs/cubes/pick-d02d91d65000870e/clip.mp4"><img src="docs/cubes/pick-d02d91d65000870e/hold.jpg" width="282" height="188" alt="Pick up the blue cube"></a> |

Click a frame to watch the scripted expert in MuJoCo. In the [color swap](docs/cubes/pick-296af647b030b9b1/clip.mp4), the instruction still says *red*, but the red cube has moved to a different slot.

[Camera input](docs/cubes/pick-ea0a6d635209339c/input.png)　·　[Task list](docs/tasks.md)　·　[Side-by-side replay](docs/cubes/index.html)

<!-- suite-cards -->

## Primitives-Color&Shape <img src="docs/demos/colors_pairs-tag.svg" width="102" height="18" alt="2.4 moderate"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/demos/colors_pairs-axes.svg" width="306" height="48" alt="Color 1.0, Shape 4.1, Space 1.0, Op. 2.4, Seq. 1.0, Count 1.0"></a><br clear="right">

**Color and shape**　`colors_pairs`　·　60 held-out episodes

Select an object by two attributes. One distractor shares its color and another shares its shape.

[![Color and shape demonstration from the table and wrist cameras](docs/demos/colors_pairs.jpg)](docs/demos/colors_pairs.mp4)

[▶ Watch demonstration](docs/demos/colors_pairs.mp4)　·　[Difficulty](protocols/generator-0.3.md#套件级评分)

## Primitives-Color&Shape&Space <img src="docs/demos/colors_core-tag.svg" width="102" height="18" alt="2.8 moderate"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/demos/colors_core-axes.svg" width="306" height="48" alt="Color 3.6, Shape 4.2, Space 1.0, Op. 2.4, Seq. 1.0, Count 1.0"></a><br clear="right">

**Color, shape and space**　`colors_core`　·　540 held-out episodes

Choose an object by shade and shape, then place it at the requested destination. The test varies the contrast between the target and a distractor across three levels.

[![Color, shape and space demonstration from the table and wrist cameras](docs/demos/colors_core.jpg)](docs/demos/colors_core.mp4)

[▶ Watch demonstration](docs/demos/colors_core.mp4)　·　[Difficulty](protocols/generator-0.3.md#套件级评分)

## Primitives-Order <img src="docs/demos/colors_order_language-tag.svg" width="102" height="18" alt="3.2 hard"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/demos/colors_order_language-axes.svg" width="306" height="48" alt="Color 2.0, Shape 1.0, Space 1.0, Op. 3.0, Seq. 5.0, Count 4.0"></a><br clear="right">

**Action order**　`colors_order_language`　·　36 held-out episodes

Move four objects to fixed destinations in the requested order. Different instructions lead to the same final arrangement.

[![Action order demonstration from the table and wrist cameras](docs/demos/colors_order_language.jpg)](docs/demos/colors_order_language.mp4)

[▶ Watch demonstration](docs/demos/colors_order_language.mp4)　·　[Difficulty](protocols/generator-0.3.md#套件级评分)

## Primitives-Length <img src="docs/demos/colors_length-tag.svg" width="102" height="18" alt="3.0 hard"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/demos/colors_length-axes.svg" width="306" height="48" alt="Color 2.0, Shape 1.0, Space 1.0, Op. 3.0, Seq. 4.5, Count 3.5"></a><br clear="right">

**Sequence length**　`colors_length`　·　48 held-out episodes

Train on one or two actions and evaluate on sequences of three or four. This demonstration shows a two-step training task.

[![Sequence length demonstration from the table and wrist cameras](docs/demos/colors_length.jpg)](docs/demos/colors_length.mp4)

[▶ Watch demonstration](docs/demos/colors_length.mp4)　·　[Difficulty](protocols/generator-0.3.md#套件级评分)

<!-- /suite-cards -->

## Quickstart

**Try Studio.** Download [COLORS Studio](https://github.com/LaiLi-L/COLORS/releases/download/v0.3.0/COLORS-Studio-0.3.0.html) and open the HTML file in a browser. Browse all eight suites, edit up to five cubes and export a task as JSON. Switch between English and Chinese or light and dark themes in the toolbar.

**Explore the task catalog.** Use Python 3.11 in a fresh environment. Choose the [source package](https://github.com/LaiLi-L/COLORS/releases/download/v0.3.0/COLORS-Source-v0.3.0.zip) or clone the repository. The base installation includes task definitions, split checks and the offline editor.

```sh
git clone https://github.com/LaiLi-L/COLORS.git
cd COLORS
python -m pip install .
colors-bench list
colors-bench task --suite CUBES-COLORS --task-id 0 --variant green --out green.json
```

```python
import colors

suite = colors.load("CUBES-COLORS", split="test")
task = suite.get_task(0)
print(suite.n_tasks)                    # 20
print(task.for_color("green").language)  # Pick up the green cube and hold it.
```

**Run the simulator.** Install the `sim` extra for Panda control, MuJoCo rendering and demonstration playback. On Windows, install [uv](https://docs.astral.sh/uv/), run `.\setup.ps1` and activate `.venv`. On Linux, run `python -m pip install ".[sim]"`. For headless Linux, see the [EGL setup](docs/getting-started.md#无显示-linux-或-wsl).

```sh
colors-bench doctor --sim
colors-bench demo --config green.json
colors-bench studio --open
```

## Suites and splits

Task and demonstration IDs start at zero within each split. Use the stable ID in the Python API and CLI. The counts below distinguish training tasks, recorded demonstrations and evaluation episodes.

| Suite and ID | Train tasks | Demos | Validation tasks | Evaluation |
| --- | ---: | ---: | ---: | --- |
| Cubes-Colors<br>`CUBES-COLORS` | 20 | 1,000 | — | 60 main + 20 color swaps |
| Primitives-Color&Shape<br>`colors_pairs` | 180 | 180 | 60 | 60 in-distribution + 60 held-out |
| Primitives-Color&Shape&Space<br>`colors_core` | 180 | 180 | 60 | 540 in-distribution + 540 held-out |
| Primitives-Order<br>`colors_order_language` | 12 | 120 | 12 | 36 seen + 36 held-out orders |
| Primitives-Length<br>`colors_length` | 16 | 160 | 16 | 16 short + 48 long sequences |

Cubes-Colors uses all 20 three-color subsets of a six-color palette. Each subset has a fixed left-to-right order. The initial positions vary by up to 10 mm along both horizontal axes. A swap exchanges two colors while keeping the geometry, starting coordinates and instruction fixed.

The three diagnostic suites test target selection in one scene (`colors_questions`), destination choice (`colors_compass`) and referring back to a moved object (`colors_twins`).

The six colored cells describe color, shape, space, operation, sequence and the number of distinct objects manipulated. The [difficulty score](protocols/generator-0.3.md#综合难度系数) is one plus the root mean square of the six levels above 1, rounded to one decimal place.

## Demonstrations

The scripted Panda expert recorded 424,000 control steps at 20 Hz. Each episode contains an instruction, two synchronized RGB streams, robot state and seven-dimensional actions. Download individual training tasks over HTTPS, or replace `--task-id 0` with `--all` to fetch a suite.

```sh
python -m pip install ".[data]"
colors-bench fetch --suite CUBES-COLORS --task-id 0 --dry-run
colors-bench fetch --suite CUBES-COLORS --task-id 0
colors-bench demos --suite CUBES-COLORS --task-id 0 --verify
python -m examples.read_demos --suite CUBES-COLORS --task-id 0 --window 32 --wrist
```

```python
import colors

train = colors.load("CUBES-COLORS", split="train")
demo = train.get_demo(0, 49, wrist=True)
print(demo["obs"]["language"])
print(demo["obs"]["rgb"].shape)  # (200, 224, 224, 3)
print(demo["actions"].shape)     # (200, 7)
```

Use each demonstration's instruction. A single cube scene contains demonstrations for all three colors. The observation at step `t` precedes action `t`. The final observation is stored separately in `demo["terminal"]`. See [windowed reads](examples/read_demos.py) and the [HDF5 schema](docs/dataset.md#hdf5-字段).

Before mixing training suites, check whether another suite exposes held-out combinations.

```sh
colors-bench check-mix --suite colors_pairs --train colors_pairs colors_core
```

## Evaluation

Implement `policy.reset()` and `policy.act(obs)`. At 20 Hz, the policy receives `rgb` (224 × 224 × 3), `proprio` (nine joint positions and their velocities) and `language`. Return seven values in [−1, 1] for translation, rotation and gripper control. A positive gripper command closes the fingers.

With the `sim` extra installed and your policy loaded, try one training task before running an evaluation.

```python
import colors

train = colors.load("colors_pairs", split="train")
print(colors.evaluate(train.get_task(0), policy))

report = colors.evaluate_suite(
    "colors_pairs", policy, out="runs/pairs", policy_id="checkpoint-01"
)
print(report["groups"]["test"]["strict_rate"])
```

Strict success requires both the correct action sequence and the final goal. Report each suite separately. To resume a run, pass `resume=True` with the same policy ID and output directory. Run `colors-bench check-evaluation runs/pairs` to regrade the saved trajectories.

[Evaluation protocol](docs/evaluation.md)　·　[Cube scoring](protocols/cubes-colors-0.1.md)　·　[Custom task example](recipes/my_first_stack.yaml)

## Acknowledgments

COLORS uses [robosuite](https://github.com/ARISE-Initiative/robosuite) and [MuJoCo](https://github.com/google-deepmind/mujoco) for simulation. The suite and task APIs draw on [LIBERO](https://github.com/Lifelong-Robot-Learning/LIBERO).

## License

The code is available under the [MIT License](LICENSE). The original training demonstrations and data indexes are licensed under [CC BY 4.0](DATA-LICENSE.md).
