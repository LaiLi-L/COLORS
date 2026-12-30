"""One training interface for classic scene groups and the published Contrasts data."""

import os
from pathlib import Path

from .benchmark import load, suite_name
from .demo_reader import _integer
from .protocol import require
from .station import HZ
from .training_paths import suite_directory


def _stamp(path):
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def _original_directory(root, name):
    """Keep a flat 1.0 catalog usable beside a nested 1.2 collection."""
    from .cubes import SUITE as CUBES
    from .demonstrations import INDEX, MATCHED_INDEX
    from .matched import NAME

    root = Path(root).expanduser()
    index = {CUBES: "index.json", NAME: MATCHED_INDEX}.get(name, INDEX)
    if (root / index).is_file():
        return root
    if (root / name).is_dir():
        return root / name
    folder = suite_directory(root, name)
    return folder if folder.is_dir() else root


def load_training(name, *, root=None, original_root=None):
    """Open one training collection. Contrasts can reuse unchanged files from original_root."""
    from .matched import NAME

    name = suite_name(name)
    if root is None:
        from .training_fetch import training_root

        fallback = "COLORS_MATCHED_DATA" if name == NAME else "COLORS_CLASSIC_DATA"
        root = training_root()
        if not os.getenv("COLORS_TRAINING_DATA") and not suite_directory(root, name).is_dir():
            root = os.getenv(fallback) or root
    if name == NAME:
        folder = suite_directory(root, NAME)
        if folder.is_dir():
            root = folder
        if original_root is not None:
            original_root = _original_directory(original_root, NAME)
        return _Contrasts(root, original_root)
    require(original_root is None, "original_root applies only to Contrasts")
    from .classic_data import ClassicTraining

    return ClassicTraining(name, root)


class Training:
    """The task grid is unchanged. Resolve recorded resets with get_demo_task."""

    def __len__(self):
        return self.n_tasks

    def refs(self):
        """Iterate (task_id, demo_id) pairs in file order."""
        for tid in range(self.n_tasks):
            for did in range(self.demos_per_task):
                yield tid, did

    def scene_refs(self):
        """Iterate groups of prompts sharing one physical reset."""
        raise NotImplementedError

    def get_demo(self, task_id, demo_id=0, *, wrist=False, verify=True):
        """Read every tick. A sparse episode requires the sim extra to fill gaps."""
        with self.open_demo(task_id, demo_id, verify=verify) as reader:
            return reader.read(wrist=wrist)

    def replay(self, task_id=0, demo_id=0, *, pixels="checkpoints", verify=True):
        """Re-execute recorded controls in a fresh simulator."""
        from .playback import _replay
        from .cube_contacts import watch
        from .training_design import SINGLE_TARGET
        from .matched_tray import TASKS

        task = self.get_demo_task(task_id, demo_id)
        handle = self.open_demo(task_id, demo_id, verify=verify)
        return _replay(
            self.name,
            task_id,
            demo_id,
            task,
            handle,
            pixels,
            monitor=watch
            if self.name in SINGLE_TARGET
            or (getattr(self, "revised_tray", False) and task_id in TASKS)
            else None,
        )

    def _evidence(self, path, *ref):
        return path.with_suffix(".json")

    def iter_chunks(
        self,
        refs=None,
        *,
        steps=HZ,
        stride=None,
        wrist=False,
        trim_hold=True,
        verify=True,
    ):
        """Yield one episode of labelled windows at a time, verifying each shard once per pass."""
        yield from _iter_chunks(
            self,
            self.refs() if refs is None else refs,
            steps,
            stride,
            wrist,
            trim_hold,
            verify,
        )


def _iter_chunks(view, refs, steps, stride, wrist, trim_hold, verify):
    """Share per-pass verification across the single-suite and namespaced readers."""
    seen = {}
    for ref in refs:
        ref = tuple(ref)
        path, _ = view.location(*ref)
        if verify:
            stamp = (_stamp(path), _stamp(view._evidence(path, *ref)))
        with view.open_demo(*ref, verify=verify and seen.get(path) != stamp) as reader:
            batch = reader.chunks(
                steps, stride=stride, wrist=wrist, trim_hold=trim_hold
            )
        if verify:
            seen[path] = stamp
        tid, did = ref[-2:]
        if len(ref) == 3:
            batch["source"] = ref[0]
        yield {"task_id": tid, "demo_id": did, **batch}


class _Contrasts(Training):
    """Use the matched-1.0 registry and the tray edition selected by this folder."""

    def __init__(self, root, original_root=None):
        from .matched import NAME, REPEATS, VERSION
        from .cube_data import release_root
        from .matched_tray import selected

        self._suite = load(NAME, split="train")
        self.name, self.split, self.version = NAME, "train", VERSION
        self.root = release_root(root)
        self.revised_tray = selected(self.root)
        require(
            original_root is None or self.revised_tray,
            "Missing revised tray files in root",
        )
        self.original_root = (
            self.root if original_root is None else release_root(original_root)
        )
        self.tasks = self._suite.tasks
        self.n_tasks = len(self.tasks)
        self.demos_per_task = REPEATS
        self.demonstrations = self.n_tasks * self.demos_per_task

    def _evidence(self, path, *ref):
        from .demonstrations import MATCHED_INDEX
        from .matched_tray import INDEX, is_tray_file

        index = path.parent / (
            INDEX if is_tray_file(path.name) else MATCHED_INDEX
        )
        return index if index.is_file() else super()._evidence(path)

    def scene_refs(self):
        from .matched_data import _cohorts

        yield from _cohorts().values()

    def location(self, task_id, demo_id=0):
        from .demonstrations import location
        from .matched_tray import TASKS, tray_path

        self.get_demo_task(task_id, demo_id)
        if self.revised_tray and task_id in TASKS:
            path = tray_path(self.root, _integer(task_id))
            if not path.is_file():
                raise FileNotFoundError(f"Missing revised tray file {path.name}")
        else:
            path, _ = location(self._suite, task_id, root=self.original_root)
        return path, self._suite.demo_groups(task_id)[_integer(demo_id)]

    def same_scene(self, task_id, demo_id=0):
        from .matched_data import same_scene

        return same_scene(task_id, demo_id)

    def get_demo_task(self, task_id, demo_id=0):
        return self._suite.get_demo_task(task_id, demo_id)

    def open_demo(self, task_id, demo_id=0, *, verify=True):
        from .matched_tray import TASKS, open_revised

        if self.revised_tray and task_id in TASKS:
            path, _ = self.location(task_id, demo_id)
            return open_revised(
                path, _integer(task_id), _integer(demo_id), verify=verify
            )
        return self._suite.open_demo(
            task_id, demo_id, root=self.original_root, verify=verify
        )
