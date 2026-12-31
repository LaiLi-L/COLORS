"""Time-indexed paired-camera observations and 20 Hz expert actions.

Read decisions directly with the data extra. Other control boundaries can be
rendered from the stored simulator state using the sim extra.
"""

from contextlib import ExitStack
from functools import lru_cache

from .demo_reader import IMAGE, VIEWS, DemoReader, _integer
from .protocol import require
from .station import HORIZON, HZ

STRIDE = HZ
TICKS = tuple(range(0, HORIZON + 1, STRIDE))


@lru_cache(maxsize=1)
def _cohorts():
    from collections import defaultdict
    from .matched import train_groups

    by_scene = defaultdict(list)
    for tid, demos in enumerate(train_groups()):
        for di, t in enumerate(demos):
            by_scene[t.family].append((tid, di))
    require(
        len(by_scene) == 1140 and all(len(v) in (4, 8) for v in by_scene.values()),
        "Missing matched teaching cases",
    )
    return {k: tuple(v) for k, v in by_scene.items()}


def same_scene(task_id, demo_id=0):
    """All training (task_id, demo_id) pairs from the same physical reset."""
    from .benchmark import load
    from .matched import NAME

    task = load(NAME, split="train").get_demo_task(task_id, demo_id)
    return _cohorts()[task.family]


def decision_batch(task_id, demo_id=0, *, root=None, wrist=True, verify=True):
    """Read four or eight different prompts and validate the shared reset."""
    import numpy as np
    from .training import load_training
    from .matched import NAME

    train = load_training(NAME, root=root)
    rows = []
    for tid, di in same_scene(task_id, demo_id):
        with train.open_demo(tid, di, verify=verify) as sample:
            row = sample.decisions(wrist=wrist)
            if rows:
                require(
                    all(
                        np.array_equal(v[0], rows[0]["obs"][key][0])
                        for key, v in row["obs"].items()
                        if key != "language"
                    ),
                    "Different observations at the shared training reset",
                )
            rows.append(row)
    require(len({r["obs"]["language"] for r in rows}) == len(rows), "Repeated prompt")
    return tuple(rows)


def iter_decisions(task_id, *, root=None, wrist=True, verify=True):
    """Stream all 50 demonstrations of one instruction with one file verification."""
    from .training import load_training
    from .matched import NAME

    train = load_training(NAME, root=root)
    with train.open_demo(task_id, 0, verify=verify) as first:
        yield first.decisions(wrist=wrist)
        group = first._group.parent
        for demo_id in range(1, train.demos_per_task):
            task = train.get_demo_task(task_id, demo_id)
            yield MatchedReader(group[f"demo_{demo_id}"], task).decisions(wrist=wrist)


def materialize(task_id, demo_id, out, *, root=None):
    """Write one self-contained dense dual-camera training demo, never overwriting."""
    from pathlib import Path
    from tempfile import TemporaryDirectory
    import h5py
    import numpy as np
    from .training import load_training
    from .matched import NAME, VERSION
    from .station import digest

    dest = Path(out)
    require(
        dest.suffix.lower() in (".hdf5", ".h5")
        and not dest.is_symlink()
        and not dest.exists(),
        "Choose a new HDF5 file",
    )
    train = load_training(NAME, root=root)
    task = train.get_demo_task(task_id, demo_id)
    dest.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=dest.parent) as folder:
        path = Path(folder) / "dense.hdf5"
        with (
            train.open_demo(task_id, demo_id) as episode,
            h5py.File(path, "x") as h,
        ):
            sample = episode.read(wrist=True)
            data = h.create_group("data")
            data.attrs.update(
                dataset="colors-dense-1",
                protocol=VERSION,
                suite=NAME,
                split="train",
                total=HORIZON,
                num_demos=1,
                hz=HZ,
                observation_order="pre_action",
                image_orientation="upright",
            )
            group = data.create_group("demo_0")
            group.attrs.update(
                task_id=task_id,
                demo_id=demo_id,
                episode_id=task.episode_id,
                num_samples=HORIZON,
                task_digest=digest(task.record()),
                language=task.language,
            )
            for key in (
                "actions",
                "time",
                "robot_states",
                "states",
                "dones",
                "rewards",
                "terminal/states",
                "obs/proprio",
                "obs/joint_states",
                "obs/gripper_states",
                "obs/ee_states",
                "terminal/proprio",
                "terminal/ee_states",
            ):
                group.create_dataset(key, data=episode._group[key][:], fletcher32=True)
            for key, field in zip(("rgb", "wrist_rgb"), VIEWS, strict=True):
                for section in ("obs", "terminal"):
                    array = sample[section][key]
                    chunks = (50, 16, 16, 3) if section == "obs" else (16, 16, 3)
                    group.create_dataset(
                        section + "/" + field,
                        data=array,
                        chunks=chunks,
                        compression="gzip",
                        compression_opts=4,
                        fletcher32=True,
                    )
        with h5py.File(path, "r") as h:
            restored = DemoReader(h["data/demo_0"], HORIZON).read(wrist=True)
            for k in ("actions", "time"):
                require(
                    np.array_equal(restored[k], sample[k]), "Control readback failed"
                )
            for section in ("obs", "terminal"):
                require(
                    all(
                        np.array_equal(v, restored[section][k])
                        for k, v in sample[section].items()
                    ),
                    "Observation readback failed",
                )
        # Exclusive creation protects a destination that appeared during rendering.
        try:
            dest.hardlink_to(path)
        except FileExistsError:
            raise
        except OSError:
            from shutil import copyfileobj

            with path.open("rb") as source, dest.open("xb") as target:
                copyfileobj(source, target)
    return dest


def validate_structure(group):
    """Reject an inconsistent clock or missing control/terminal samples."""
    import numpy as np

    expected = {
        "states": (HORIZON, 71),
        "robot_states": (HORIZON, 8),
        "time": (HORIZON,),
        "actions": (HORIZON, 7),
        "obs/proprio": (HORIZON, 18),
        "obs/ee_states": (HORIZON, 6),
        "obs/joint_states": (HORIZON, 7),
        "obs/gripper_states": (HORIZON, 2),
        "terminal/states": (71,),
        "terminal/proprio": (18,),
        "terminal/ee_states": (6,),
        "dones": (HORIZON,),
        "rewards": (HORIZON,),
    }
    require(
        all(group[k].shape == shape for k, shape in expected.items()),
        "Invalid training trajectory dimensions",
    )
    ticks = group["cameras/step"]
    require(
        ticks.dtype.kind in "ui" and np.array_equal(ticks[:], TICKS),
        "Invalid paired camera timestamps",
    )
    for name in VIEWS:
        d = group["cameras"][name]
        require(
            d.shape == (len(TICKS), *IMAGE) and d.dtype == np.uint8,
            "Invalid matched camera",
        )
        for section, leading in (("obs", (HORIZON,)), ("terminal", ())):
            if name in group[section]:
                d = group[section][name]
                require(
                    d.shape == (*leading, *IMAGE) and d.dtype == np.uint8,
                    "Invalid dense camera",
                )


class MatchedReader(DemoReader):
    """Public observations only. Stored simulator states are used internally."""

    camera_steps = TICKS

    def __init__(self, group, task):
        super().__init__(group, HORIZON)
        self._task = task
        require(self.language == task.language, "Instruction changed")
        self.dense = all(
            name in group[section] for name in VIEWS for section in ("obs", "terminal")
        )
        self.camera_steps = tuple(range(HORIZON + 1)) if self.dense else TICKS

    def _decision_frames(self, field):
        import numpy as np

        frames = self._group["cameras"][field][:]
        require(
            frames.shape == (len(TICKS), *IMAGE) and frames.dtype == np.uint8,
            "Invalid paired camera stream",
        )
        return frames

    def read(self, start=0, stop=None, *, wrist=False):
        """Read any pre-action interval at 20 Hz. Missing camera ticks require sim."""
        import numpy as np

        if self.dense:
            return super().read(start, stop, wrist=wrist)
        start = _integer(start)
        stop = len(self) if stop is None else _integer(stop)
        sample = self._robot(start, stop, wrist)
        indices = list(range(start, stop))
        if stop == len(self):
            indices.append(stop)
        keys = ("rgb", "wrist_rgb") if wrist else ("rgb",)
        out = np.empty((len(indices), len(keys), *IMAGE), dtype=np.uint8)
        with ExitStack() as stack:
            render = None
            for row, i in enumerate(indices):
                if i % STRIDE == 0:
                    for col in range(len(keys)):
                        out[row, col] = self._group["cameras"][VIEWS[col]][i // STRIDE]
                else:
                    if render is None:
                        try:
                            from .matched_camera import cameras
                        except ModuleNotFoundError as exc:
                            raise ModuleNotFoundError(
                                "Use decisions() for recorded camera pairs or install colors-bench[sim] for dense reads.",
                                name=exc.name,
                            ) from exc
                        render = stack.enter_context(cameras(self._task))
                    out[row] = render(self._group["states"][i], wrist=wrist)
        for col, key in enumerate(keys):
            sample["obs"][key] = np.ascontiguousarray(out[: stop - start, col])
            if stop == len(self):
                sample["terminal"][key] = out[-1, col].copy()
        return sample
