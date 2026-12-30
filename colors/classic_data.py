"""The five classic suites in data edition 1.2. Shards keep each prompt group together."""

from functools import lru_cache
from contextlib import contextmanager
from pathlib import Path
import json

from .demo_reader import DemoReader, IMAGE, VIEWS, _integer
from .demonstrations import registered
from .station import HZ, digest
from .training import Training
from .training_paths import available_file, suite_directory, training_filename
from .protocol import require
from .training_design import VERSION, COPIES, CUBES, PAIRS, CORE, ORDER, LENGTH, scenes

INDEX = "classic-index.json"
STRIDE = 5
GROUPS_PER_SHARD = {CUBES: 50, PAIRS: 40, CORE: 40, ORDER: 3, LENGTH: 5}


def camera_stride(name, demo_id):
    """Demo 0 for every instruction has every frame, including each cube target."""
    return 1 if demo_id < (3 if name == CUBES else 1) else STRIDE


def shard_count(name):
    size = GROUPS_PER_SHARD[name]
    return (len(scenes(name)) + size - 1) // size


def shard_name(name, number):
    require(
        name in GROUPS_PER_SHARD
        and type(number) is int
        and 0 <= number < shard_count(name),
        "Unknown training shard",
    )
    return training_filename(name, number)


def _path(root, name, number):
    return available_file(
        suite_directory(root, name), name, number, f"{name}-{VERSION}-{number:03d}.hdf5"
    )


def groups(name, number):
    shard_name(name, number)
    start = number * GROUPS_PER_SHARD[name]
    return scenes(name)[start : start + GROUPS_PER_SHARD[name]]


@lru_cache(maxsize=5)
def _lookup(name):
    result = {}
    for number in range(shard_count(name)):
        row = 0
        for block in groups(name, number):
            for i, ref in enumerate(block.refs):
                require(ref not in result, "Duplicate task and demonstration")
                result[ref] = number, row, block, i
                row += 1
    return result


def locate(name, task_id, demo_id):
    key = _integer(task_id), _integer(demo_id)
    try:
        return _lookup(name)[key]
    except KeyError:
        raise IndexError("Training task or demonstration index out of range") from None


class ClassicReader(DemoReader):
    """Pre-action windows at 20 Hz and recorded camera decisions at 4 Hz."""

    def __init__(self, group, task, scene, i, attempt):
        import numpy as np
        from .evaluate import horizon

        tid, did = scene.refs[i]
        n = horizon(task)
        super().__init__(group, n)
        self._task = task
        self.active_steps = _integer(group.attrs["active_steps"])
        self.camera_stride = camera_stride(scene.suite, did)
        self.dense = self.camera_stride == 1
        self.camera_steps = tuple(range(0, n + 1, self.camera_stride))
        expected = dict(
            task_id=tid,
            demo_id=did,
            episode_id=task.episode_id,
            language=task.language,
            task_digest=digest(task.record()),
            camera_stride=self.camera_stride,
            num_samples=n,
            scene=scene.index,
            attempt=attempt,
        )
        require(
            all(group.attrs[k] == v for k, v in expected.items()),
            "Wrong demonstration binding",
        )
        require(
            0 < self.active_steps <= n
            and (self.active_steps == n or scene.suite == CUBES),
            "Invalid training length",
        )
        size = 1 + 18 + 13 * len(task.objects)
        require(
            group["states"].shape == (n, size)
            and group["terminal/states"].shape == (size,),
            "Invalid simulation states",
        )
        grip = self._actions[:, -1]
        changes = np.diff(grip)
        require(
            (abs(grip) == 1).all()
            and grip[0] == -1
            and (changes == 2).sum() == len(task.steps)
            and (changes == -2).sum() == len(task.steps) - int(scene.suite == CUBES),
            "Invalid gripper phases",
        )
        if scene.suite == CUBES:
            # qpos starts after the clock, nine robot joints and each preceding free joint.
            object_id = [o.name for o in task.objects].index(task.steps[0][0])
            z = 1 + 9 + 7 * object_id + 2
            height = group["states"][:, z]
            goal = group["terminal/states"][z]
            below = np.flatnonzero(height < goal - 0.003)
            require(
                np.isfinite(height).all()
                and np.isfinite(goal)
                and len(below) > 0
                and below[-1] + 1 + HZ == self.active_steps
                and np.all(grip[self.active_steps - HZ :] == 1),
                "Training prefix does not end one second after the lift",
            )
        require(
            np.array_equal(group["cameras/step"][:], np.arange(0, n + 1, STRIDE)),
            "Invalid recorded camera times",
        )
        for field in VIEWS:
            views = group["cameras"][field]
            require(
                views.shape == (n // STRIDE + 1, *IMAGE) and views.dtype == np.uint8,
                "Invalid camera dimensions",
            )
            if self.dense:
                self._camera("obs", field)
                self._camera("terminal", field)

    def _decision_frames(self, field):
        return self._group["cameras"][field][:][:: HZ // STRIDE].copy()

    def _chunk_frames(self, field, offsets, stride, end):
        if stride % STRIDE == 0:
            return self._group["cameras"][field][:][offsets // STRIDE]
        return super()._chunk_frames(field, offsets, stride, end)

    def read(self, start=0, stop=None, *, wrist=False):
        """Read all requested control ticks. Recreate intermediate views from exact states."""
        import numpy as np
        from contextlib import ExitStack

        if self.dense:
            return super().read(start, stop, wrist=wrist)
        start = _integer(start)
        stop = len(self) if stop is None else _integer(stop)
        sample = self._robot(start, stop, wrist)
        ticks = range(start, stop + int(stop == len(self)))
        keys = ("rgb", "wrist_rgb") if wrist else ("rgb",)
        images = np.empty((len(ticks), len(keys), *IMAGE), np.uint8)
        with ExitStack() as stack:
            w = None
            cameras = self._group["cameras"]
            for row, tick in enumerate(ticks):
                if tick % STRIDE == 0:
                    for col in range(len(keys)):
                        images[row, col] = cameras[VIEWS[col]][tick // STRIDE]
                    continue
                if w is None:
                    try:
                        from .matched_camera import restore
                        from .openpi import WRIST
                        from .vision import resize

                        w = stack.enter_context(self._task.make_env())
                    except ModuleNotFoundError as exc:
                        raise ModuleNotFoundError(
                            "Use chunks() to read recorded views or install the sim extra for 20 Hz windows.",
                            name=exc.name,
                        ) from exc
                restore(w, self._group["states"][tick])
                for col, cam in enumerate(("desk", WRIST) if wrist else ("desk",)):
                    images[row, col] = resize(w.render(cam))
        for col, key in enumerate(keys):
            sample["obs"][key] = np.ascontiguousarray(images[: stop - start, col])
            if stop == len(self):
                sample["terminal"][key] = images[-1, col].copy()
        return sample


@lru_cache(maxsize=256)
def _shard_counts(name, number):
    from .evaluate import horizon

    tasks = registered(name)
    steps = frames = count = 0
    for scene in groups(name, number):
        for tid, did in scene.refs:
            length = horizon(tasks[tid])
            count += 1
            steps += length
            frames += length // camera_stride(name, did) + 1
    return count, steps, frames


def public_receipt(row):
    """Expose data and recipe bindings without the collection machine's metadata."""
    return {
        key: row[key]
        for key in (
            "version",
            "suite",
            "number",
            "file",
            "bytes",
            "sha256",
            "episodes",
            "steps",
            "views",
            "calls",
            "content",
            "source",
            "attempts",
            "slow",
        )
    }


@lru_cache(maxsize=1)
def _installed():
    """The packaged collection can be used with just one HDF5 file."""
    index = Path(__file__).parent / "resources" / INDEX
    if not index.is_file():
        return None
    info = json.loads(index.read_bytes())
    rows = info["files"]
    names = [shard_name(name, k) for name in COPIES for k in range(shard_count(name))]
    require(
        info["dataset"] == VERSION
        and [r["file"] for r in rows] == names
        and digest(rows) == info["digest"],
        "Invalid installed classic index",
    )
    return {r["file"]: r for r in rows}


def _receipt(root, name, number):
    path = _path(root, name, number)
    filename = shard_name(name, number)
    pins = _installed()
    sidecar = path.with_suffix(".json")
    if sidecar.is_file():
        rec = json.loads(sidecar.read_bytes())
        if rec.get("file") == path.name and path.name != filename:
            rec = dict(rec, file=filename)
        if pins is not None:
            require(
                digest(public_receipt(rec)) == digest(pins[filename]),
                "Training receipt differs from the installed classic index",
            )
    elif pins is not None:
        rec = pins[filename]
    else:
        raise FileNotFoundError(
            f"Include {sidecar.name} or install the reader with {INDEX}"
        )
    block = groups(name, number)
    size = _shard_counts(name, number)
    require(
        rec["version"] == VERSION
        and rec["suite"] == name
        and rec["number"] == number
        and rec["file"] == filename
        and rec["bytes"] == path.stat().st_size
        and (rec["episodes"], rec["steps"], rec["views"]) == size
        and 0 < rec["calls"] <= rec["views"]
        and all(
            isinstance(rec[k], str)
            and len(rec[k]) == 64
            and all(c in "0123456789abcdef" for c in rec[k])
            for k in ("source", "sha256", "content")
        )
        and len(rec["attempts"]) == len(rec["slow"]) == len(block)
        and all(type(n) is int and 0 <= n < 64 for n in rec["attempts"])
        and all(type(s) is bool for s in rec["slow"]),
        "Unexpected shard or receipt",
    )
    return path, rec


class ClassicTraining(Training):
    """A local view over an expanded training split. Only the selected shard is required."""

    def __init__(self, name, root):
        require(name in COPIES, "Choose one of the five classic training suites")
        self.name, self.root = name, Path(root)
        self.split, self.version = "train", VERSION
        self.tasks = registered(name)
        self.n_tasks = len(self.tasks)
        self.demos_per_task = COPIES[name]
        self.demonstrations = self.n_tasks * self.demos_per_task

    def scene_refs(self):
        for scene in scenes(self.name):
            yield scene.refs

    def refs(self):
        for refs in self.scene_refs():
            yield from refs

    def location(self, task_id, demo_id=0):
        shard, row, _, _ = locate(self.name, task_id, demo_id)
        return _path(self.root, self.name, shard), f"data/demo_{row}"

    def same_scene(self, task_id, demo_id=0):
        return locate(self.name, task_id, demo_id)[2].refs

    def get_demo_task(self, task_id, demo_id=0):
        shard, _, scene, i = locate(self.name, task_id, demo_id)
        _, rec = _receipt(self.root, self.name, shard)
        attempt = rec["attempts"][scene.index % GROUPS_PER_SHARD[self.name]]
        return scene.prompts(attempt)[i]

    @contextmanager
    def open_demo(self, task_id, demo_id=0, *, verify=True):
        import h5py
        from .archive import file_hash

        shard, row, scene, i = locate(self.name, task_id, demo_id)
        path, rec = _receipt(self.root, self.name, shard)
        if verify:
            require(file_hash(path) == rec["sha256"], "Shard checksum mismatch")
        attempt = rec["attempts"][scene.index % GROUPS_PER_SHARD[self.name]]
        task = scene.prompts(attempt)[i]
        with h5py.File(path, "r") as h:
            root = h["data"]
            require(
                root.attrs["dataset"] == VERSION
                and root.attrs["suite"] == self.name
                and root.attrs["split"] == "train"
                and root.attrs["shard"] == shard
                and root.attrs["manifest_digest"] == rec["source"]
                and root.attrs["observation_order"] == "pre_action"
                and root.attrs["image_orientation"] == "upright"
                and root.attrs["num_demos"] == rec["episodes"]
                and root.attrs["total"] == rec["steps"]
                and root.attrs["source"] == "scripted"
                and root.attrs["hz"] == HZ
                and root.attrs["camera_stride"] == STRIDE
                and len(root) == rec["episodes"],
                "Unexpected training shard",
            )
            yield ClassicReader(root[f"demo_{row}"], task, scene, i, attempt)
