"""Fixed, pre-collected training split for CUBES-COLORS."""

from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from random import Random
import json
import os

from .cubes import REVISION, STORAGE_ID, SUITE, tasks
from .protocol import require
from .station import HORIZON, HZ, digest, seed_for

DATA_VERSION = "cubes-easy-50-v1"
TRAIN_SEEDS = tuple(range(1001, 1051))
DEFAULT_ROOT = Path("runs/cubes-easy/train50")
RELEASE_ROOT = Path("runs/demonstrations")
DEFAULT_ARCHIVE = Path("runs/CUBES-COLORS-easy-50.zip")


@lru_cache(maxsize=20)
def training_tasks(task_id):
    """Fifty unique training layouts. The default target gets 16, the others 17."""
    catalog = tuple(tasks(split="train"))
    require(
        type(task_id) is int and 0 <= task_id < len(catalog), "Invalid cube task number"
    )
    base = catalog[task_id]
    targets = [
        c for c in base.colors for _ in range(16 if c == base.target_color else 17)
    ]
    Random(seed_for(DATA_VERSION, "target", task_id)).shuffle(targets)
    return tuple(
        base.with_seed(seed).for_color(color)
        for seed, color in zip(TRAIN_SEEDS, targets, strict=True)
    )


def plan():
    return dict(
        suite=STORAGE_ID,
        protocol=REVISION,
        dataset=DATA_VERSION,
        split="train",
        source="scripted",
        seeds=TRAIN_SEEDS,
        tasks=[[t.episode_id for t in training_tasks(i)] for i in range(20)],
    )


def task_file(root, task_id):
    training_tasks(task_id)
    return Path(root) / f"cubes_{task_id:02d}_demo.hdf5"


def read_index(root):
    root = Path(root)
    if is_archive(root):
        from zipfile import ZipFile
        from .cube_archive import metadata

        with ZipFile(root) as archive:
            manifest = metadata(archive, "index.json")
    else:
        manifest = json.loads((root / "index.json").read_text(encoding="utf8"))
    require(
        manifest["dataset"] == DATA_VERSION
        and manifest["plan_digest"] == digest(plan()),
        "Different cube demonstration plan",
    )
    require(len(manifest["files"]) == 20, "Incomplete cube demonstration catalog")
    for tid, info in enumerate(manifest["files"]):
        validate_receipt(info, tid)
    return manifest


def check_task(task_id, task):
    from .cubes import CubeTask

    if not isinstance(task, CubeTask) or not 0 <= task_id < 20:
        raise ValueError(f"Pre-collected demonstrations are available for {SUITE} only")
    base = tuple(tasks())[task_id]
    if (
        task != base.with_seed(task.seed)
        and task != tuple(tasks(task.seed, "train"))[task_id]
    ):
        raise ValueError("Expected the registered CUBES-COLORS palette and layout")


def release_root(root=None):
    return Path(
        root if root is not None else os.getenv("COLORS_DATA", RELEASE_ROOT)
    ).expanduser()


def data_root(root=None):
    """Prefer an explicit choice, then a fetched cube index, then the original tree."""
    directory = release_root(root)
    if (
        root is not None
        or "COLORS_DATA" in os.environ
        or (directory / "index.json").is_file()
    ):
        return directory
    return DEFAULT_ROOT


def demo_root(root=None):
    """Use the portable release only for reads with no explicit data location."""
    directory = data_root(root)
    if (
        root is not None
        or "COLORS_DATA" in os.environ
        or not DEFAULT_ARCHIVE.is_file()
        or any(directory.glob("cubes_??_demo.hdf5"))
    ):
        return directory
    if (directory / "index.json").is_file():
        require(
            read_index(directory) == read_index(DEFAULT_ARCHIVE),
            "Different local and portable data catalogs. Specify the intended root.",
        )
    return DEFAULT_ARCHIVE


def is_archive(root):
    return root.suffix.lower() == ".zip" and root.is_file()


def validate_receipt(info, task_id):
    require(
        info["task_id"] == task_id
        and info["file"] == task_file(".", task_id).name
        and info["episodes"] == len(TRAIN_SEEDS)
        and info["steps"] == HORIZON * len(TRAIN_SEEDS)
        and info["bytes"] > 0
        and len(info["sha256"]) == 64,
        "Wrong CUBES-COLORS file receipt",
    )


def demo_path(task_id, root=None):
    root = data_root(root)
    if is_archive(root):
        raise ValueError(
            "A ZIP has no standalone HDF5 path. Use suite.demos or open_task."
        )
    path = task_file(root, task_id)
    if not path.is_file():
        raise FileNotFoundError(
            f"Missing {path}. Set COLORS_DATA to the folder with the pre-collected "
            f"{DATA_VERSION} files. See docs/dataset.md."
        )
    return path


def verify_task(task_id, root=None):
    """Check a single shard and its receipt, or the matching full manifest entry."""
    from .dataset import fingerprint

    root = demo_root(root)
    if is_archive(root):
        from .cube_archive import shard

        training_tasks(task_id)
        info = read_index(root)["files"][task_id]
        with shard(root, info, verify=True):
            return info
    path = demo_path(task_id, root)
    receipt = path.with_suffix(".json")
    if (path.parent / "index.json").is_file():
        info = read_index(path.parent)["files"][task_id]
        if receipt.is_file():
            require(
                json.loads(receipt.read_text(encoding="utf8")) == info,
                "Inconsistent receipt",
            )
    else:
        info = json.loads(receipt.read_text(encoding="utf8"))
        validate_receipt(info, task_id)
    require(
        path.stat().st_size == info["bytes"] and fingerprint(path) == info["sha256"],
        "Damaged CUBES-COLORS demonstration file",
    )
    return info


def validate_groups(data, task_id):
    expected = dict(
        dataset=DATA_VERSION,
        source="scripted",
        split="train",
        task_id=task_id,
        num_demos=len(TRAIN_SEEDS),
        total=HORIZON * len(TRAIN_SEEDS),
        hz=HZ,
        observation_order="pre_action",
        image_orientation="upright",
    )
    require(
        all(data.attrs.get(k) == v for k, v in expected.items()),
        "Unexpected CUBES-COLORS HDF5 metadata",
    )
    require(len(data) == len(TRAIN_SEEDS), "Incomplete CUBES-COLORS training task")
    for k, task in enumerate(training_tasks(task_id)):
        group = data[f"demo_{k}"]
        require(
            group.attrs.get("language") == task.language
            and group.attrs.get("episode_id") == task.episode_id
            and group.attrs.get("seed") == task.seed
            and group.attrs.get("num_samples") == HORIZON,
            "Incorrect demonstration instruction or layout",
        )


@contextmanager
def open_task(task_id, root=None, *, verify=True):
    """Read a registered shard from a directory or the unmodified portable ZIP."""
    from contextlib import ExitStack

    import h5py

    root = demo_root(root)
    training_tasks(task_id)
    with ExitStack() as stack:
        if is_archive(root):
            from .cube_archive import shard

            info = read_index(root)["files"][task_id]
            source = stack.enter_context(shard(root, info, verify=verify))
        else:
            source = demo_path(task_id, root)
            if verify:
                verify_task(task_id, root)
        handle = stack.enter_context(h5py.File(source, "r", rdcc_nbytes=2 << 20))
        validate_groups(handle["data"], task_id)
        yield handle


def episodes(task_id, *, root=None, wrist=False, verify=True):
    """Stream a task with one camera by default, matching core policy inputs."""
    with open_task(task_id, root, verify=verify) as h:
        data = h["data"]
        for k in range(len(TRAIN_SEEDS)):
            group = data[f"demo_{k}"]
            yield read_sample(group, HORIZON, wrist=wrist)


def read_sample(group, length, *, wrist=False):
    """Read one episode in the shared, pre-action public observation contract."""
    from .demo_reader import DemoReader

    return DemoReader(group, length).read(wrist=wrist)
