# Training data edition 1.2

[简体中文](classic-training.zh-CN.md) · [Python example](../examples/training_windows.py)

Choose [Independent or Joint](training-protocols.md) before fitting a model. Both protocols select complete resets and bind the selection to evaluation. The examples below show how to inspect individual files.

## Start with one file

Extract the [training kit](https://github.com/LaiLi-L/COLORS/releases/download/v1.2.0/COLORS-Training-1.2.0.zip). Run the commands below in its folder. Each suite has its own directory.

```sh
python -m pip install "./colors_bench-1.2.0-py3-none-any.whl[data]"
colors-bench fetch --suite CUBES-COLORS --edition 1.2 --shard 0 --root DATA
python -m examples.training_windows --root DATA
```

The first file serves the cube example. The second is the first Contrasts task.

```text
DATA/
  Cubes-Colors/Cubes-Colors_000.hdf5
  Primitives-Contrasts/Primitives-Contrasts_000.hdf5
```

The reader includes hashes, task bindings and the chosen layouts. It can verify one HDF5 file offline. Replace `--shard 0` with `--all` for the complete suite. Append `--dry-run` to estimate the download.

## Read one scene

The prompts in a group share the same initial scene. Select data edition `1.2` for training and evaluation.

Each filename combines the suite name and a three-digit shard number, such as `Cubes-Colors_000.hdf5`. Numbering starts at `000` within each suite. A shard can hold several instructions. Filenames use a hyphen in place of `&`.

| Suite | First file | Shard range | Demos per file |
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

Each of the three rows asks the robot to pick up a different cube. The first pair of images, arm state and finger state match across the rows. Use the language string to tell them apart. To open the first available group in a complete collection, use `next(train.scene_refs())`.

```sh
python -m examples.training_windows --root DATA
python -m examples.training_windows --suite colors_matched --root DATA --single
```

Use `--single` for one demonstration. A full Contrasts group draws instructions from several shards. Add `--torch` to collate on the CPU with PyTorch. The default path uses NumPy and h5py. Set `COLORS_TRAINING_DATA` to use a common root. The reader also recognizes `COLORS_CLASSIC_DATA` and `COLORS_MATCHED_DATA` for separate collections. Existing calls to `colors.load(name, split="train")` use the original release registry.

## Reuse an existing Contrasts download

The tray update changes the transport and release in 12 of 120 training files. It keeps the registered resets, prompts, pick actions through lift, gripper timing and 6,000-episode count. Each updated file replaces 50 placements. The reader uses the other 108 original files unchanged.

Put the revised files in `DATA/Primitives-Contrasts`. If the original download is in a separate folder, point `original_root` to it. Omit that argument when both are together. Selecting a folder with a revised file or its index selects the revision for all tray tasks. A missing revised tray file raises an error. Selecting the original folder alone loads the original release.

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

The revised schedule raises the tray release waypoint by 34 mm and begins withdrawal after three opening commands. The update checks every revised trajectory by fresh action replay, with both cameras at all stored timestamps and contacts at 500 Hz. The 12 files share the sensor configuration of the original Contrasts collection.

### Check a complete collection

Run the offline verifier once after moving or downloading the files. It checks each file’s SHA-256 and HDF5 header and counts the demonstration assignments. It opens one file at a time. For a partial download, use the single-file example above.

```sh
python -m examples.verify_training --suite CUBES-COLORS --root DATA
python -m examples.verify_training --root DATA --original-root ORIGINAL
```

The second command checks all six collections. It expects 208 classic shards, 12 revised tray files and 108 original Contrasts files. Omit `--original-root` when all six folders are under `DATA` and all Contrasts files are in `DATA/Primitives-Contrasts`.

## Collection design

These counts cover the full collection. An individual installation can contain any subset of the shards. The classic collections replace the five earlier training sets. Evaluation tasks keep their registered identities, instructions and initial conditions.

| Suite | Python name | Task IDs | Demos per ID | Physical resets | Prompts per reset | Demos |
|---|---|---:|---:|---:|---:|---:|
| Cubes-Colors | `CUBES-COLORS` | 20 | 150 | 1,000 | 3 | 3,000 |
| Primitives-Color&Shape | `colors_pairs` | 180 | 16 | 1,440 | 2 | 2,880 |
| Primitives-Color&Shape&Space | `colors_core` | 180 | 16 | 1,440 | 2 | 2,880 |
| Primitives-Order | `colors_order_language` | 12 | 240 | 240 | 12 | 2,880 |
| Primitives-Length | `colors_length` | 16 | 180 | 180 | 16 | 2,880 |
| Primitives-Contrasts | `colors_matched` | 120 | 50 | 1,140 | 4 or 8 | 6,000 |
| **Total** | | **528** | | **5,440** | | **20,520** |

A demonstration is one successful scripted rollout. A reset may supply several demonstrations. Group shared starts when sampling or estimating uncertainty. The table counts suite-local resets. Each protocol specifies its own evaluation units.

- **Cubes-Colors** uses all 20 three-color subsets of a six-color palette. The task fixes the left-to-right order. At 50 jittered layouts per subset, all three colors become targets. Each color has 500 demonstrations, distributed 200, 150 and 150 among the three slots in a color-dependent order. The swap evaluation tests reliance on that association.
- **Color&Shape** includes 320 resets changing the requested color, 320 changing shape and 800 changing destination. Each visible color–shape pair belongs to training. The designated validation and test pairs stay outside the entire training scene.
- **Color&Shape&Space** pairs 720 shape changes and 720 destination changes. Each shape has a darker and a lighter instance. In both two-prompt suites, each registered instruction selects each slot and each internal object ID four times.
- **Order** asks all twelve registered four-transfer instructions on each reset. The 24 spatial arrangements of the four roles occur ten times each.
- **Length** asks all four single transfers and twelve two-transfer instructions per reset. Each role appears in each slot 45 times. Longer compositions are held out.
- **Contrasts** uses the [matched protocol](../protocols/matched-1.0.md). It keeps 780 four-prompt resets and 360 eight-prompt resets across the original and revised files.

## Time and actions

All six collections use 20 Hz pre-action observations and seven action coordinates. The final coordinate is the gripper command, with −1 to open and +1 to close. Every episode retains the complete control sequence and a separate terminal observation.

| Access | What it returns |
|---|---|
| `train.location(tid, did)` | HDF5 path and group |
| `train.get_demo_task(tid, did)` | Exact recorded instruction and starting objects |
| `train.same_scene(tid, did)` | All task and demo indices on the same reset |
| `ep.trajectory()` | Original actions, times, robot observations and terminal state |
| `ep.decisions(wrist=True)` | One image pair and the next 20 controls per second for the full episode |
| `ep.chunks(20, stride=5, wrist=True)` | Overlapping prediction windows every five ticks on the classic grid |
| `ep.read(start, stop, wrist=True)` | All control ticks in the half-open interval, with missing views rendered on demand |
| `train.replay(tid, did, pixels="all")` | Fresh action replay with comparisons at all recorded camera ticks |

Inside `with train.open_demo(tid, did) as ep`, `ep.camera_steps` lists stored timestamps in control ticks. Classic data stores both cameras at 4 Hz. Contrasts stores them at 1 Hz. Both include a 20 Hz demonstration for every instruction, including each target in a cube triple. Default 20-step chunks work across all suites. For shorter strides use multiples of 5 on classic sparse episodes and multiples of 20 on sparse Contrasts episodes. Intermediate camera requests and fresh physical replay need the simulator extra. The images are upright, RGB, 224 × 224 and uint8.

For cubes the default training endpoint follows one second of stable grasping. The endpoint is the first tick after the last target height more than 3 mm below the final height, plus 20 controls. Full trajectories stay available through `trim_hold=False`. Other suites retain their entire trajectories. Every chunk starts from the pre-action observation at its first tick. The final chunk may contain padding.

```python
with train.open_demo(0, 3) as ep:
    x = ep.chunks(20, stride=5, wrist=True)
    labels = x["actions"][x["mask"]]
    print(len(ep), ep.active_steps, x["time"][0], labels.shape)
```

In the reader, `mask=True` marks valid action targets. In the PyTorch example, `action_is_pad=True` marks padding. Overlapping windows count some labels more than once. The example reports both distinct ticks and the number of valid labels. Policy inputs contain camera images, language and robot measurements. Task indices, reset groups and full simulator states stay in the data and evaluation layer.

## Reproducibility

The collector uses one timing profile for the complete prompt group. It checks first grasp, all prescribed operations and approach quality at each stage. The pre-close target drift limit is 2 mm, horizontal error is at most 5 mm and pre-close tilt is at most 10° for non-spherical targets. A failed group is retried with a conservative schedule. Other than Cubes-Colors, a group may then use fresh training coordinates. All prompts must pass together.

Cubes-Colors keeps the initial coordinate draw for every scene. The expert aims 14 mm above the cube center so its palm clears the tray rim. For placement inside the tray, the two paired suites raise the release waypoint by 28 mm and begin withdrawing after three opening commands (150 ms). The object settles inside the tray before the episode ends.

For these three single-target suites, the collector and independent replay check every 2 ms for robot contact with a fixture, the table or a distractor. Across all five suites, a second check reconstructs the robot pose from the recorded joints at 20 Hz and at the terminal state. The end-effector position must agree within 1 µm. These checks govern training data selection. Evaluation uses the registered task criteria.

Classic shards keep complete prompt groups together. Checks cover the hashes, observation timing, reset equality and action prefixes of every shard. For each reset, the stored desk image is checked against object masks at the same simulator state. The checks count interior pixels and visible area. For shade instructions, both shapes must have the intended ordering in CIELAB lightness. The training-window audit compares valid labels with original controls and checks finger motion after every gripper command change. First-render differences and repeated renders at a frozen state are counted separately.

### Independent replay

A fixed sample of 430 complete resets covers 1,452 demonstrations, exactly 10% of each classic suite and comparison axis. Sampling uses the task registry before considering collection outcomes. All 408 task IDs appear. Cubes-Colors contributes five resets per color triple and all three target requests per reset. The two paired suites balance the four slot rotations within each axis. Each program in the sequence suites appears once per ten resets.

Every reset that required a slower retry or a new layout is added in full. A replay discrepancy blocks acceptance and marks that shard for expanded replay. The report tracks the base sample, retries, and total unique replays separately. Counts overlap. The camera panel covers each cube color and reachable slot combination, all individual placement factors and every sequence program. Selected instructions get both a dense and a sparse replay. The full-replay option remains available.

`TRAINING_PLAN.json` records accepted layouts and task bindings for the five expanded collections. Use `check-mix` to inspect unfiltered sources and `train-plan` to create a target-specific [training selection](training-protocols.md).

```sh
colors-bench check-mix --suite colors_matched --train colors_matched colors_pairs --edition 1.2
```

Code is licensed under [MIT](../LICENSE). The released demonstration data uses [CC BY 4.0](../DATA-LICENSE.md).
