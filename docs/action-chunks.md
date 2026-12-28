# Read action chunks with PyTorch

[Example](../examples/action_chunks.py) · [Same-scene batches](matched.md#paired-training-batches) · [中文说明](#中文说明)

One index selects a whole training demonstration. Its first image precedes action 0. At the default width of 20, the next image precedes action 20. Every action appears once, including the gripper commands at the end. The terminal image has no action label.

## Read one file

Use the [main source tree](https://github.com/LaiLi-L/COLORS) with Python 3.10 or 3.11 and PyTorch. Run these commands from the repository root. One download supplies all 50 demonstrations for task 0.

```sh
python -m pip install ".[data]" torch
colors-bench fetch --suite colors_matched --task-id 0 --root data
python -m examples.action_chunks --suite colors_matched --task-id 0 --demo-id 1 --root data
```

Expect 200 valid actions and an action tensor of shape `(10, 20, 7)`. To use a separate environment with the [1.0 wheel](installation.md#install-from-the-release), install its `data` extra and PyTorch, then run the [example file](../examples/action_chunks.py) directly.

## Combine demonstrations

```python
import torch
from torch.utils.data import DataLoader
from examples.action_chunks import EpisodeDataset, collate_chunks

dataset = EpisodeDataset(
    "colors_matched", root="data", task_ids=[0], demo_ids=[0, 1], chunk_size=20
)
loader = DataLoader(
    dataset, batch_size=2, shuffle=True, generator=torch.Generator().manual_seed(1),
    num_workers=0, collate_fn=collate_chunks,
)
batch = next(iter(loader))
valid = ~batch["action_is_pad"]
assert batch["action"].shape == (20, 20, 7)
assert valid.sum().item() == 400
print(batch["language"][0], batch["observation.images.desk"].shape)
```

`batch_size` counts demonstrations. The collator concatenates their chunks in episode order within each draw. For width `W`, an episode with `T` controls contributes `ceil(T / W)` rows to the total `B`. Shuffle changes the episode order. Adjacent chunks of an episode stay together.

| Field | Shape | Values |
| --- | --- | --- |
| `language` | B strings | Instruction recorded for each demonstration |
| `observation.images.desk` and `observation.images.wrist` | B × 3 × 224 × 224 | RGB, uint8, before the first action in the chunk |
| `observation.state` | B × 18 | Robot state, float64 |
| `action` | B × W × 7 | Six pose controls and one gripper command, float64 |
| `action_is_pad` | B × W | True only for positions beyond the end of a demonstration |

Padding has value zero. For a prediction of the same shape, use `(prediction - target).abs().mean(-1)[valid].mean()` to give each valid step equal weight. A 200-step episode at width 32 yields seven rows with 24 padded steps in the last row. The next demonstration starts in a new row.

## Choose inputs

- **Six training suites.** Select a benchmark by its [suite ID](../README.md#suites-and-splits). Omit `task_ids` or `demo_ids` to include every ID on that axis. Fetch the selected tasks first. Before combining suites, run [the split check](../README.md#demonstrations).
- **Camera rate.** The classic suites and demo 0 of each Primitives-Contrasts instruction store both cameras at 20 Hz. The other matched demonstrations store a pair every 20 steps. Widths 20, 40 and 60 use those pairs directly. For other start times, install `.[sim]` and pass `render=True` or `--render` to reconstruct the required images from saved states. Set `wrist=False` or `--no-wrist` for just the table view.
- **Workers.** Start at zero. When using subprocesses, create the loader and run the iteration under an `if __name__ == "__main__":` guard. Each worker opens its own files and checks each shard on first use and after file metadata changes.
- **Provenance.** Use `dataset.reference(i)` to inspect a source task and demo before shuffling. Identifiers and simulator states stay outside the batch. For matched comparisons with a shared reset, use [decision_batch](matched.md#paired-training-batches).

## 中文说明

在主分支源码目录执行上方命令，下载第 0 题即可跑通两个示例。六套基准都能直接读原始 HDF5。用 `task_ids` 和 `demo_ids` 选择本地已有的示教。每个索引对应一整条示教，`batch_size` 按示教条数计。两个 200 步回合按 20 步切分，共得到 20 个动作块。

每块使用首个动作执行前的图像和机器人状态。第一个动作从第 0 步开始，末段补齐位置由 `action_is_pad=True` 标出，计算损失时跳过。不同示教的动作互不拼接。双相机图像按 RGB 通道优先排列，状态与动作保留原始精度。

配对系列每题的第 0 条示教和经典系列都能直接读取 20 Hz 图像。配对系列其余示教每 20 步有一对原始画面。若动作块起点落在两帧之间，安装 `.[sim]` 并启用 `render=True`，即可用记录的状态重建该时刻画面。需要严格的同初态对照时，使用[配对采样](matched.md#paired-training-batches)。
