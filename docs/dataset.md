# COLORS training data 1.2

[English guide](classic-training.md) · [中文指南](classic-training.zh-CN.md) · [下载](https://laili-l.github.io/COLORS/?download=1#benchmark) · [训练协议](training-protocols.zh-CN.md)

六套基准共 528 个训练任务、5,440 个初态、20,520 条示教和 6,264,000 个控制步。示教由可访问仿真状态的 Panda 脚本专家采集，按 [CC BY 4.0](../DATA-LICENSE.md) 发布。328 个 HDF5 文件合计 49,346,190,823 字节。

## 选择数据

| 套件 | 任务数 | 每题示教 | 合计 | 分片 |
| --- | ---: | ---: | ---: | ---: |
| Cubes-Colors | 20 | 150 | 3,000 | 20 |
| Primitives-Color&Shape | 180 | 16 | 2,880 | 36 |
| Primitives-Color&Shape&Space | 180 | 16 | 2,880 | 36 |
| Primitives-Order | 12 | 240 | 2,880 | 80 |
| Primitives-Length | 16 | 180 | 2,880 | 36 |
| Primitives-Contrasts | 120 | 50 | 6,000 | 120 |

## 按任务下载

先[安装 data 依赖](getting-started.md)。以下命令下载方块任务 0 的第 0 条示教所在的分片，复核 SHA-256，并查看另一套任务的下载量。

```sh
colors-bench fetch --suite Cubes-Colors --task-id 0 --root DATA
colors-bench demos --suite Cubes-Colors --task-id 0 --root DATA --verify
colors-bench fetch --suite Primitives-Order --task-id 0 --demo-id 239 --root DATA --dry-run
```

训练任务、每题示教和文件分片分别从 0 编号。例如 Primitives-Order 任务 0 的第 0 条示教在分片 000，第 239 条在分片 079。用 `--shard` 按文件取数，或用 `--all` 下载选定套件。文件名中的 `&` 写作连字符。已有文件可用 `--source` 从本地目录导入。

## 读取一条示教

```python
import colors

train = colors.load_training("Cubes-Colors", root="DATA")
print(train.location(0, 0))
with train.open_demo(0, 0) as demo:
    batch = demo.decisions(wrist=True)
    print(batch["obs"]["language"])
    print(batch["obs"]["rgb"].shape, batch["actions"].shape)
```

每秒取一组双相机输入，并预测随后的 20 条控制命令。上例返回 10 个时刻，单路图像形状为 `(10, 224, 224, 3)`，动作为 `(10, 20, 7)`。终态单独保存。

## 按时间窗口读取

先用 `train.same_scene(0, 0)` 取得共享初态的三个目标，再用 `train.iter_chunks(refs, steps=20, wrist=True)` 逐条读取。详细的[采样方式](sampling.md)和[动作窗口](action-chunks.md)说明了时间索引、相机帧率和掩码。

## HDF5 字段

控制频率为 20 Hz。`obs[t]` 是执行 `actions[t]` 前的观测。七维动作依次为三维平移、三维旋转和夹爪控制，正值闭爪。`terminal` 单独保存，训练样本只取有对应动作的观测。

| 字段 | 含义 |
| --- | --- |
| `actions`、`time` | 每步控制和时间 |
| `obs`、`terminal` | 机器人状态和可用的相机画面 |
| `cameras/step` | 稀疏画面的实际时间索引 |
| `states` | 仿真回放所需的内部状态，评测策略仅接收规定的观测 |

## 回放与校验

[回放检查](replay-checks.md)分别报告动作执行结果、机器人状态和相机像素。下载完整数据后，在源码或训练工具包中运行 `python -m examples.verify_training --root DATA`。
