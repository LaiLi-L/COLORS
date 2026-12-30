# Training protocols

[简体中文](training-protocols.zh-CN.md) · [Data layout](classic-training.md) · [Training example](../examples/protocol_training.py) · [Submit a result](leaderboard.md)

Choose the evaluation suite before training. Each standard result is identified by the target suite, data edition, training protocol and policy digest.

| Protocol | Training sources | Selection |
| --- | --- | --- |
| **Independent** | Target suite | All registered training resets in that suite. This is the default. |
| **Joint** | All six benchmark suites | Remove every reset that conflicts with the target's holdouts. Retain every instruction at each remaining reset. |

A Joint run answers one target's generalization question. For another target, construct its plan and train under that plan. A checkpoint trained on an unrestricted concatenation cannot be relabeled as Joint.

## Choose the data edition

Use `edition="1.0"` with the original 7,640 demonstrations. The expanded reader defaults to `edition="1.2"` for the 20,520 demonstrations with revised tray trajectories. Planning uses the installed registry and accepted layout attempts. It needs no simulation, camera files or network access.

| Evaluation target | Independent 1.0 | Joint 1.0 | Independent 1.2 | Joint 1.2 | Joint 1.2 resets |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cubes-Colors | 1,000 | 7,640 | 3,000 | 20,520 | 5,440 |
| Primitives-Color&Shape | 180 | 764 | 2,880 | 4,414 | 2,002 |
| Primitives-Color&Shape&Space | 180 | 2,192 | 2,880 | 13,320 | 3,544 |
| Primitives-Order | 120 | 7,640 | 2,880 | 20,520 | 5,440 |
| Primitives-Length | 160 | 7,520 | 2,880 | 17,640 | 5,200 |
| Primitives-Contrasts | 6,000 | 7,496 | 6,000 | 16,952 | 3,656 |

Each row is a separate selection. Joint selections can reuse demonstrations. For example, the Contrasts 1.2 selection starts from 20,520 demonstrations. Direct matches remove 2,304. Another 1,264 share those resets. The remaining 16,952 contain none of the 120 test combinations.

## Read a training plan

```python
import colors

plan = colors.training_plan("colors_matched", "joint", edition="1.2")
plan.write("contrasts-joint.json")
print(plan.demonstrations, plan.checksum)
print(plan.manifest()["breakdown"]["colors_pairs"])

data = plan.open(root="DATA")
scene = next(data.scene_refs())
for batch in data.iter_chunks(scene, steps=20, stride=20):
    print(batch["obs"]["language"], batch["actions"].shape)
```

Omit `original_root` when all files are under `DATA`. For 1.0 use the original classic data folder and, if separate, the Contrasts folder as `original_root`. For 1.2 put the expanded files in their suite folders, including the 12 revised tray shards in `DATA/Primitives-Contrasts`. The other 108 Contrasts shards may remain in `ORIGINAL`.

```sh
colors-bench train-plan --suite colors_pairs --edition 1.0
colors-bench train-plan --suite colors_matched --protocol joint --edition 1.2 --out plan.json
python -m examples.protocol_training --plan plan.json --root DATA --single
```

The example reads one permitted demonstration per contributing source. Omit `--single` to read one complete reset per source. The `epoch` helper shuffles whole groups, assigns disjoint scenes to workers and keeps source identifiers out of model observations. Use the same plan for preprocessing statistics, sample weights and training. Each group should stay together when reserving extra validation examples.

Use `colors.read_training_plan("plan.json")` to reconstruct the selection from the frozen registry. The loader checks the target, edition, source set, holdout roster, task bindings and ordered selection digests. It rejects edited manifests even if their checksums were recomputed. Reading a shard checks the recorded task against its selected reference. Explicit samples and bulk reads share this check.

Each reference is `(source, task_id, demo_id)`. Iterate `data.refs()` or `data.scene_refs()` and call `data.open_demo(*ref)`, `data.get_demo_task(*ref)` or `data.same_scene(*ref)`. Some HDF5 files contain both included and excluded rows. Use the plan reader for every epoch. The low-level `load_training` interface still reads one complete collection with two-index references.

## Holdout rules

All targets protect the layouts of validation, in-distribution and test episodes, including the cube swaps. The layout check uses millimetre bins, ignores object identity and order, and treats a horizontal reflection as the same layout. It tests equality in these bins. Nearby layouts can fall into adjacent bins.

| Target | Additional rules |
| --- | --- |
| Cubes-Colors | The six familiar color words and grasp action are shared by design. The swap control changes positions at evaluation time. |
| Color&Shape | Exclude six test and six validation color–shape pairs anywhere in the scene, including distractors. |
| Color&Shape&Space | Exclude 60 test and 60 validation target color–shape–destination combinations from every commanded step. |
| Order | Exclude 12 held-out four-step orders. Rephrasing a command keeps its action order. |
| Length | Keep at most two commanded steps. This also excludes longer programs containing a held-out subsequence. |
| Contrasts | Exclude all 120 held-out target color–shape–destination combinations from every commanded step. |

The registry supplies color classes, shapes, relations and destination anchors. Tone, wording and object names do not create new keys. Familiar validation commands in Order, Length and Contrasts keep their own layouts. A direct hit discards the entire group to preserve paired comparisons. Independent fails if the target's own split violates a rule.

The `breakdown` in the manifest lists the offered and retained counts, direct exclusions and other instructions removed with the same reset. The historical `check-mix` command measures exposure before filtering. It does not create a training selection.

For a research ablation, pass `sources=["colors_pairs", "colors_matched"]` to Joint with either listed suite as the target. The source list must include the target and leave at least one other usable source. Official Joint rankings use the standard six-source candidate pool.

## Bind the evaluation

Pass the training plan to `colors.evaluate_suite(..., training_plan=plan)`. The run records the exact selection. A different target is rejected. Changes to the plan prevent resuming an existing run. Keep data provenance and pretraining disclosures with your model. The plan covers the registered COLORS examples available to the reader.
