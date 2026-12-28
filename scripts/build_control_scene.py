"""Export the eight recorded prompts of one fully crossed training scene."""

import argparse
from itertools import product
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import colors
from colors.matched_data import same_scene
from colors.station import HZ, digest
from scripts.build_recordings import DOCS, MATCHED, clip
from scripts.build_samples import compare, write_sample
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


def package_scene(root, docs, data, dest):
    """Keep the eight published groups intact and preserve source IDs in Studio order."""
    import h5py
    import numpy as np

    validate(data)
    suite = colors.load(MATCHED, split="train")
    parts = {}
    refs = []
    buf = BytesIO()
    baseline = None
    with h5py.File(buf, "w") as out:
        group = out.create_group("data")
        group.attrs.update(
            suite=MATCHED,
            split="train",
            source="scripted",
            hz=HZ,
            num_demos=8,
            total=1600,
            camera_stride=20,
            observation_order="pre_action",
            image_orientation="upright",
        )
        for i, row in enumerate(data["rows"]):
            ref = row["ref"]
            refs.append(ref)
            tid, did = ref["task_id"], ref["demo_id"]
            path = Path(suite.get_task_demonstration(tid, root=root))
            with suite.open_demo(tid, did, root=root) as reader:
                obs = reader.decisions(wrist=True)["obs"]
                start = [
                    obs[k][0] for k in ("rgb", "wrist_rgb", "proprio", "ee_states")
                ]
                if baseline is None:
                    baseline = start
                elif not all(
                    np.array_equal(a, b) for a, b in zip(baseline, start, strict=True)
                ):
                    raise ValueError("Training inputs do not share an initial state")
            with h5py.File(path, "r") as source:
                original = source[suite.demo_groups(tid)[did]]
                if original.attrs["episode_id"] != ref["episode_id"]:
                    raise ValueError("Wrong training episode")
                source.copy(original, group, name=f"demo_{i}")
                compare(original, group[f"demo_{i}"])
            video = docs / row["video"]
            raw = video.read_bytes()
            if sha256(raw).hexdigest() != row["sha256"]:
                raise ValueError("Training video differs from the gallery")
            parts["videos/" + video.name] = raw
    tasks = dict(version="colors-task-set-1", kind="task_set", tasks=refs)
    colors.load_task_set(tasks)
    parts["scene.hdf5"] = buf.getvalue()
    parts["tasks.json"] = (json.dumps(tasks, indent=2) + "\n").encode()
    parts["read_scene.py"] = (
        (DOCS.parent / "examples/read_scene.py").read_text(encoding="utf8").encode()
    )
    for name in ("LICENSE", "DATA-LICENSE.md"):
        parts[name] = (DOCS.parent / name).read_text(encoding="utf8").encode()
    parts["README.md"] = (DOCS / "scene-sample.md").read_text(encoding="utf8").encode()
    dest.mkdir(exist_ok=True, parents=True)
    return write_sample(parts, dest / "colors_matched-control-8.zip")


def write_index(folder, data):
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False)
    (folder / INDEX).write_text(
        "const CONTROL_SCENE = " + payload + ";\n", encoding="utf8", newline="\n"
    )


def export(root, docs, samples, *, package_only=False):
    check(160_000_000, destination=docs)
    docs.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=docs) as temp:
        staging = Path(temp)
        if package_only:
            source = (docs / INDEX).read_text(encoding="utf8").strip()
            data = json.loads(
                source.removeprefix("const CONTROL_SCENE = ").removesuffix(";")
            )
            data["download"] = package_scene(root, docs, data, samples)
            write_index(staging, data)
            (staging / INDEX).replace(docs / INDEX)
            print(data["download"])
            return
        dest = staging / "recordings"
        dest.mkdir()
        rows = [clip(root, dest, MATCHED, tid, did) for tid, did in references()]
        data = dict(suite=MATCHED, hz=HZ, rows=rows)
        data["download"] = package_scene(root, staging, data, samples)
        write_index(staging, data)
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
    parser.add_argument(
        "--samples", type=Path, required=True, help="Site sample directory"
    )
    parser.add_argument(
        "--package-only", action="store_true", help="Reuse the eight rendered clips"
    )
    args = parser.parse_args()
    export(args.root, args.docs, args.samples, package_only=args.package_only)
