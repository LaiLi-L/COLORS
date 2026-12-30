# 训练数据 1.2

[English](classic-training.md) · [Python 示例](../examples/training_windows.py)

训练前先选 [Independent 或 Joint](training-protocols.zh-CN.md)。两套协议都按初态整组取样，并把选取结果绑定到评测。下文示例用于检查单个文件。

## 用一个文件开始

安装带有 `data` 依赖的[训练工具包](https://github.com/LaiLi-L/COLORS/releases/download/v1.2.0/COLORS-Training-1.2.0.zip)。解压后，从以下命令开始。每个套件有独立目录。

```sh
python -m pip install "./colors_bench-1.2.0-py3-none-any.whl[data]"
colors-bench fetch --suite CUBES-COLORS --edition 1.2 --shard 0 --root DATA
python -m examples.training_windows --root DATA
```

以下两个文件分别对应方块示例和 Contrasts 首题。

```text
DATA/
  Cubes-Colors/Cubes-Colors_000.hdf5
  Primitives-Contrasts/Primitives-Contrasts_000.hdf5
```

读取器包含文件摘要、任务绑定和每个初态采用的布局。单个 HDF5 文件即可离线校验。使用 `--all` 替换 `--shard 0` 下载整套，加上 `--dry-run` 可先估算所需空间。

## 读取同一场景的多条指令

同组指令共用相同初态。训练和评测时选择数据版本 `1.2`。

文件名由套件名和三位分片编号组成，例如 `Cubes-Colors_000.hdf5`。每套从 `000` 开始，编号只标识文件。一个分片可以包含多条指令。组合套件名中的 `&` 在文件名中写成 `-`。

| 套件 | 首个文件 | 编号范围 | 每个文件的示教数 |
| --- | --- | --- | ---: |
| Cubes-Colors | `Cubes-Colors_000.hdf5` | `000`–`019` | 150 |
| Primitives-Color&Shape | `Primitives-Color-Shape_000.hdf5` | `000`–`035` | 80 |
| Primitives-Color&Shape&Space | `Primitives-Color-Shape-Space_000.hdf5` | `000`–`035` | 80 |
| Primitives-Order | `Primitives-Order_000.hdf5` | `000`–`079` | 36 |
| Primitives-Length | `Primitives-Length_000.hdf5` | `000`–`035` | 80 |
| Primitives-Contrasts | `Primitives-Contrasts_000.hdf5` | `000`–`119` | 50 |

```python
import colors

train = colors.load_training("CUBES-COLORS", root="DATA")
refs = train.same_scene(0, 0)
for row in train.iter_chunks(refs, steps=20, wrist=True):
    print(row["obs"]["language"], row["actions"].shape, row["mask"].sum())
```

三条指令分别指定三个方块。初始桌面图、腕部图、机械臂状态和夹爪状态一致。语言给出要抓住的方块。在完整集合里，`next(train.scene_refs())` 返回第一组编号。

```sh
python -m examples.training_windows --root DATA
python -m examples.training_windows --suite colors_matched --root DATA --single
```

用 `--single` 可以单独读取一条示教。Contrasts 的完整同场景组涉及多个分片。默认只需 NumPy 和 h5py 等读取依赖。加上 `--torch` 可用 PyTorch 在 CPU 上组批。也可设置环境变量 `COLORS_TRAINING_DATA` 统一指定数据目录，或用 `COLORS_CLASSIC_DATA`、`COLORS_MATCHED_DATA` 分别指定。原有 `colors.load(name, split="train")` 仍使用发布版登记表。

## 复用已有的 Contrasts 数据

托盘更新涉及 120 个训练文件中的 12 个，每个文件替换 50 条放置示教。搬运和释放动作有调整，登记的初态、指令、抓取到抬起的动作和夹爪开合时序保持一致。其余 108 个原始文件可直接复用，总数仍为 6,000 条。

把修订文件放在 `DATA/Primitives-Contrasts` 下。原版单独存放时，用 `original_root` 指定已有的目录。放在一起时省略这个参数。目录中有任一修订文件或对应索引时，所有托盘任务均使用修订版，缺少指定文件时会报错。只选择原始目录即可复现原版。

```sh
colors-bench fetch --suite colors_matched --edition 1.2 --updates --root DATA
```

```python
import colors

train = colors.load_training(
    "colors_matched", root="DATA", original_root="ORIGINAL"
)
print(train.revised_tray, train.location(9, 0)[0].name)
```

修订动作将托盘松爪目标点上移 34 毫米，发出三次张爪指令后开始抬手。验收会独立回放每条修订示教，按原有时间戳核对两路相机，并以 500 Hz 检查接触。12 份修订文件沿用原来 Contrasts 的相机设置。

### 检查完整套件

下载或移动文件后，可以在离线环境里逐个校验文件的 SHA-256 和 HDF5 文件头，并检查示教与文件的对应关系。每次只打开一个文件。如果只下载了部分数据，按前面的单文件示例读取即可。

```sh
python -m examples.verify_training --suite CUBES-COLORS --root DATA
python -m examples.verify_training --root DATA --original-root ORIGINAL
```

第二条命令检查全部六套数据，包括 208 个经典分片、12 个修订版托盘文件和 108 个原版 Contrasts 文件。如果六套数据都在 `DATA` 下，且 Contrasts 文件都位于 `DATA/Primitives-Contrasts`，可以省略 `--original-root`。

## 套件设计

下表按完整数据版本统计。允许按分片安装。新五套数据替换各自旧版训练示教，沿用评测任务编号、指令与初态。

| 套件 | Python 名称 | 任务数 | 每任务示教 | 物理初态 | 每初态指令 | 示教总数 |
|---|---|---:|---:|---:|---:|---:|
| Cubes-Colors | `CUBES-COLORS` | 20 | 150 | 1,000 | 3 | 3,000 |
| Primitives-Color&Shape | `colors_pairs` | 180 | 16 | 1,440 | 2 | 2,880 |
| Primitives-Color&Shape&Space | `colors_core` | 180 | 16 | 1,440 | 2 | 2,880 |
| Primitives-Order | `colors_order_language` | 12 | 240 | 240 | 12 | 2,880 |
| Primitives-Length | `colors_length` | 16 | 180 | 180 | 16 | 2,880 |
| Primitives-Contrasts | `colors_matched` | 120 | 50 | 1,140 | 4 或 8 | 6,000 |
| **合计** | | **528** | | **5,440** | | **20,520** |

一条示教对应脚本专家完整执行一次指令。同一个初态可以产生多条示教。采样或估计不确定性时应保留初态分组。表中初态按套件分别统计，正式评测采用各自协议规定的统计单位。

- **Cubes-Colors** 从六色中选三色，覆盖 20 种组合。每个任务的左右顺序固定，生成 50 个位置轻微扰动的初态，每个初态轮流指定三个目标。每种颜色共 500 条，在三个槽位中各有 200、150、150 条，最多的槽位因颜色而异。换位评测可以检查策略对这种关联的依赖。
- **Color&Shape** 有 320 组只换颜色，320 组只换形状，800 组只换落点。所有可见物体的颜色与形状配对都属于训练集，包含干扰物。
- **Color&Shape&Space** 有 720 组只换形状，720 组只换落点。每种形状均有深浅两个实例。两套双指令任务中，每条指令在四个槽位各出现 4 次，四个内部对象编号也各作为目标 4 次。
- **Order** 在每个初态执行 12 种已登记的四步顺序。四个角色的 24 种空间排列各出现 10 次。
- **Length** 每个初态有 4 条单步和 12 条双步指令。各角色在每个槽位出现 45 次。更长的组合留给评测。
- **Contrasts** 遵循[配对协议](../protocols/matched-1.0.md)，沿用 780 个四指令初态和 360 个八指令初态。

## 时间与动作

六套数据均为 20 Hz 控制，观测对应动作执行前的状态。七维动作最后一维控制夹爪，−1 张开，+1 闭合。文件保留完整动作及独立终态。

| 调用 | 结果 |
|---|---|
| `train.location(tid, did)` | HDF5 路径和组名 |
| `train.get_demo_task(tid, did)` | 该条示教的指令与真实初态 |
| `train.same_scene(tid, did)` | 同初态的任务和示教编号 |
| `ep.trajectory()` | 原始动作、时间、本体观测与终态 |
| `ep.decisions(wrist=True)` | 全回合每秒一对图像和随后的 20 个动作 |
| `ep.chunks(20, stride=5, wrist=True)` | 在经典套件上每 5 步取一个预测 20 步的窗口 |
| `ep.read(start, stop, wrist=True)` | 左闭右开区间的全部控制帧，按需重建中间画面 |
| `train.replay(tid, did, pixels="all")` | 在新环境逐步执行动作，比较全部已存画面 |

在 `with train.open_demo(tid, did) as ep` 内，`ep.camera_steps` 给出文件实际存储的图像帧号。五套经典数据双相机为 4 Hz，Contrasts 为 1 Hz。两种格式每条指令均有一条 20 Hz 密集示教，包括每个方块组合的三个目标。默认 20 步窗口适用于全部套件。稀疏示教的窗口起点间距在经典套件上取 5 的倍数，在 Contrasts 上取 20 的倍数。重建中间画面和物理回放需要仿真依赖。图像均为正向 RGB，224 × 224，uint8。

方块任务默认保留抬稳之后的 1 秒。找出目标高度最后一次低于终值 3 mm 以上的时刻，从下一步开始保留 20 步控制。传入 `trim_hold=False` 可得到完整长度。其余套件默认保留全部动作。每个窗口用第一步动作之前的观测，末窗不足时补齐。

```python
with train.open_demo(0, 3) as ep:
    x = ep.chunks(20, stride=5, wrist=True)
    labels = x["actions"][x["mask"]]
    print(len(ep), ep.active_steps, x["time"][0], labels.shape)
```

读取器的 `mask=True` 表示有效动作，PyTorch 示例的 `action_is_pad=True` 表示补齐。窗口重叠时一个动作可多次作为监督标签，示例分开报告不同控制步数和有效标签总数。策略只接收图像、语言和机器人测量值。任务编号、初态分组与仿真全状态用于数据管理和验收。

## 复现与分区

同组指令使用相同运动节奏。采集时逐段核对首抓、操作结果、抓前移动与对准误差。闭爪前目标水平漂移不超过 2 mm，夹爪中心与目标水平距离不超过 5 mm，非球体倾角不超过 10°。任一指令失败先全组改用较慢节奏。除 Cubes-Colors 外，其余四套随后可以整组重新抽取训练坐标。整组通过后才收录。

Cubes-Colors 每个场景保留第一次抽到的坐标。专家将抓取点设在方块中心上方 14 毫米，让手掌避开托盘边缘。另两套配对任务在向托盘内放置物体时，将松爪目标点提高 28 毫米。发出三次张爪指令后（150 毫秒）开始抬手，物体在回合结束前落稳。

这三套单目标任务在采集和独立回放时，每 2 毫秒检查一次机械臂与固定道具、桌面及干扰物的接触。五套数据还会按 20 Hz 从存档关节位置重建机械臂姿态，包含终态，末端位置误差须小于 1 微米。以上检查用于筛选训练示教，正式评测仍按各任务协议判分。

经典数据的同场景指令位于同一分片。每个分片都要核对文件摘要、时间对齐、初态和动作前缀。每个初态用相同仿真状态的物体掩码测量存档桌面图，统计内部像素和可见比例。深浅题的两种形状都需符合 CIELAB 亮度顺序。训练窗口核对有效标签与原始控制，并检查每次夹爪切换后的手指运动。首次重绘差异和固定状态下的复画结果分开统计。

### 独立回放

基础抽样固定为 430 个完整初态、1,452 条示教，在五套经典任务及各自的对照轴内均占 10%。抽样只依赖任务登记表，覆盖全部 408 个任务编号。Cubes-Colors 为每种三色组合选取 5 个初态，每个初态回放全部 3 条指令。两套配对任务在各对照轴内均衡覆盖 4 种位置轮换。两套序列任务每 10 个初态选取一个，覆盖全部程序。

凡是采集时换用较慢时序或重新抽取布局的场景，都整组加验。回放不一致会阻止验收并触发该分片的扩大检查。报告分别列出基础抽样、重试场景和去重后的回放数，各项有重叠。相机抽检覆盖方块的颜色与可达位置组合、各放置要素及全部序列程序。每条入选指令各取一条密集和一条稀疏示教。也可选择全量回放。

`TRAINING_PLAN.json` 保存扩充版五套数据实际采用的布局和任务绑定关系。用 `check-mix` 检查过滤前的交叉暴露，用 `train-plan` 生成面向指定评测目标的[训练清单](training-protocols.zh-CN.md)。

```sh
colors-bench check-mix --suite colors_matched --train colors_matched colors_pairs --edition 1.2
```

代码采用 [MIT](../LICENSE)，发布的示教数据采用 [CC BY 4.0](../DATA-LICENSE.md)。
