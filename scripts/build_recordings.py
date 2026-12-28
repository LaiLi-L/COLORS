"""Export selected pre-action demonstration pairs and measured robot traces."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import colors
from colors.cubes import SUITE
from colors.station import HZ, digest
from scripts.build_suite_previews import render
from scripts.check_storage import check

DOCS = Path(__file__).resolve().parents[1] / "docs"
MATCHED = "colors_matched"
# Each station sample includes all goals once, each shape twice and all six hues.
SELECTION = {
    SUITE: tuple(range(20)),
    "colors_pairs": (0, 1, 33, 9, 13, 124, 28, 47, 3, 42),
    "colors_core": (0, 2, 1, 13, 165, 28, 37, 19, 27, 138),
    "colors_order_language": tuple(range(12)),
    "colors_length": tuple(range(16)),
    MATCHED: tuple(range(120)),
}


def pack(path):
    return {
        "file": path.name,
        "bytes": path.stat().st_size,
        "sha256": sha256(path.read_bytes()).hexdigest(),
    }


def clip(root, dest, name, task_id, demo_id=0):
    import numpy as np

    suite = colors.load(name, split="train")
    task = suite.get_demo_task(task_id, demo_id)
    first = next(o for o in task.objects if o.name == task.steps[0][0])
    rows = []

    def observe(chunk):
        obs = chunk["obs"]
        q = obs["proprio"]
        gap = 1000 * (q[:, 7] - q[:, 8])
        xyz = 1000 * obs["ee_states"][:, :3]
        commands = chunk["actions"][:, 6]
        if not np.all(np.isfinite(commands)) or not np.all(np.abs(commands) <= 1):
            raise ValueError("Invalid gripper commands")
        for coord, mm, cmd in zip(xyz, gap, commands, strict=True):
            rows.append(
                [
                    *(round(float(t), 1) for t in coord),
                    round(float(mm), 1),
                    round(float(cmd), 4),
                ]
            )
        if "terminal" in chunk:
            end = chunk["terminal"]
            p = end["proprio"]
            rows.append(
                [
                    *(round(1000 * float(t), 1) for t in end["ee_states"][:3]),
                    round(float(p[7] - p[8]) * 1000, 1),
                    None,
                ]
            )

    # Four first episodes already have dual-camera previews in the suite catalog.
    if task_id == 0 and demo_id == 0 and name not in (SUITE, MATCHED):
        with suite.open_demo(0, 0, root=root) as episode:
            for chunk in episode.windows(50, wrist=True):
                observe(chunk)
            n = len(episode) + 1
        video = dest.parent / "demos" / (name + ".mp4")
        if not video.is_file():
            raise ValueError("Build suite previews before the recordings gallery")
    else:
        stem = f"{name}-{task_id:03d}" + (f"-d{demo_id}" if demo_id else "")
        n = render(
            name, root, dest, task_id=task_id, demo_id=demo_id, stem=stem, observe=observe
        )
        video = dest / (stem + ".mp4")
    if n != len(rows) or n != 200 * len(task.steps) + 1 or rows[-1][-1] is not None:
        raise ValueError("Camera and action clocks disagree")
    switches = []
    last = None
    for i, (*_, cmd) in enumerate(rows[:-1]):
        if cmd:
            if last is not None and (last > 0) != (cmd > 0):
                switches.append(i)
            last = cmd
    return dict(
        task=task_id,
        ref=colors.task_reference(name, task_id, demo_id=demo_id),
        language=task.language,
        color=first.color,
        shape=first.shape,
        goal=task.steps[0][1],
        steps=task.steps,
        start=digest(task.record()["objects"]),
        trace=rows,
        changes=switches,
        video=video.relative_to(dest.parent).as_posix(),
        sha256=sha256(video.read_bytes()).hexdigest(),
        bytes=video.stat().st_size,
    )


def validate_selection(name, rows):
    if tuple(row["task"] for row in rows) != SELECTION[name]:
        raise ValueError("Unexpected train tasks")
    starts = len({r["start"] for r in rows})
    if name == MATCHED:
        groups = Counter(r["start"] for r in rows)
        if (
            starts != 30
            or set(groups.values()) != {4}
            or any(
                len({r["language"] for r in rows if r["start"] == group}) != 4
                for group in groups
            )
        ):
            raise ValueError(
                "Expected four different instructions for each of 30 starts"
            )
    if name in ("colors_order_language", "colors_length") and starts != 1:
        raise ValueError("Sequence demonstrations must have one common start")
    if name in ("colors_core", "colors_pairs") and not (
        len({r["goal"] for r in rows}) == 10
        and len({r["color"] for r in rows}) == 6
        and sorted(Counter(r["shape"] for r in rows).values()) == [2] * 5
    ):
        raise ValueError("Incomplete composition sample")


def build(root, docs=DOCS, *, matched_root=None, suite=None):
    check(280_000_000, destination=docs)
    dest = docs / "recordings"
    dest.mkdir(parents=True, exist_ok=True)
    result = {}
    old = {}
    if suite:
        source = (docs / "recordings-data.js").read_text(encoding="utf8").strip()
        previous = json.loads(
            source.removeprefix("const RECORDINGS = ").removesuffix(";")
        )
        if previous["hz"] != HZ or suite not in SELECTION:
            raise ValueError("Incompatible recording selection or clock")
        old = previous["suites"]
    for name, tasks in SELECTION.items():
        source_root = (matched_root or root) if name == MATCHED else root
        if suite and name != suite:
            rows = old[name]["rows"]
            for row in rows:
                video = docs / row["video"]
                if not video.resolve().is_relative_to(docs.resolve()) or (
                    sha256(video.read_bytes()).hexdigest() != row["sha256"]
                    or not video.with_suffix(".jpg").is_file()
                ):
                    raise ValueError("Missing or modified recording")
        else:
            rows = [clip(source_root, dest, name, i) for i in tasks]
        validate_selection(name, rows)
        result[name] = dict(title=colors.describe(name).title, rows=rows)
        print(name, len(rows), flush=True)
    payload = json.dumps(
        dict(hz=HZ, suites=result),
        separators=(",", ":"),
        allow_nan=False,
        ensure_ascii=False,
    )
    (docs / "recordings-data.js").write_text(
        "const RECORDINGS = " + payload + ";\n", encoding="utf8", newline="\n"
    )
    print(
        len(result),
        "suites,",
        sum(len(s["rows"]) for s in result.values()),
        "recordings",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        required=True,
        help="Directory with the classic train HDF5 files",
    )
    parser.add_argument("--docs", type=Path, default=DOCS)
    parser.add_argument("--matched-root", type=Path)
    parser.add_argument("--suite", choices=SELECTION, help="Refresh just this suite")
    args = parser.parse_args()
    build(args.root, args.docs, matched_root=args.matched_root, suite=args.suite)
