"""Read the first shared reset from a local training collection, with optional PyTorch collation."""

import argparse
from pathlib import Path
from random import Random

import numpy as np
import colors


def shuffled_refs(train, seed, *, rank=0, workers=1):
    """Keep prompts together and allocate disjoint whole scenes to data workers."""
    if type(workers) is not int or type(rank) is not int or not 0 <= rank < workers:
        raise ValueError("Choose a worker index in [0, workers)")
    rng = Random(seed)
    groups = list(train.scene_refs())
    rng.shuffle(groups)
    for group in groups[rank::workers]:
        yield from rng.sample(group, len(group))


def tensors_for_episode(row):
    """Use the field names and True-for-padding convention of examples.action_chunks."""
    obs = row["obs"]
    result = {
        "language": [obs["language"]] * len(row["time"]),
        "observation.state": np.ascontiguousarray(obs["proprio"], dtype=np.float32),
        "action": np.ascontiguousarray(row["actions"], dtype=np.float32),
        "action_is_pad": ~row["mask"],
    }
    for camera, key in (("desk", "rgb"), ("wrist", "wrist_rgb")):
        if key in obs:
            result["observation.images." + camera] = np.ascontiguousarray(
                obs[key].transpose(0, 3, 1, 2)
            )
    return result


def batches(train, *, refs=None, steps=20, stride=None, trim_hold=True, wrist=True):
    """Emit one demonstration at a time. Task identifiers stay outside the policy input."""
    for row in train.iter_chunks(
        refs, steps=steps, stride=stride, trim_hold=trim_hold, wrist=wrist
    ):
        yield tensors_for_episode(row)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path)
    p.add_argument(
        "--original-root",
        type=Path,
        help="Existing Contrasts files when the tray update lives separately",
    )
    p.add_argument(
        "--suite",
        default="CUBES-COLORS",
        choices=colors.list_suites(category="benchmark", series="all"),
    )
    p.add_argument("--task-id", type=int)
    p.add_argument("--demo-id", type=int, default=0)
    p.add_argument(
        "--single",
        action="store_true",
        help="Read only this demonstration, including from a single Contrasts shard",
    )
    p.add_argument("--steps", type=int, default=20)
    p.add_argument("--stride", type=int)
    p.add_argument("--full", action="store_true", help="Keep all recorded hold actions")
    p.add_argument("--wrist", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument(
        "--torch",
        action="store_true",
        help="Collate this group using the existing PyTorch example",
    )
    args = p.parse_args()
    train = colors.load_training(
        args.suite, root=args.root, original_root=args.original_root
    )
    tid = next(train.refs())[0] if args.task_id is None else args.task_id
    refs = (
        ((tid, args.demo_id),) if args.single else train.same_scene(tid, args.demo_id)
    )
    noun = "prompt" if len(refs) == 1 else "prompts"
    edition = " + matched-tray-1.1" if getattr(train, "revised_tray", False) else ""
    print(
        f"{colors.describe(train.name).title}  {train.version}{edition}  {len(refs)} {noun}"
    )
    initial = None
    words = set()
    items = []
    for (t, d), sample in zip(
        refs,
        batches(
            train,
            refs=refs,
            steps=args.steps,
            stride=args.stride,
            wrist=args.wrist,
            trim_hold=not args.full,
        ),
        strict=True,
    ):
        views = {
            k: v[0].copy() for k, v in sample.items() if k.startswith("observation.")
        }
        if initial is None:
            initial = views
        if not all(np.array_equal(v, initial[k]) for k, v in views.items()):
            raise ValueError("The first observation varies with the instruction")
        language = sample["language"][0]
        if language in words:
            raise ValueError("Repeated instruction")
        words.add(language)
        valid = ~sample["action_is_pad"]
        windows = len(valid)
        ticks = np.arange(windows)[:, None] * (args.stride or args.steps) + np.arange(
            args.steps
        )
        distinct = len(np.unique(ticks[valid]))
        print(
            f"{t:3d}/{d:3d}  {windows:3d} windows  {distinct:4d} steps  {valid.sum():4d} labels  {language}"
        )
        if args.torch:
            items.append(sample)
    if args.torch:
        from examples.action_chunks import collate_chunks

        batch = collate_chunks(items)
        for key, value in batch.items():
            if key != "language":
                print(key, tuple(value.shape), value.dtype)


if __name__ == "__main__":
    main()
