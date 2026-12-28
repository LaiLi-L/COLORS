# COLORS Studio Beta

[Open Studio Web](https://laili-l.github.io/COLORS/downloads/COLORS-Studio-Web.html) · [Offline editor](downloads/COLORS-Studio-Web.html) · [中文说明](#中文说明)

## Edit tasks across suites

For the current editor, [open the task library](https://laili-l.github.io/COLORS/downloads/COLORS-Studio-Web.html#library) or choose **Download HTML** on the [project page](https://laili-l.github.io/COLORS/#studio). For live simulation, [install from source](installation.md#install-from-the-source-tree-with-uv) and launch `Start COLORS Studio.cmd` on Windows or `sh studio.sh` on Linux or macOS. The v1.0.0 wheel and quickstart kit keep the release edition.

The [web editor](https://laili-l.github.io/COLORS/downloads/COLORS-Studio-Web.html) and local Studio use the same task format. Start in **Task library**, choose any of the six benchmark suites or three diagnostics, select a split and task, then click **Edit a copy**. In **Compare**, activate A or B first.

For **Primitives-Contrasts**, choose **Train**, **Validation**, **Seen** or **Held out**. Task IDs start at zero in each split, matching Python. In **Train**, select **Task definition** for the registered prompt or one of its 50 demonstrations for a specific start. Click **Compare** next to the instruction to see the other prompts at that start. For **Seen** and **Held out**, the same button opens the selected task as A.

- Drag an object or use the arrow keys to move it by 1 mm. Hold Shift for 10 mm.
- For a scene with different shapes, choose an object and set its shape and color. Edit the target and destination of each step. Check the English instruction as you work.
- Build a set from several suites. **Add to set** keeps a registered reference. **Edit a copy** creates an independent scene. Use **Export set** to save both kinds in one file.

[Browse recordings](https://laili-l.github.io/COLORS/recordings.html) to inspect real training frames and gripper traces before downloading a full shard.

## Edit a pair or a whole scene

1. Open [one scene with eight instructions](https://laili-l.github.io/COLORS/recordings.html#study=control). Select **Open both in Studio** for the displayed comparison or **Open all 8 in Studio** for the full set.
2. Choose **Task list → Make editable**. Check the rows you want, then click **Apply**. Copies take the same places in the list. Unchecked rows keep their original episode IDs.
3. Move an object in one copy. Choose **Task list → Use current layout**, select the other copies and click **Apply**. Each keeps its own instruction and undo history. Studio checks object order, colors, shapes, shades, sizes and placement constraints before enabling each row. Cube scenes also share the seed and jitter.
4. Choose **Export set** to save the edited tasks. **Restore links** recovers the original references during this session. To reopen the originals later, save a separate copy of the set before editing.

Get these controls in [Studio Web or Download HTML](https://laili-l.github.io/COLORS/#studio), or run `python -m colors studio --open` from the current source checkout. The [1.0.0 release](https://github.com/LaiLi-L/COLORS/releases/tag/v1.0.0) includes the editor from that release.

## One start, four actions

1. Choose **Cube editor**. Drag a cube or enter its X and Y coordinates. The outline marks the cube being edited. The white dot marks the grasp target.
2. Select a target below the work surface. Its color must occur exactly once. Other cubes can share a color.
3. Choose an action in the toolbar or click the table, tray or platform. Click the active destination again to return to holding.
4. Select **Create 4 action variants**. Open **Task list** to see the four instructions. Each task keeps its own undo, redo and reset history.

| Action | JSON value | Goal |
| --- | --- | --- |
| Pick and hold | `hold` or omitted | Maintain a stable lift for one second |
| Place on table | `place` | Release onto the table within 20 mm of the midpoint between the fixtures |
| Place in tray | `inside` | Release with the cube resting inside the tray |
| Place on platform | `on` | Release with the cube supported on the platform |

The layout stores anchor positions in millimeters. A fixed seed reproduces the sampled start. Change the seed to resample within the selected jitter range. Keep the seed and layout fixed when comparing instructions.

## Inspect a demonstration

Open **Task library**, select a training split and a demo ID, then choose **Play recording**. For the paired series, use **Compare → Training data**. The local viewer reads the verified HDF5 file. Set `COLORS_DATA` to its directory before starting Studio. If the paired files have a separate directory, set `COLORS_MATCHED_DATA` as well.

Select **Both** to compare the desk and wrist cameras at the same instant. The timestamp above the images belongs to the displayed camera pair. The lower clock follows the 20 Hz controller. An image stays on screen until the next available camera sample.

| Recording | Stored camera rate | Studio preview | Controls and jaw opening |
| --- | --- | --- | --- |
| Classic suites | 20 Hz | 4 fps | 20 Hz |
| Paired series, demo 00 | 20 Hz | 4 fps | 20 Hz |
| Paired series, demos 01–49 | 1 Hz | 1 fps | 20 Hz |

Expand **Changes** and choose a gripper command to jump to its exact control step. Positive commands close the gripper. Negative commands open it. **Gap** shows the measured opening in millimeters just before that command. A close command can precede physical contact. The last state has a measured gap and no outgoing action.

For example, at step 58 the controller time is 2.90 s. A 1 Hz preview still shows the image captured at 2.00 s. The next frame is at 3.00 s. Use **← / →** to move one preview image, **Home / End** to reach the initial or terminal state, and **Space** to pause or resume with the timeline focused. The speed menu covers 0.25× to 2×.

## Printable props

Open **Download props** in Studio or **3D props** on the [suite catalog](https://laili-l.github.io/COLORS/#benchmark). Select STL for slicing or STEP for solid CAD. Import STL in millimeters with scaling set to 100%.

| Scope | Contents |
| --- | --- |
| Current scene | The visible objects and fixtures. The editor includes custom cube sizes from 32 to 48 mm in 1 mm steps. |
| Task set | Available with two or more tasks. The ZIP includes `tasks.json` for reimport. The first task has ID 0. |
| Full suite | One model per geometry and the maximum quantity of each finish needed to run one task at a time. |

For Cubes-Colors, print the 40 mm cube six times, once for each color in `parts.csv`. Add one tray and one platform. A single scene uses three of the six cubes. The tray opening is 128 × 110 mm with a 6 mm floor and walls. The platform measures 90 × 90 × 27 mm.

Place the origin at the table center, with X to the right, Y away from you and Z up. Use `markers.csv` for fixtures. The scene or task set includes `layout.csv` with object centers. An `anchor` is the editor position before randomization. An `initial` position is the selected task or demonstration start. In a full suite, filter `layouts.csv` by split, task and variant. The base layout is shared by prompts unless an alternate layout is listed.

The simulator uses 55 g per movable object. Measure the printed dimensions and mass, check grip and sliding friction, and calibrate the RGB finishes with your camera and lighting. Model geometry alone does not determine these properties.

### Print a placement sheet

In **Download props → Current scene**, choose **1:1 sheet**. Open the downloaded HTML file offline. The same sheet is included as `layout.html` in the scene's STL and STEP kits. On the [project page](https://laili-l.github.io/COLORS/#benchmark), **3D props → Open a 1:1 sheet in Studio** starts with the displayed task or demonstration.

1. Check the assembled view. The origin sits at the table center. X points right and Y points away from you.
2. Print on A4 or US Letter at **100%** with no margins, headers or footers. The sheet chooses four landscape or six portrait pages to fit the scene. Use one side of the paper.
3. Check that the first page's ruler measures **100 mm** before printing the rest. Trim along the frames. Join pages left to right, with row A above row B. Tape the back.
4. Align each part with its outline and center cross. The numbers below each cross are X and Y in millimeters. For a cube draft with jitter, the marks show anchors before randomization. Open a registered task or demonstration for its sampled initial positions.

## A 240-task example

Start with a fresh editor and select **Task library → Cubes-Colors → Edit all 20 tasks**. Open **Task list**, check **All**, choose **All targets × 4 actions** and click **Apply**. Each of the 20 scenes now has 12 tasks. Repeating the expansion adds only missing combinations.

Use **Add to set** to keep the exact registered reference from the library or the active side in Compare. Use **Edit a copy** to change a scene. The original suite, splits and success criteria stay fixed. Report custom results separately.

## Run a saved set

**Export config** saves the current task to `task.json`. **Export set** saves the ordered collection to `tasks.json`. Save before closing or refreshing the browser. Importing a set validates all entries before replacing the list. One set holds 1–256 tasks in up to 1 MiB.

Use the 1.0 Python package to load custom placements and task sets. Index 0 is the first entry.

```python
import colors

tasks = colors.load_task_set("tasks.json")
for i, task in enumerate(tasks):
    print(i, task.episode_id, task.language)

with colors.make(tasks[0]) as env:
    obs, info = env.reset()
    print(obs["language"])
```

The local simulator requires the `sim` extra. To record and replay one entry, supply its zero-based position in the file.

```sh
colors-bench studio --open
colors-bench demo --config tasks.json --task-id 2 --no-video
```

## 中文说明

用[网页版任务库](https://laili-l.github.io/COLORS/downloads/COLORS-Studio-Web.html#library)或[官网下载的离线版](https://laili-l.github.io/COLORS/#studio)体验当前编辑器。需要仿真时请[从源码安装](getting-started.md#从源码安装)，在 Windows 双击 `Start COLORS Studio.cmd`，在 Linux 或 macOS 运行 `sh studio.sh`。v1.0.0 的 wheel 和入门包保留发布时的编辑器。

网页版、离线 HTML 和本机 Studio 共用同一编辑器。从「任务库」选套件、分区和题号，点「编辑副本」即可修改场景。混合形状任务可调整物体位置、形状、颜色与每一步的操作对象和目标位置。方向键每次移动 1 毫米，按住 Shift 每次移动 10 毫米。

「任务库」列出全部 6 套评测和 3 套诊断。选择 Primitives-Contrasts 后，可直接按 Python 题号进入「训练」「验证」「已见」或「留出」，每个分区从 0 编号。训练题可选「任务定义」或指定 50 条示教中的一条。点指令旁的「对照」，可切换该初态下的其他训练指令。在「已见」和「留出」中，点「对照」会以当前题为 A 打开配对。

1. 在「方块编辑器」拖动方块，或在右侧输入毫米坐标。轮廓表示当前编辑的方块，白色圆点表示抓取目标。目标颜色须唯一。
2. 从画布下方选择目标，在上方选择动作，也可以直接点桌面、托盘或平台。再次点选同一落点会恢复抓起保持。点「生成四动作对照」可从同一初态出四道题。
3. 批量出题时，从新会话打开「任务库 → Cubes-Colors → 编辑全部 20 题」。在「任务清单」中全选，点击「所有目标 × 四种动作 → 应用」，得到 20 个场景、240 道自定义任务。重复生成只会补齐缺少的组合。
4. 「加入任务集」保留注册编号和初态，可从任务库或对照视图加入。各套件都支持「编辑副本」，在「对照」中可指定 A 或 B，训练示教也可复制。不同来源的任务可加入同一清单。自定义任务的评测结果与注册套件分开统计。
5. 关闭或刷新页面前，点「导出整套」保存 `tasks.json`。一个文件可保存 1 到 256 题，最大 1 MiB。导入时会先校验整套任务。上面的 Python 和命令行示例按文件顺序读取，`--task-id 2` 对应清单中的第 3 题。

### 同步编辑一组对照题

在[同一初态的八条指令](https://laili-l.github.io/COLORS/recordings.html#study=control)中，选「用 Studio 打开两题」或「用 Studio 打开全部八题」。在「任务清单」勾选原题，选「转为可编辑副本 → 应用」。所选行会原位转换，其他行仍保留原始编号。

在一题中移动物体后，打开「任务清单 → 同步当前布局」，勾选其余副本并应用。Studio 会检查物体顺序、颜色、形状、明暗、大小和位置约束。方块场景还会同步随机种子与扰动范围。每一题可独立撤销和重做。需要长期保留原题时，先单独导出一份原始任务集。「恢复原始引用」只在当前会话可用。

这些功能可在[官网的网页版和「下载离线版」](https://laili-l.github.io/COLORS/#studio)使用，也可在最新源码目录运行 `python -m colors studio --open`。v1.0.0 安装包和入门包保留发布时的编辑器。

## 示教回放

在本机 Studio 的「任务库」中选择训练划分和示教编号，点击「播放本地示教」。配对系列从「对照 → 训练数据」进入。启动前将 `COLORS_DATA` 指向示教目录。如果配对数据另存，请设置 `COLORS_MATCHED_DATA`。

「双视角」同步显示桌面和腕部相机。上方是图像实际拍摄时间，下方是 20 Hz 控制时间。经典套件和配对系列的 00 号示教从 20 Hz 实录中每秒预览 4 帧。配对系列其余示教每秒有 1 帧实录。两种模式均保留全部控制步和夹爪开口。

展开「指令切换」可直达开闭指令反转的控制步。正值闭合，负值张开。「开口」显示执行本步指令前的实测距离，单位为毫米。闭合指令可能早于实际接触。末态保留实测开口，没有下一条动作。

例如第 58 步对应 2.90 秒，1 Hz 预览仍显示 2.00 秒的实拍画面。点「下一帧」进入 3.00 秒。左右键逐帧查看，Home 和 End 回到初态或末态。时间条获得焦点后，可用空格键暂停或继续，播放速度可从 0.25× 调至 2×。

## 实物道具

在 Studio 中点击「下载道具」，或在[官网套件目录](https://laili-l.github.io/COLORS/#benchmark)点「道具包」。切片打印选 STL，以毫米为单位、100% 比例导入。编辑实体选 STEP。

- 「当前场景」按画布上的颜色、数量和尺寸备料，支持 32–48 mm 的方块，步长 1 mm。
- 两道题起可选择「我的任务集」。包内的 `tasks.json` 可以重新导入 Studio。`layout.csv` 的题号从 0 开始，按套件名查找 `markers.csv` 中的设施坐标。
- 「整套套件」按分次运行计算各颜色、明度和形状的最大用量。Cubes-Colors 只需将 40 mm 方块按 `parts.csv` 打印六种颜色各一件，另配托盘与平台各一件。单个场景使用其中三个方块。

以桌面中心为原点，X 向右、Y 向远处、Z 向上。单场景和任务集的 `layout.csv` 用 `anchor` 表示随机扰动前的编辑锚点，`initial` 表示任务或示教的初态。整套坐标在 `layouts.csv` 中，按分区、题号、变体和示教编号筛选。

### 打印定位纸

从「下载道具 → 当前场景 → 1:1 定位纸」下载 HTML，用浏览器离线打开。当前场景的 STL、STEP 压缩包也包含同一份 `layout.html`。在[官网套件目录](https://laili-l.github.io/COLORS/#benchmark)打开道具包窗口，可从「用 Studio 打开 1:1 定位纸」进入对应任务或示教的初态。

核对拼合预览后，用 A4 或 Letter 纸单面打印。按提示选横向四页或纵向六页，比例 100%，关闭边距、页眉和页脚。先量第一页的标尺，确认长度为 100 毫米再打印其余页。沿细框裁切，从左到右按编号排列，A 排在上，B 排在下，从背面固定。将物体对齐轮廓和中心十字。带扰动的方块编辑稿标注锚点。若要还原某次具体的初态，直接使用对应的注册题或示教。

仿真中每件可动物体重 55 g。打印后请实测尺寸和质量，检查夹持、滑动摩擦，并在实验相机与光照下校准颜色。
