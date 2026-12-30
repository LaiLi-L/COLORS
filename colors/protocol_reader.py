"""Bounded training reads from a target-specific, namespaced selection."""

from contextlib import contextmanager
import os

from .benchmark import load
from .cubes import SUITE as CUBES
from .demo_reader import _integer
from .matched import NAME as MATCHED
from .protocol import require
from .station import HZ, digest


def _stamp(path):
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def _iter_chunks(view, refs, steps, stride, wrist, trim_hold, verify):
    """Verify each unchanged file once per pass."""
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
        source, tid, did = ref
        batch["source"] = source
        yield {"task_id": tid, "demo_id": did, **batch}


class _Original:
    """Read the registered files for a single suite."""

    def __init__(self, name, root):
        from .cube_data import demo_root, release_root

        self.name = name
        self._suite = load(name, split="train")
        if name == MATCHED and root is None:
            root = os.environ.get("COLORS_MATCHED_DATA")
        self.root = demo_root(root) if name == CUBES else release_root(root)
        if (self.root / name).is_dir():
            self.root = self.root / name

    def location(self, task_id, demo_id):
        from .cube_data import is_archive, task_file
        from .demonstrations import location

        if self.name == CUBES:
            path = self.root if is_archive(self.root) else task_file(self.root, task_id)
        else:
            path, _ = location(self._suite, task_id, root=self.root)
        return path, self._suite.demo_groups(task_id)[demo_id]

    def get_demo_task(self, task_id, demo_id):
        return self._suite.get_demo_task(task_id, demo_id)

    def open_demo(self, task_id, demo_id, *, verify):
        return self._suite.open_demo(task_id, demo_id, root=self.root, verify=verify)

    def _evidence(self, path, *ref):
        from .demonstrations import INDEX, MATCHED_INDEX

        name = {CUBES: "index.json", MATCHED: MATCHED_INDEX}.get(self.name, INDEX)
        index = path.parent / name
        return index if index.is_file() else path.with_suffix(".json")


class ProtocolReader:
    """Access only retained references. All operations use (source, task_id, demo_id)."""

    def __init__(self, plan, root, original_root):
        plan.binding()
        self._plan = plan
        self._root, self._original = root, original_root
        self._readers = {}
        self._allowed = {}
        for group in plan._groups:
            refs = tuple(r.ref for r in group)
            for row in group:
                self._allowed[row.ref] = (refs, row.task_digest)

    @property
    def plan(self):
        return self._plan

    def __len__(self):
        return len(self._allowed)

    def scene_refs(self):
        return self.plan.scene_refs()

    def refs(self):
        return self.plan.refs()

    def _ref(self, source, task_id, demo_id):
        ref = (source, _integer(task_id), _integer(demo_id))
        require(
            type(source) is str and ref in self._allowed,
            "Reference is outside this training plan",
        )
        return ref

    def _reader(self, source):
        if source not in self._readers:
            original = self._original if source == MATCHED else None
            self._readers[source] = _Original(
                source, original if original is not None else self._root
            )
        return self._readers[source]

    def same_scene(self, source, task_id, demo_id):
        return self._allowed[self._ref(source, task_id, demo_id)][0]

    def _evidence(self, path, source, *indices):
        return self._reader(source)._evidence(path)

    def _resolve(self, source, task_id, demo_id):
        ref = self._ref(source, task_id, demo_id)
        return ref, self._reader(source)

    def location(self, source, task_id, demo_id):
        ref, reader = self._resolve(source, task_id, demo_id)
        return reader.location(*ref[1:])

    def get_demo_task(self, source, task_id, demo_id):
        ref, reader = self._resolve(source, task_id, demo_id)
        task = reader.get_demo_task(*ref[1:])
        require(
            digest(task.record()) == self._allowed[ref][1],
            "Demo task does not match the training plan",
        )
        return task

    @contextmanager
    def open_demo(self, source, task_id, demo_id, *, verify=True):
        ref, reader = self._resolve(source, task_id, demo_id)
        with reader.open_demo(*ref[1:], verify=verify) as demo:
            task = getattr(demo, "_task", None)
            if task is None:
                task = reader.get_demo_task(*ref[1:])
            require(
                digest(task.record()) == self._allowed[ref][1]
                and demo.language == task.language,
                "Demo task does not match the training plan",
            )
            yield demo

    def get_demo(self, source, task_id, demo_id, *, wrist=False, verify=True):
        with self.open_demo(source, task_id, demo_id, verify=verify) as demo:
            return demo.read(wrist=wrist)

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
        """Yield one episode at a time. Explicit samples also pass the same membership check."""
        yield from _iter_chunks(
            self,
            self.refs() if refs is None else refs,
            steps,
            stride,
            wrist,
            trim_hold,
            verify,
        )
