"""Training-only access to the released station demonstrations.

The same pre-action observations, policy actions and terminal group are used by
all suites. File paths and task IDs never enter an observation dictionary.
"""

from contextlib import contextmanager
from functools import lru_cache
from operator import index
import json

from .catalog import describe
from .cube_data import check_task, training_tasks
from .cubes import SUITE as CUBES
from .evaluate import horizon
from .protocol import require
from .station import HZ, digest

VERSION = "colors-station-train-1"
INDEX = "demonstrations.json"
MATCHED_INDEX = "matched-index.json"
MATCHED_VERSION = "colors-matched-train-1"


def shard_name(name, number):
    return f"{name}_{number:02d}_demo.hdf5"


def shard_metadata(name, tasks, offset):
    result = dict(
        dataset=VERSION,
        suite=name,
        protocol=describe(name).protocol,
        source="scripted",
        split="train",
        hz=HZ,
        observation_order="pre_action",
        image_orientation="upright",
        offset=offset,
        num_demos=len(tasks),
        total=sum(map(horizon, tasks)),
        manifest_digest=digest([t.record() for t in tasks]),
    )
    if name == "colors_matched":
        from .matched import motion_profile

        result.update(
            dataset=MATCHED_VERSION,
            camera_stride=HZ,
            camera_hz=1,
            dense_demo_id=0,
            manifest_digest=digest([(t.record(), motion_profile(t)) for t in tasks]),
        )
    return result


@lru_cache(maxsize=4)
def registered(name):
    from .benchmark import load

    return tuple(load(name, split="train"))


@lru_cache(maxsize=32)
def _layout(name, layout):
    """Index by the requested action order. Each layout shuffles presentation."""
    if name == "colors_order_language":
        from .sequence import orders

        tasks = orders(scope="p3-language-f0", partition="train", layout=layout)
    else:
        from .length import length_tasks

        tasks = length_tasks("train", layout=layout)
    return {tuple(task.order): task for task in tasks}


def demonstration_tasks(name, tid):
    if name == "colors_matched":
        from .matched import train_groups

        return train_groups()[tid]
    if name == CUBES:
        return training_tasks(tid)
    base = registered(name)[tid]
    if name not in ("colors_order_language", "colors_length"):
        return (base,)
    return tuple(
        _layout(name, i)[tuple(base.order)]
        for i in range(describe(name).demos_per_task)
    )


def shard_tasks(name, start):
    stop = min(len(registered(name)), start + describe(name).shard_size)
    return tuple(
        t for tid in range(start, stop) for t in demonstration_tasks(name, tid)
    )


def _binding(suite, task_id):
    task = suite.get_task(task_id)
    tid = index(task_id)
    if suite.name == CUBES:
        check_task(tid, task)
        return tid, describe(suite.name)
    spec = describe(suite.name)
    require(
        spec.demonstrations > 0 and suite.split == "train" and suite.fold in (0, None),
        "Use the registered training split, fold 0. Held-out tasks have no demonstrations.",
    )
    tasks = registered(spec.name)
    require(
        tid < len(tasks) and task == tasks[tid], "Expected the registered training task"
    )
    return tid, spec


def group_paths(suite, task_id):
    tid, spec = _binding(suite, task_id)
    first = (tid % spec.shard_size) * spec.demos_per_task
    keys = range(first, first + spec.demos_per_task)
    return tuple(f"data/demo_{i}" for i in keys)


def demo_task(suite, task_id, demo_id):
    tid, spec = _binding(suite, task_id)
    if isinstance(demo_id, bool):
        raise IndexError("Invalid demonstration number")
    try:
        demo_id = index(demo_id)
    except TypeError:
        raise IndexError("Invalid demonstration number") from None
    tasks = demonstration_tasks(spec.name, tid)
    if not 0 <= demo_id < len(tasks):
        raise IndexError("Invalid demonstration number")
    return tasks[demo_id]


def location(suite, task_id, *, root=None):
    from .cube_data import release_root
    import os

    tid, spec = _binding(suite, task_id)
    if root is None and suite.name == "colors_matched":
        root = os.environ.get("COLORS_MATCHED_DATA")
    part, slot = divmod(tid, spec.shard_size)
    path = release_root(root) / shard_name(suite.name, part)
    if suite.name == "colors_matched":
        from .matched_tray import TASKS
        from .training_paths import available_file

        # These files are byte-identical in both editions. Revised trays have
        # their own reader and must never enter the original evaluation path.
        if part not in TASKS:
            path = available_file(path.parent, suite.name, part, path.name)
    if not path.is_file():
        raise FileNotFoundError(
            f"Missing {path}. Set COLORS_DATA to your demonstration directory."
        )
    return path, slot


def receipt(path, expected):
    from .dataset import fingerprint

    index = MATCHED_INDEX if expected["suite"] == "colors_matched" else INDEX
    manifest = path.parent / index
    pinned = None
    key = path.name
    if index == MATCHED_INDEX:
        from pathlib import Path
        from .matched_tray import TASKS
        from .training_paths import training_filename

        tid = expected.get("offset")
        if (
            tid is not None
            and tid not in TASKS
            and key == training_filename(expected["suite"], tid)
        ):
            key = shard_name(expected["suite"], tid)
        pin = Path(__file__).parent / "resources" / MATCHED_INDEX
        if pin.is_file():
            rows = json.loads(pin.read_text(encoding="utf8"))["files"]
            matches = [r for r in rows if r["file"] == key]
            require(len(matches) == 1, "Missing or duplicate installed receipt")
            pinned = matches[0]
    if manifest.is_file():
        bundle = json.loads(manifest.read_text(encoding="utf8"))
        require(
            bundle["dataset"] == expected["dataset"],
            "Unexpected station dataset version",
        )
        rows = [r for r in bundle["files"] if r.get("file") == key]
        require(len(rows) == 1, "Missing or duplicate demonstration receipt")
        info = rows[0]
    elif path.with_suffix(".json").is_file():
        info = json.loads(path.with_suffix(".json").read_text(encoding="utf8"))
    elif pinned is not None:
        info = pinned
    else:
        raise FileNotFoundError(f"Include {index} alongside {path.name}")
    if pinned is not None:
        require(
            digest(info) == digest(pinned),
            "Training file differs from the installed manifest",
        )
    require(
        info["file"] == key
        and info["suite"] == expected["suite"]
        and info["manifest_digest"] == expected["manifest_digest"]
        and info["bytes"] == path.stat().st_size
        and info["episodes"] == expected["num_demos"]
        and info["steps"] == expected["total"]
        and info["sha256"] == fingerprint(path),
        f"Invalid demonstration receipt for {path.name}",
    )
    return info


def validate_shard(data, expected, tasks):
    require(
        all(data.attrs.get(k) == v for k, v in expected.items())
        and len(data) == len(tasks),
        "Demonstration partition or metadata changed",
    )
    copies = describe(expected["suite"]).demos_per_task
    for i, task in enumerate(tasks):
        group = data[f"demo_{i}"]
        require(
            group.attrs.get("task_id") == expected["offset"] + i // copies
            and group.attrs.get("num_samples") == horizon(task)
            and group.attrs.get("episode_id") == task.episode_id
            and group.attrs.get("task_digest") == digest(task.record())
            and group.attrs.get("language") == task.language,
            "Demonstration task, layout or instruction changed",
        )
        if expected["suite"] == "colors_matched":
            from .matched_data import validate_structure, VIEWS

            validate_structure(group)
            require(
                all(
                    (k in group[section]) == (i == expected["dense_demo_id"])
                    for k in VIEWS
                    for section in ("obs", "terminal")
                ),
                "Dense camera coverage changed",
            )


@contextmanager
def _station_file(suite, task_id, *, root, verify):
    import h5py

    path, slot = location(suite, task_id, root=root)
    start = index(task_id) - slot
    tasks = shard_tasks(suite.name, start)
    metadata = shard_metadata(suite.name, tasks, start)
    if verify:
        receipt(path, metadata)
    with h5py.File(path, "r", rdcc_nbytes=2 << 20) as h:
        validate_shard(h["data"], metadata, tasks)
        yield h


@contextmanager
def open_demo(suite, task_id, demo_id, *, root=None, verify=True):
    from .cube_data import open_task
    from .demo_reader import DemoReader

    task = demo_task(suite, task_id, demo_id)
    group = group_paths(suite, task_id)[index(demo_id)]
    source = (
        open_task(index(task_id), root, verify=verify)
        if suite.name == CUBES
        else _station_file(suite, task_id, root=root, verify=verify)
    )
    with source as h:
        if suite.name == "colors_matched":
            from .matched_data import MatchedReader

            yield MatchedReader(h[group], task)
        else:
            yield DemoReader(h[group], horizon(task))


def episodes(suite, task_id, *, root=None, wrist=False, verify=True, demo_id=None):
    keys = group_paths(suite, task_id)
    if demo_id is not None:
        demo_task(suite, task_id, demo_id)
        keys = (keys[index(demo_id)],)

    def stream():
        from .cube_data import read_sample

        with _station_file(suite, task_id, root=root, verify=verify) as h:
            for key in keys:
                if suite.name == "colors_matched":
                    from .matched_data import MatchedReader

                    task = demo_task(suite, task_id, int(key.rsplit("_", 1)[1]))
                    yield MatchedReader(h[key], task).read(wrist=wrist)
                else:
                    yield read_sample(h[key], horizon(suite[task_id]), wrist=wrist)

    return stream()


def verify_files(name, task_id=None, *, root=None, verify=True):
    """Check each requested shard once, including every task binding in it."""
    from .benchmark import load

    suite = load(name, split="train")
    size = describe(name).shard_size
    for tid in range(0, len(suite), size) if task_id is None else (task_id,):
        path, slot = location(suite, tid, root=root)
        if verify:
            import h5py

            start = tid - slot
            tasks = shard_tasks(name, start)
            metadata = shard_metadata(name, tasks, start)
            receipt(path, metadata)
            with h5py.File(path, "r") as h:
                validate_shard(h["data"], metadata, tasks)
        yield path
