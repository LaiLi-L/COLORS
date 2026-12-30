<h1 align="center"><img src="docs/wordmark.svg" width="270" alt="COLORS"></h1>

<p align="center">
<strong>Compositional Learning of Object Relations and Sequences</strong><br>
A tabletop manipulation benchmark for language-guided object selection and action sequences.<br>
6 benchmark suites · 7,640 demonstrations · 3 diagnostic suites
</p>

<p align="center">
<a href="https://laili-l.github.io/COLORS/">Project page</a>　·　<a href="#quickstart">Quickstart</a>　·　<a href="#suites-and-splits">Suites</a>　·　<a href="#demonstrations">Data</a>　·　<a href="#evaluation">Evaluation</a>　·　<a href="https://laili-l.github.io/COLORS/downloads/COLORS-Studio-Web.html">Studio Beta</a>　·　<a href="https://laili-l.github.io/COLORS/#leaderboard">Leaderboard</a>　·　<a href="https://github.com/LaiLi-L/COLORS/releases/tag/v1.1.0">Download 1.1</a>　·　<a href="README.zh-CN.md">简体中文</a>
</p>

<!-- matched-heading -->

## Primitives-Contrasts <img align="middle" src="docs/demos/colors_matched-tag.svg" width="132" height="30" alt="2.6 moderate"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/demos/colors_matched-axes.svg" width="306" height="48" alt="Color 1.0, Shape 4.5, Space 1.0, Op. 2.4, Seq. 1.0, Count 1.0"></a><br clear="right">

**One scene, eight instructions**　`colors_matched`　·　1,440 ID episodes and 1,440 held-out episodes

Change *red* to *blue* while keeping the scene fixed. Does the robot switch objects? Move the objects while keeping the words fixed. Does it still pick the right cube?

[![Two training demonstrations sharing the same initial image](docs/demos/colors_matched.jpg)](docs/demos/colors_matched.mp4)

[▶ Watch the paired demonstration](docs/demos/colors_matched.mp4)　·　[Read the data](docs/matched.md)　·　[Protocol](protocols/matched-1.0.md)　·　[Paired evaluation](docs/paired-evaluation.md)

<!-- /matched-heading -->

<!-- cubes-heading -->

## Cubes-Colors <img align="middle" src="docs/easy.svg" width="98" height="30" alt="1.2 easy"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/cube-axes.svg" width="306" height="48" alt="Color 1.6, Shape 1.0, Space 1.0, Op. 1.0, Seq. 1.0, Count 1.0"></a><br clear="right">

<!-- /cubes-heading -->

**Color selection**　`CUBES-COLORS`　·　20 color sets　·　60 test episodes　·　1,000 demonstrations

Change one word in the instruction and keep the initial scene fixed. The robot must pick up the requested cube and hold it for one second.

| Pick up the **red** cube and hold it. | Pick up the **green** cube and hold it. | Pick up the **blue** cube and hold it. |
| :---: | :---: | :---: |
| <a href="docs/cubes/pick-ea0a6d635209339c/clip.mp4"><img src="docs/cubes/pick-ea0a6d635209339c/hold.jpg" width="282" height="188" alt="Pick up the red cube"></a> | <a href="docs/cubes/pick-ec9c1559c3dfb3a9/clip.mp4"><img src="docs/cubes/pick-ec9c1559c3dfb3a9/hold.jpg" width="282" height="188" alt="Pick up the green cube"></a> | <a href="docs/cubes/pick-d02d91d65000870e/clip.mp4"><img src="docs/cubes/pick-d02d91d65000870e/hold.jpg" width="282" height="188" alt="Pick up the blue cube"></a> |

Click a frame to watch the scripted expert in MuJoCo. In the [color swap](docs/cubes/pick-296af647b030b9b1/clip.mp4), the instruction still says *red*, but the red cube has moved to a different slot.

[Camera input](docs/cubes/pick-ea0a6d635209339c/input.png)　·　[Task list](docs/tasks.md)　·　[Side-by-side replay](docs/cubes/index.html)

<!-- suite-cards -->

## Primitives-Color&Shape <img align="middle" src="docs/demos/colors_pairs-tag.svg" width="132" height="30" alt="2.4 moderate"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/demos/colors_pairs-axes.svg" width="306" height="48" alt="Color 1.0, Shape 4.1, Space 1.0, Op. 2.4, Seq. 1.0, Count 1.0"></a><br clear="right">

**Color and shape**　`colors_pairs`　·　60 held-out episodes

Select an object by two attributes. One distractor shares its color and another shares its shape.

[![Color and shape demonstration from the table and wrist cameras](docs/demos/colors_pairs.jpg)](docs/demos/colors_pairs.mp4)

[▶ Watch demonstration](docs/demos/colors_pairs.mp4)　·　[Difficulty](protocols/generator-0.3.md#套件级评分)

## Primitives-Color&Shape&Space <img align="middle" src="docs/demos/colors_core-tag.svg" width="132" height="30" alt="2.8 moderate"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/demos/colors_core-axes.svg" width="306" height="48" alt="Color 3.6, Shape 4.2, Space 1.0, Op. 2.4, Seq. 1.0, Count 1.0"></a><br clear="right">

**Color, shape and space**　`colors_core`　·　540 held-out episodes

Choose an object by shade and shape, then place it at the requested destination. The test varies the contrast between the target and a distractor across three levels.

[![Color, shape and space demonstration from the table and wrist cameras](docs/demos/colors_core.jpg)](docs/demos/colors_core.mp4)

[▶ Watch demonstration](docs/demos/colors_core.mp4)　·　[Difficulty](protocols/generator-0.3.md#套件级评分)

## Primitives-Order <img align="middle" src="docs/demos/colors_order_language-tag.svg" width="98" height="30" alt="3.2 hard"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/demos/colors_order_language-axes.svg" width="306" height="48" alt="Color 2.0, Shape 1.0, Space 1.0, Op. 3.0, Seq. 5.0, Count 4.0"></a><br clear="right">

**Action order**　`colors_order_language`　·　36 held-out episodes

Move four objects to fixed destinations in the requested order. Different instructions lead to the same final arrangement.

[![Action order demonstration from the table and wrist cameras](docs/demos/colors_order_language.jpg)](docs/demos/colors_order_language.mp4)

[▶ Watch demonstration](docs/demos/colors_order_language.mp4)　·　[Difficulty](protocols/generator-0.3.md#套件级评分)

## Primitives-Length <img align="middle" src="docs/demos/colors_length-tag.svg" width="98" height="30" alt="3.0 hard"> <a href="protocols/generator-0.3.md#套件级评分"><img align="right" src="docs/demos/colors_length-axes.svg" width="306" height="48" alt="Color 2.0, Shape 1.0, Space 1.0, Op. 3.0, Seq. 4.5, Count 3.5"></a><br clear="right">

**Sequence length**　`colors_length`　·　48 held-out episodes

Train on one or two actions and evaluate on sequences of three or four. This demonstration shows a two-step training task.

[![Sequence length demonstration from the table and wrist cameras](docs/demos/colors_length.jpg)](docs/demos/colors_length.mp4)

[▶ Watch demonstration](docs/demos/colors_length.mp4)　·　[Difficulty](protocols/generator-0.3.md#套件级评分)

<!-- /suite-cards -->

## Quickstart

[**Compare two instructions**](https://laili-l.github.io/COLORS/recordings.html#study=control) at the first grasp. Both runs start from the same image. Choose **Color**, **Shape** or **Destination** to change one part of the instruction. Switch to the wrist camera or step through the controls with ← and →.

| Get started | What to open |
| --- | --- |
| Try it offline | [One scene, eight prompts · 7.7 MB](https://laili-l.github.io/COLORS/downloads/COLORS-One-Scene.zip). Unzip and open `index.html` for the player, Studio Beta, demonstrations and printable props. |
| Read the data | [One episode](https://laili-l.github.io/COLORS/downloads/samples/colors_matched-sample.zip) or [all eight · 7.2 MB](https://laili-l.github.io/COLORS/downloads/samples/colors_matched-control-8.zip). Each download includes HDF5 and a Python reader. [Read the arrays](docs/scene-sample.md) · [Check the inputs](docs/replay-checks.md) |
| Explore more tasks | [188 recordings](https://laili-l.github.io/COLORS/recordings.html) with desk and wrist cameras, 20 Hz controls and CSV export. |
| Edit tasks | [Studio Beta](https://laili-l.github.io/COLORS/downloads/COLORS-Studio-Web.html#library). Select a suite, choose **Edit a copy** and export JSON. [Download HTML](https://laili-l.github.io/COLORS/#studio) · [Run the simulator from source](docs/installation.md#install-from-the-source-tree-with-uv) |
| Reproduce the release | [v1.0.0 quickstart kit](https://github.com/LaiLi-L/COLORS/releases/download/v1.0.0/COLORS-Quickstart-1.0.0.zip) with the release edition of Studio Beta, four task sets and a complete training episode. |

**Edit a set.** In the comparison player, choose **Open all 8 in Studio** and then [**Task list → Make editable**](docs/studio.md#edit-a-pair-or-a-whole-scene). To build 240 custom tasks from 20 cube layouts, start a new session and choose **Cubes-Colors → Edit all 20 tasks**. In **Task list**, select **All → All targets × 4 actions → Apply**, then **Export set**.

**Print a scene.** In Studio, select **Download props → Current scene → 1:1 sheet**. Print at 100% on A4 or US Letter and check the 100 mm ruler. [Cubes-Colors STL](docs/downloads/props/CUBES-COLORS-stl.zip) · [Cubes-Colors STEP](docs/downloads/props/CUBES-COLORS-step.zip) · [Dimensions and setup](docs/studio.md#printable-props)

**Explore the catalog.** Use Python 3.11 in a fresh environment. The base package includes the task registry and Studio. [Installation guide](docs/installation.md) · [Source package](https://github.com/LaiLi-L/COLORS/releases/download/v1.1.0/COLORS-Source-1.1.0.zip)

```sh
python -m pip install "https://github.com/LaiLi-L/COLORS/releases/download/v1.1.0/colors_bench-1.1.0-py3-none-any.whl"
colors-bench list --series all
colors-bench compare --axis color
colors-bench task --suite CUBES-COLORS --task-id 0 --variant green --out green.json
```

```python
import colors

suite = colors.load("CUBES-COLORS", split="test")
task = suite.get_task(0)
print(suite.n_tasks)                    # 20
print(task.for_color("green").language)  # Pick up the green cube and hold it.
```

**Run the simulator.** Install the `sim` extra for Panda control, MuJoCo rendering and demonstration playback. The [installation guide](docs/installation.md) covers Windows, Linux, WSL and macOS. From the source package, use `.\setup.ps1` on Windows or `sh setup.sh` in a POSIX shell and activate `.venv`.

```sh
colors-bench doctor --sim
colors-bench demo --config green.json
colors-bench studio --open
```

## Suites and splits

Task and demonstration IDs start at zero within each split. Use the stable ID in the Python API and CLI. The counts below distinguish training tasks, recorded demonstrations and evaluation episodes.

| Suite and ID | Train tasks | Demos | Validation tasks | Evaluation |
| --- | ---: | ---: | ---: | --- |
| Primitives-Contrasts<br>`colors_matched` | 120 | 6,000 | 120 | 1,440 in-distribution + 1,440 held-out |
| Cubes-Colors<br>`CUBES-COLORS` | 20 | 1,000 | — | 60 main + 20 color swaps |
| Primitives-Color&Shape<br>`colors_pairs` | 180 | 180 | 60 | 60 in-distribution + 60 held-out |
| Primitives-Color&Shape&Space<br>`colors_core` | 180 | 180 | 60 | 540 in-distribution + 540 held-out |
| Primitives-Order<br>`colors_order_language` | 12 | 120 | 12 | 36 seen + 36 held-out orders |
| Primitives-Length<br>`colors_length` | 16 | 160 | 16 | 16 short + 48 long sequences |

Cubes-Colors uses all 20 three-color subsets of a six-color palette. Each subset has a fixed left-to-right order. The initial positions vary by up to 10 mm along both horizontal axes. A swap exchanges two colors while keeping the geometry, starting coordinates and instruction fixed.

The three diagnostic suites test target selection in one scene (`colors_questions`), destination choice (`colors_compass`) and referring back to a moved object (`colors_twins`).

The six colored cells describe color, shape, space, operation, sequence and the number of distinct objects manipulated. The [difficulty score](protocols/generator-0.3.md#综合难度系数) is one plus the root mean square of the six levels above 1, rounded to one decimal place.

## Demonstrations

[Replay checks](docs/replay-checks.md) cover 7,640 scripted demonstrations. Start with two different destinations for the same red cube, then check camera pairs and grasp commands across the training set.

**Matched series.** [Primitives-Contrasts](https://github.com/LaiLi-L/COLORS/releases/tag/v1.0.0) provides 50 scripted demonstrations per instruction. All 6,000 have 20 Hz controls and states, 1 Hz paired camera frames and a terminal observation. Demo 0 for every instruction also stores both cameras at 20 Hz. Render additional frames from saved simulation states with the `sim` extra. [Reading and export](docs/matched.md) · [Same-scene batches](docs/sampling.md)

**Classic collection.** The [classic datasets](https://github.com/LaiLi-L/COLORS/releases/tag/v0.3.0) contain 1,640 demonstrations. The scripted Panda expert recorded 424,000 control steps at 20 Hz. Each episode contains an instruction, two synchronized RGB streams, robot state and seven-dimensional actions. Download individual training tasks over HTTPS, or replace `--task-id 0` with `--all` to fetch a suite.

```sh
python -m pip install "colors-bench[data] @ https://github.com/LaiLi-L/COLORS/releases/download/v1.1.0/colors_bench-1.1.0-py3-none-any.whl"
colors-bench fetch --suite colors_matched --task-id 0
colors-bench demos --suite colors_matched --task-id 0 --verify
colors-bench fetch --suite CUBES-COLORS --task-id 0 --dry-run
colors-bench fetch --suite CUBES-COLORS --task-id 0
colors-bench demos --suite CUBES-COLORS --task-id 0 --verify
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

The [PyTorch example](docs/action-chunks.md) reads all six suites from the original HDF5 files. It pairs each image with the next action chunk and marks padding on the final chunk.

With the current source tree, [inspect robot states without decoding images](docs/action-chunks.md#read-controls-or-decisions-without-pytorch) or [train through one second of steady holding](docs/action-chunks.md#shorten-the-hold-in-cubes-colors) on Cubes-Colors.

Choose a [training protocol](docs/training-protocols.md) before training. The [training kit](https://github.com/LaiLi-L/COLORS/releases/download/v1.1.0/COLORS-Training-1.1.0.zip) includes all 12 standard plans and a reader example. **Independent** trains on the target suite. **Joint** filters all six suites for one target and keeps complete scene groups. For Primitives-Contrasts on v1.0, Joint keeps 7,496 demonstrations and excludes all 120 held-out combinations.

```sh
colors-bench train-plan --suite colors_matched --protocol joint --edition 1.0 --out plan.json
python -m examples.protocol_training --plan plan.json --root DATA --single
```

Pass the same plan to evaluation. The [leaderboard guide](docs/leaderboard.md) covers model reports, team attribution and verification. Use [check-mix](docs/matched.md#training-coverage) to inspect exposure before filtering.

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

[Evaluation protocol](docs/evaluation.md)　·　[Paired results and intervals](docs/paired-evaluation.md#compare-two-policies-on-the-same-blocks)　·　[Cube scoring](protocols/cubes-colors-0.1.md)　·　[Custom task example](recipes/my_first_stack.yaml)

## Acknowledgments

COLORS uses [robosuite](https://github.com/ARISE-Initiative/robosuite) and [MuJoCo](https://github.com/google-deepmind/mujoco) for simulation. The suite and task APIs draw on [LIBERO](https://github.com/Lifelong-Robot-Learning/LIBERO).

## License

The code is available under the [MIT License](LICENSE). The original training demonstrations and data indexes are licensed under [CC BY 4.0](DATA-LICENSE.md).
