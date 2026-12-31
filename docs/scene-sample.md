# COLORS Benchmark · One scene, eight prompts

[Interactive replay](https://laili-l.github.io/COLORS/recordings.html#study=control) · [Studio Beta](https://laili-l.github.io/COLORS/downloads/COLORS-Studio-Web.html) · [Primitives-Contrasts](https://github.com/LaiLi-L/COLORS/blob/main/docs/matched.md)

The same four objects start in the same positions. Choose a red or blue object, a cube or a rectangular block, and one of two destinations. All eight prompts come from the **training split**. Each uses one scripted demonstration from the published dataset.

## Read the demonstrations

Extract the ZIP and run these commands in its folder with Python 3.10 or later.

```sh
python -m pip install h5py numpy
python read_scene.py
```

The reader checks the initial images and robot state, then prints all eight instructions. To compare the two cube trajectories, put this code beside `read_scene.py` and run it in the same folder.

```python
from pathlib import Path
from read_scene import read_scene

rows = {ref["task_id"]: item for ref, item in read_scene(Path("."))}
for task_id in (4, 44):
    item = rows[task_id]
    print(item["language"])
    print(item["actions"][0].shape)  # 20 commands, each with 7 values
```

| Target | Platform | Front right of the marker |
| --- | --- | --- |
| Red cube | 04 / 26 | 03 / 27 |
| Red rectangular block | 14 / 26 | 13 / 27 |
| Blue cube | 44 / 26 | 43 / 27 |
| Blue rectangular block | 54 / 26 | 53 / 27 |

Each cell gives the **training task ID / source demo ID**. Import `tasks.json` into Studio to inspect the eight references or edit a copy. The order in the file matches `/data/demo_0` through `/data/demo_7` in `scene.hdf5`. The episode attributes and arrays retain their published values.

- Each episode has 200 actions at 20 Hz. State at index `t` precedes action `t`.
- `cameras/step` records 11 pairs of table and wrist images at steps 0, 20, …, 200. The reader returns the first ten pairs with the following 20 commands for each. The last pair shows the terminal observation.
- The MP4 files show both cameras at 20 Hz. MuJoCo renders the frames between stored images from the recorded simulator states.
- Use the image, language and robot observations for policy input. Keep file IDs and simulator states separate.

## 中文说明

同一初态下，红色或蓝色、方块或长方体、平台或标记右前方，共八条训练指令。解压后在该目录运行上面的命令，即可核对初始双相机画面与机器人状态并读取动作。表中每格为训练题号 / 原始示教号。

`tasks.json` 可整组导入 Studio，顺序对应 `scene.hdf5` 中的八个回合。每条示教有 200 个动作，控制频率 20 Hz。原始数据每秒保存一对相机图像，另存一对末态图像。读取脚本将每对动作前画面与后续 20 个动作配对。视频中相邻原始画面之间的帧由 MuJoCo 根据保存的状态重建。

Data and video © 2026 LaiLi-L, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [source collection](https://github.com/LaiLi-L/COLORS/releases/tag/v1.2.0) supplies the eight episodes. This sample groups them in one file and includes rendered video previews. The reader uses the MIT license.
