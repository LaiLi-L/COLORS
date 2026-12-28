"""Inspect an intervention and optionally read all training prompts on one scene."""

from argparse import ArgumentParser
from pathlib import Path

import colors


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        help="folder containing matched-index.json and the selected files",
    )
    args = parser.parse_args()
    task = colors.load("colors_matched", split="id")[0]
    print("A", task.language)
    for factor in ("color", "shape", "space", "position"):
        other = colors.compare(task, factor)
        assert colors.compare(other, factor) == task
        print("B", factor, other.language, other.item(other.target).xy)
    if args.root is not None:
        from colors.matched_data import decision_batch, same_scene

        refs = same_scene(4, 26)
        for ref, batch in zip(refs, decision_batch(4, 26, root=args.root), strict=True):
            print(ref, batch["obs"]["language"], batch["actions"].shape)


if __name__ == "__main__":
    main()
