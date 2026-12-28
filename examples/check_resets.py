"""Check the recorded inputs and grasp commands in Primitives-Contrasts."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import sys

import numpy as np

import colors
from colors.matched_checks import slot
from colors.matched_data import iter_decisions, same_scene
from colors.protocol import require


def scene_rows(folder):
    """Read either of the two downloadable eight-prompt examples."""
    from examples.read_scene import read_scene

    for ref, row in read_scene(folder):
        tid, did = ref["task_id"], ref["demo_id"]
        require(
            ref == colors.task_reference("colors_matched", tid, demo_id=did),
            "Expected an original Primitives-Contrasts training reference",
        )
        yield (tid, did), row


def training_rows(folder, suite):
    """Stream one verified task file at a time, keeping RGB arrays out of the report."""
    for tid in range(len(suite)):
        for did, row in enumerate(iter_decisions(tid, root=folder, wrist=True)):
            obs = row["obs"]
            yield (
                (tid, did),
                dict(
                    language=obs["language"],
                    desk=obs["rgb"],
                    wrist=obs["wrist_rgb"],
                    state=obs["proprio"],
                    actions=row["actions"],
                ),
            )


def fingerprint(value):
    return sha256(value.tobytes()).digest()


def camera_pairs(split):
    """Render one representative of each layout in this partition."""
    from colors.openpi import payload

    pairs = {}
    for task in colors.load("colors_matched", split=split):
        if task.family in pairs:
            continue
        with task.make_env() as world:
            obs = payload(world)
            pairs[task.family] = (
                fingerprint(obs["observation/image"]),
                fingerprint(obs["observation/wrist_image"]),
            )
    return pairs


def check_splits(training):
    """Compare exact camera pairs, preserving the intended ID/test overlap."""
    partitions = {"train": training}
    for split, count in (("val", 30), ("id", 240), ("test", 240)):
        print(f"Rendering {count} {split} layouts", file=sys.stderr, flush=True)
        images = camera_pairs(split)
        require(len(images) == count, f"Missing {split} layouts")
        require(len(set(images.values())) == count, f"Repeated {split} camera pair")
        partitions[split] = images
    shared = {}
    for a, b in combinations(partitions, 2):
        left, right = partitions[a], partitions[b]
        expected = 120 if (a, b) == ("id", "test") else 0
        common = left.keys() & right.keys()
        overlap = set(left.values()) & set(right.values())
        require(
            len(common) == len(overlap) == expected
            and all(left[name] == right[name] for name in common),
            f"Unexpected shared resets between {a} and {b}",
        )
        shared[f"{a}_{b}"] = len(overlap)
    return shared


def check(rows, *, full=False, render_splits=False):
    require(full or not render_splits, "Split checks require the full training set")
    suite = colors.load("colors_matched", split="train")
    groups = defaultdict(set)
    starts = {}
    images = {}
    grasps = defaultdict(list)
    ticks = Counter()
    slots = Counter()
    for ref, row in rows:
        task = suite.get_demo_task(*ref)
        family = task.family
        require(ref not in groups[family], f"Repeated example {ref}")
        require(row["language"] == task.language, f"Wrong instruction at {ref}")
        groups[family].add(ref)
        first = []
        for name in ("desk", "wrist"):
            view = row[name]
            require(
                view.dtype == np.uint8 and view.shape == (10, 224, 224, 3),
                f"Unexpected {name} input at {ref}",
            )
            first.append(fingerprint(view[0]))
        state = row["state"]
        require(
            state.shape == (10, 18) and np.isfinite(state).all(),
            f"Invalid robot observation at {ref}",
        )
        actions = row["actions"]
        require(
            actions.shape == (10, 20, 7) and np.isfinite(actions).all(),
            f"Invalid actions at {ref}",
        )
        commands = actions.reshape(200, 7)
        events = np.flatnonzero(commands[:, -1] > 0)
        require(len(events) > 0, f"No close command at {ref}")
        tick = int(events[0])
        start = (*first, fingerprint(state[0]), tick)
        require(
            starts.setdefault(family, start) == start,
            f"Reset or timing differs at {ref}",
        )
        require(
            images.setdefault(tuple(first), family) == family,
            f"Two scenes share the same initial camera pair at {ref}",
        )
        slots[slot(task)] += 1
        ticks[tick] += 1
        grasps[family, task.target].append(
            (fingerprint(commands[: tick + 1]), fingerprint(commands))
        )

    require(len(groups) == (1140 if full else 1), "Unexpected number of scenes")
    for family, refs in groups.items():
        require(
            refs == set(same_scene(*min(refs))),
            f"Incomplete instruction set for {family}",
        )
    pairs = 0
    for (family, target), traces in grasps.items():
        if len(groups[family]) == 8:
            require(len(traces) == 2, f"Missing destination for {family} {target}")
            (a, x), (b, y) = traces
            require(a == b, f"Grasp commands differ for {family} {target}")
            require(
                x != y, f"Identical commands for both destinations in {family} {target}"
            )
            pairs += 1
    sizes = Counter(map(len, groups.values()))
    expected = {4: 780, 8: 360} if full else {8: 1}
    require(sizes == expected, "Incomplete set of prompt blocks")
    counts = [slots[i] for i in range(4)]
    require(counts == [1500 if full else 2] * 4, "Unbalanced target slots")
    report = dict(
        demonstrations=sum(counts),
        scenes=len(groups),
        prompts_per_scene=dict(sorted(sizes.items())),
        target_slots_left_to_right=counts,
        destination_pairs=pairs,
        first_close_step=dict(sorted(ticks.items())),
    )
    if render_splits:
        report["shared_camera_pairs"] = check_splits(
            {name: pair for pair, name in images.items()}
        )
    return report


def main():
    parser = ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--scene", type=Path, help="Folder with scene.hdf5 and tasks.json"
    )
    source.add_argument("--root", type=Path, help="Folder with all 120 training shards")
    parser.add_argument(
        "--render-splits",
        action="store_true",
        help="Compare recorded pairs to validation and evaluation resets (requires --root and sim)",
    )
    args = parser.parse_args()
    if args.scene is not None:
        if args.render_splits:
            parser.error("--render-splits requires --root")
        report = check(scene_rows(args.scene))
    else:
        suite = colors.load("colors_matched", split="train")
        report = check(
            training_rows(args.root, suite), full=True, render_splits=args.render_splits
        )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
