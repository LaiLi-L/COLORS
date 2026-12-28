"""Export the eight recorded prompts of one fully crossed training scene."""

import argparse
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import colors
from colors.matched_data import same_scene
from colors.station import HZ, digest
from scripts.build_recordings import DOCS, MATCHED, clip
from scripts.check_storage import check

# The pair featured in the paired demonstration starts with a red/blue substitution.
START = (4, 26)
OTHER = (44, 26)
INDEX = "recordings-study.js"


def references():
    refs = same_scene(*START)
    if len(refs) != 8 or OTHER not in refs or len({a for a, _ in refs}) != 8:
        raise ValueError("Expected the eight training prompts of the featured scene")
    return refs


def validate(data):
    rows = data["rows"]
    refs = references()
    suite = colors.load(MATCHED, split="train")
    if data["hz"] != HZ or data["suite"] != MATCHED or len(rows) != len(refs):
        raise ValueError("Check the training scene and control clock")
    cells = set()
    starts = set()
    for row, (tid, did) in zip(rows, refs, strict=True):
        task = suite.get_demo_task(tid, did)
        if (
            row["task"] != tid
            or row["ref"] != colors.task_reference(MATCHED, tid, demo_id=did)
            or row["language"] != task.language
            or row["start"] != digest(task.record()["objects"])
            or (row["color"], row["shape"], row["goal"]) != task.cell
            or row["video"] != f"recordings/{MATCHED}-{tid:03d}-d{did}.mp4"
            or len(row["trace"]) != 201
            or len(row["trace"][-1]) != 5
            or row["trace"][-1][-1] is not None
        ):
            raise ValueError(f"Check the control scene for task {tid}, demo {did}")
        cells.add(task.cell)
        starts.add(row["start"])
    axes = [set(t) for t in zip(*cells)]
    if len(starts) != 1 or len(cells) != 8 or any(len(a) != 2 for a in axes):
        raise ValueError("Expected two values on each axis and one initial layout")
    if cells != set(product(*axes)):
        raise ValueError("Incomplete color, shape and destination combinations")
    a, b = (suite.get_demo_task(*ref) for ref in (START, OTHER))
    if a.language.replace("red", "blue") != b.language:
        raise ValueError("The featured pair must change only a color word")


def export(root, docs):
    import numpy as np

    check(160_000_000, destination=docs)
    docs.mkdir(exist_ok=True, parents=True)
    suite = colors.load(MATCHED, split="train")
    baseline = None
    with TemporaryDirectory(dir=docs) as temp:
        staging = Path(temp)
        dest = staging / "recordings"
        dest.mkdir()
        rows = []
        for tid, did in references():
            with suite.open_demo(tid, did, root=root) as demo:
                obs = demo.decisions(wrist=True)["obs"]
                inputs = [
                    obs[k][0] for k in ("rgb", "wrist_rgb", "proprio", "ee_states")
                ]
                if baseline is None:
                    baseline = inputs
                elif not all(
                    np.array_equal(a, b) for a, b in zip(baseline, inputs, strict=True)
                ):
                    raise ValueError(
                        "Demonstrations must share their first observation"
                    )
            rows.append(clip(root, dest, MATCHED, tid, did))
        data = dict(suite=MATCHED, hz=HZ, rows=rows)
        validate(data)
        payload = json.dumps(data, separators=(",", ":"), allow_nan=False)
        (staging / INDEX).write_text(
            "const CONTROL_SCENE = " + payload + ";\n", encoding="utf8", newline="\n"
        )
        (docs / "recordings").mkdir(exist_ok=True)
        for path in dest.iterdir():
            path.replace(docs / "recordings" / path.name)
        (staging / INDEX).replace(docs / INDEX)
    print("Eight synchronized training replays exported")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root", required=True, type=Path, help="Primitives-Contrasts data"
    )
    parser.add_argument("--docs", type=Path, default=DOCS)
    args = parser.parse_args()
    export(args.root, args.docs)
