# Training windows · 训练窗口

This page covers data edition 1.0. See [training data 1.2](classic-training.md) for the new collection and [training plans](training-protocols.md) for both editions.

本页对应数据版 1.0。另见[数据版 1.2](classic-training.zh-CN.md)和[两版训练协议](training-protocols.zh-CN.md)。

[Training data](dataset.md) · [Evaluation](evaluation.md) · [中文说明](#中文说明)

For a single reader across all six training suites, see [PyTorch action chunks](action-chunks.md). For several prompts on one Primitives-Contrasts layout, see [paired training batches](matched.md#paired-training-batches).

Use `colors.sampling` with the five original training suites. The sampler reads the registered `train` split. It builds a lightweight index over the original HDF5 files without exporting a second dataset.

| Method | Unit of coverage | Use |
| --- | --- | --- |
| `coverage()` | Every action exactly once per epoch | Read complete demonstrations, including frame zero and a short last window. |
| `balanced()` | Equal visits per suite and equal windows per visit | Balance tasks of different durations. Each visit includes the first window. |
| `grasp()` | One contiguous prefix per Cubes-Colors trajectory | Focus on reaching, closing and lifting through one second of steady holding. |
| `contrasts()` | Four prompts on one initial scene | Compare the first action chunk across different targets in Order or Length. |

## Read a training window

Install the local project with the data extra. The example fetches all Cubes-Colors training files, about 3.88 GB. Planning with `coverage` and `balanced` also works without downloading.

```sh
python -m pip install ".[data]"
colors-bench fetch --suite CUBES-COLORS --all
```

```python
from colors.sampling import TrainingSampler, read_windows

sampler = TrainingSampler("CUBES-COLORS", seed=1)
refs = list(sampler.coverage(window=32, epoch=0))
assert sum(r.valid_length for r in refs) == 200_000
assert sum(r.start == 0 for r in refs) == 1_000

for ref, sample in read_windows(refs[:1], wrist=True):
    # Predict an action chunk from the observation at its start.
    image = sample["obs"]["rgb"][0]
    wrist = sample["obs"]["wrist_rgb"][0]
    state = sample["obs"]["proprio"][0]
    instruction = sample["obs"]["language"]
    labels = sample["actions"]
    assert len(labels) == ref.valid_length
```

Each reference selects `[start, stop)` in one episode. Original time and action units are preserved. Mask any additional padding in the loss. A terminal observation appears only at the real end of the recording. Feed only observations available at the prediction time to the policy. Keep reference IDs and future images out of the model inputs.

Use `root=...` in `read_windows` and `grasp` for a custom data directory. Each reader verifies a shard on first use and reuses the open file for consecutive windows of the same episode. Keep the directory fixed and open one iterator per worker. Partition references among workers before reading.

For Cubes-Colors, try `refs = sampler.grasp(window=32, epoch=0)` to reduce repeated holds. After a close command, the gripper must rise at least 8 cm with an aperture between 2 and 6 cm. The sampler keeps one second of continuous closing commands with position and aperture within 1 mm of the start of that interval. If no such interval exists, it keeps the entire recording. The first call checks the complete suite and computes each endpoint from robot states. Reusing the sampler avoids recomputing them. Report this training choice separately. Evaluation uses the original horizon and success criteria.

To work with a single downloaded task, use `from colors.sampling import grasp_stop` in the current source tree and pass an open Cubes-Colors demonstration to `grasp_stop(episode)`. The result is the exclusive action index. [Use the same endpoint in a PyTorch dataset](action-chunks.md#shorten-the-hold-in-cubes-colors).

## Balance training exposure

For fixed settings, advance `epoch` from zero. The sampler cycles through tasks, then through each task’s demonstrations before reusing one. It rotates noninitial windows within disjoint time intervals. Default visits per suite equal the largest selected task count. If counts divide unevenly, task visits within a suite differ by at most one. A balanced epoch can cover only part of the corpus. Setting `windows_per_demo=1` selects the initial window alone.

```python
from colors.sampling import TrainingSampler

sampler = TrainingSampler("colors_length", seed=1)
refs = list(sampler.balanced(window=32, windows_per_demo=4, epoch=0))
assert len(refs) == 16 * 4
assert sum(r.start == 0 for r in refs) == 16
```

Use the mean loss over valid steps in each window, then average windows if each window should carry equal weight. Record the seed, epoch, window width, visit count and sampling method with the training run.

Independent uses each suite’s own training split. For Joint, construct a [target-specific plan](training-protocols.md) and read through that plan. When given several suite names, `TrainingSampler` checks each relevant holdout with `colors.check_mixture`. Overlap raises an error by default. For a separately reported mixed-data experiment, inspect the exposure first, explicitly set `allow_overlap=True` and retain `sampler.mixtures`. Exposure checks cover complete registered splits. They do not account for external pretraining data.

## Compare four instructions from the same reset

Download the selected suite with `colors-bench fetch --suite colors_length --all` or substitute `colors_order_language`. Choose one suite at a time. The 120 Order demonstrations form 30 four-step batches. Length has 10 one-step batches and 30 two-step batches. Each demonstration contributes one initial window to exactly one batch per epoch. In each batch the four prompts have equal length in actions, and every object occurs once at each action position.

```python
from colors.sampling import TrainingSampler, read_contrasts

sampler = TrainingSampler("colors_length", seed=1)
groups = list(sampler.contrasts(window=32, epoch=0))
assert len(groups) == 40
for batch in read_contrasts(groups[:1], wrist=True):
    for ref, sample in batch:
        print(sample["obs"]["language"], sample["actions"].shape)
```

The reader checks the initial camera frames and states of all four samples before yielding the batch. Set `wrist=True` to include the wrist view and end-effector pose. After the first command the trajectories may diverge. Compare action chunks using the initial observations and each sample’s own instruction.

## 中文说明

`coverage` 逐条完整覆盖，`balanced` 为各套件分配相同的访问次数，每次访问同样多的窗口，并保留第 0 帧。后一种方式默认按所选套件中最大的训练任务数分配访问次数，可以用 `visits_per_suite` 调整。以连续的 `epoch=0, 1, ...` 轮转任务和示教。例如 Cubes-Colors 每次访问每题一条示教，默认 50 轮访问全部 1,000 条。完整覆盖模式一轮即可访问全部示教。

以下训练配方只适用于 Cubes-Colors。仅下载一题时，用当前源码的 [PyTorch 示例](action-chunks.md#中文说明)或 `from colors.sampling import grasp_stop`，向 `grasp_stop(episode)` 传入已经打开的示教，即可取得训练片段的右开端点。下面的整套采样器需要全部 20 个分片，首次调用按夹爪指令和末端状态计算每条示教的采样终点，后续轮次复用索引。

```python
from colors.sampling import TrainingSampler, read_windows

sampler = TrainingSampler("CUBES-COLORS", seed=1)
refs = list(sampler.grasp(window=32, epoch=0))
assert sum(r.start == 0 for r in refs) == 1_000
for ref, sample in read_windows(refs[:1]):
    # 分块预测只用窗口起点可见的观测。补齐时对无效位置屏蔽损失。
    rgb = sample["obs"]["rgb"][0]
    prompt = sample["obs"]["language"]
    actions = sample["actions"]
    assert len(actions) == ref.valid_length
```

持续发出闭爪指令后，以闭爪时的末端高度为参照。末端升高至少 8 厘米且指间距介于 2 和 6 厘米之间时，检查随后 20 个控制周期内的状态。若末端位置和指间距相对该段起点的变化均不超过 1 毫米，采样保留到这段结束。没有满足条件则保留全长。该规则仅用于训练采样，评测继续使用原始时限与成功条件。引入这一配方时请单独记录。

同图四问使用 `contrasts`，每次选用 Order 或 Length 其中一套。Order 有 30 组四步指令，Length 有 10 组单步与 30 组双步指令。每组四条指令共享初始布局，操作步数相同，每个操作位置都能覆盖四个物体。读取时 `read_contrasts` 对照真实起点图像和本体状态，指定 `wrist=True` 时一并检查腕部相机和末端位姿。首个动作之后各条轨迹可以分开。

训练器按 `[start, stop)` 读取原始数据，只在真实末尾返回 `terminal`。分块预测时不要给模型输入未来图像、未来状态或回合编号。标准 Joint 训练使用[目标清单](training-protocols.zh-CN.md)。另做多套件混训实验前先查 [留出组合暴露](benchmark-roadmap.md)。默认拒绝有留出冲突的组合，另列实验时才显式设置 `allow_overlap=True` 并保留检查结果。
