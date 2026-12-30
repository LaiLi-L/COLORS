"""Read one allowed reset per source, or stream a shuffled epoch through batches()."""

import argparse
from pathlib import Path

import colors
from examples.training_windows import batches, shuffled_refs


def epoch(data, *, seed, rank=0, workers=1, wrist=False):
    """Assign complete scenes to workers and preserve the 20 Hz camera alignment."""
    order = shuffled_refs(data, seed, rank=rank, workers=workers)
    yield from batches(data, refs=order, steps=20, stride=20, wrist=wrist)


def first_resets(data):
    """Select a whole retained scene for each contributing source."""
    visited = set()
    for group in data.scene_refs():
        source = group[0][0]
        if source not in visited:
            visited.add(source)
            yield group


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    origin = parser.add_mutually_exclusive_group(required=True)
    origin.add_argument(
        "--suite", choices=colors.list_suites(category="benchmark", series="all")
    )
    origin.add_argument("--plan", type=Path, help="load an existing training manifest")
    parser.add_argument("--edition", choices=("1.0", "1.2"))
    parser.add_argument("--protocol", choices=("independent", "joint"))
    parser.add_argument("--root", type=Path)
    parser.add_argument(
        "--original-root", type=Path, help="separate original Contrasts folder"
    )
    parser.add_argument("--out", type=Path, help="save the plan to a new file")
    parser.add_argument("--wrist", action="store_true")
    parser.add_argument("--single", action="store_true", help="read one row per source")
    args = parser.parse_args()
    if args.plan:
        if args.edition or args.protocol:
            parser.error("A saved plan already selects the data edition and protocol")
        plan = colors.read_training_plan(args.plan)
    else:
        plan = colors.training_plan(
            args.suite, args.protocol or "independent", edition=args.edition or "1.2"
        )
    if args.out:
        plan.write(args.out)
    data = plan.open(root=args.root, original_root=args.original_root)
    print(plan.suite, plan.protocol, plan.edition, len(data), plan.checksum)
    for scene in first_resets(data):
        refs = scene[:1] if args.single else scene
        for ref, batch in zip(
            refs,
            batches(data, refs=refs, steps=20, stride=20, wrist=args.wrist),
            strict=True,
        ):
            print(
                *ref,
                batch["language"][0],
                batch["action"].shape,
                "labels",
                int((~batch["action_is_pad"]).sum()),
            )


if __name__ == "__main__":
    main()
