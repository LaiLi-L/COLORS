"""Reproducible training windows over the original five published HDF5 sets.

Only the index is sampled. Windows use the recorded prompt, actions, and
pre-action images. Use read_windows to materialize selected intervals.
"""

from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
from functools import lru_cache
from itertools import groupby, islice
from pathlib import Path
from random import Random

from .benchmark import load
from .catalog import describe
from .cube_data import open_task, release_root
from .cubes import SUITE as CUBES
from .demonstrations import demonstration_tasks
from .evaluate import horizon
from .fetch import _fetch_registered as fetch_demos
from .mixture import check_mixture
from .protocol import require
from .station import HZ, seed_for


_SEQUENCES = ("colors_order_language", "colors_length")
_SETS = (CUBES, "colors_pairs", "colors_core", *_SEQUENCES)


def _integer(value, *, minimum=0):
    require(
        type(value) is int and value >= minimum, f"Expected an integer >= {minimum}"
    )
    return value


@lru_cache(maxsize=len(_SETS))
def _train(name):
    require(name in _SETS, "Choose a published training suite")
    return load(name, split="train")


@lru_cache(maxsize=len(_SETS))
def _episodes(name):
    """Lightweight metadata index for a registered split, shared across epochs."""
    return tuple(
        tuple((t.episode_id, horizon(t)) for t in demonstration_tasks(name, tid))
        for tid in range(len(_train(name)))
    )


@lru_cache(maxsize=len(_SEQUENCES))
def _quartets(name):
    """Match equal-length prompts on one layout, balancing each action position.

    The unordered partition AB|CD puts AB, BA, CD and DC in one pair of
    pairs. For four moves, parity selects one legal suffix per prefix.
    Singletons on the same layout already form a complete quartet.
    """
    require(name in _SEQUENCES, "Choose Order or Length for same-scene batches")
    groups = defaultdict(list)
    for tid in range(len(_train(name))):
        for di, task in enumerate(demonstration_tasks(name, tid)):
            names = frozenset(o.name for o in task.objects)
            pair = frozenset(step[0] for step in task.steps[:2])
            partition = frozenset((pair, names - pair)) if len(task.steps) > 1 else None
            groups[task.family, len(task.steps), partition].append((tid, di, task))
    batches = []
    for group in groups.values():
        tasks = [task for _, _, task in group]
        base = tasks[0]
        names = {o.name for o in base.objects}
        require(
            len(names) == len(tasks) == len({task.language for task in tasks}) == 4
            and all(task.objects == base.objects for task in tasks)
            and all(
                {task.steps[k][0] for task in tasks} == names
                for k in range(len(base.steps))
            ),
            "Incomplete or unbalanced same-scene batch",
        )
        batches.append(
            tuple((tid, di, task.episode_id, horizon(task)) for tid, di, task in group)
        )
    require(
        len(batches) * 4 == describe(name).demonstrations, "Incomplete contrast roster"
    )
    return tuple(batches)


@dataclass(frozen=True)
class WindowRef:
    """Half-open interval in one training demonstration, without copied arrays."""

    suite: str
    task_id: int
    demo_id: int
    episode_id: str
    start: int
    stop: int
    window: int
    split: str = "train"

    @property
    def valid_length(self):
        return self.stop - self.start


def _order(size, *key):
    values = list(range(size))
    Random(seed_for("training-windows-1", *key)).shuffle(values)
    return values


def _starts(count, budget, repeat, seed, episode_id):
    """Keep reset and rotate through disjoint strata of the remaining timeline."""
    if budget is None:
        yield from range(count)
        return
    yield 0
    for j in range(budget - 1):
        left = 1 + j * (count - 1) // (budget - 1)
        right = 1 + (j + 1) * (count - 1) // (budget - 1)
        offset = seed_for("window-stratum-1", seed, episode_id, j)
        yield left + (repeat + offset) % (right - left)


def _hold_stop(commands, xyz, fingers):
    """End a training prefix after a one-second steady elevated pinch.

    Return an exclusive action index. The test at time t uses only observations
    through t and actions preceding t. This is a sampling rule, not a verdict.
    """
    import numpy as np

    n = len(commands)
    require(
        n > 0
        and commands.shape == (n,)
        and xyz.shape == (n, 3)
        and fingers.shape == (n, 2)
        and np.isfinite(xyz).all()
        and np.isfinite(fingers).all()
        and np.isin(commands, (-1, 1)).all(),
        "Invalid gripper command or pose",
    )
    aperture = np.abs(fingers[:, 0] - fingers[:, 1])
    closed = None
    for t in range(1, n):
        if commands[t - 1] < 0:
            closed = None
            continue
        if closed is None:
            closed = t - 1
        start = t - HZ
        if start < closed or xyz[start, 2] - xyz[closed, 2] < 0.08:
            continue
        if not 0.02 < aperture[start] < 0.06:
            continue
        displacement = xyz[start : t + 1] - xyz[start]
        if (
            np.linalg.norm(displacement, axis=1).max() <= 0.001
            and np.abs(aperture[start : t + 1] - aperture[start]).max() <= 0.001
        ):
            return t
    return n


def _grasp_stops(root):
    """Read compact pose and command arrays once per registered demonstration."""
    plan = fetch_demos(CUBES, None, root=root, dry_run=True)
    require(
        all(row["status"] == "verified" for row in plan["files"]),
        "Fetch all Cubes-Colors training files first",
    )
    stops = {}
    suite = _train(CUBES)
    for tid in range(len(suite)):
        with open_task(tid, root, verify=False) as h:
            for di, key in enumerate(suite.demo_groups(tid)):
                group = h[key]
                stops[tid, di] = _hold_stop(
                    group["actions"][:, 6],
                    group["obs/ee_pos"][:],
                    group["obs/gripper_states"][:],
                )
    return stops


def grasp_stop(episode):
    """Exclusive training endpoint for one open Cubes-Colors demonstration.

    Use the same one-second grasp criterion as TrainingSampler.grasp without
    requiring the other 19 files. A full-length result keeps every command.
    """
    require(
        any(task.language == episode.language for task in _train(CUBES)),
        "Expected a Cubes-Colors pick-and-hold demonstration",
    )
    record = episode.trajectory()
    return _hold_stop(
        record["actions"][:, 6],
        record["obs"]["ee_states"][:, :3],
        record["obs"]["proprio"][:, 7:9],
    )


class TrainingSampler:
    """Index pre-collected training demonstrations independently of storage.

    coverage emits every action once. balanced gives each suite the same
    number of visits and each visit a fixed number of windows including reset.
    """

    def __init__(self, suites, *, split="train", seed=0, allow_overlap=False):
        require(split == "train", "Only the registered train split has demonstrations")
        require(type(allow_overlap) is bool, "Expected boolean allow_overlap")
        if isinstance(suites, str):
            suites = (suites,)
        require(
            isinstance(suites, (tuple, list))
            and suites
            and all(name in _SETS for name in suites)
            and len(suites) == len(set(suites)),
            "Choose distinct published training suites",
        )
        self.suites = tuple(suites)
        self.seed = _integer(seed)
        self.mixtures = {}
        self._stops = None
        if len(self.suites) > 1:
            self.mixtures = {
                name: check_mixture(name, self.suites)
                for name in self.suites
                if name != CUBES
            }
            exposed = [name for name, row in self.mixtures.items() if row["overlap"]]
            require(
                allow_overlap or not exposed,
                f"Training overlap for {', '.join(exposed)}. Inspect colors.check_mixture "
                "before opting into a separate experiment with allow_overlap=True.",
            )

    def coverage(self, *, window=32, epoch=0):
        """Shuffle episodes and partition each into disjoint contiguous windows."""
        return self._sequential(_integer(window, minimum=1), _integer(epoch))

    def contrasts(self, *, window=32, epoch=0):
        """Return four initial windows per matched Order or Length batch.

        All four prompts start from the same scene. Each successive instruction
        position refers to every object once across the four demonstrations.
        """
        require(len(self.suites) == 1, "Choose one suite for same-scene batches")
        name = self.suites[0]
        batches = _quartets(name)
        window = _integer(window, minimum=1)
        epoch = _integer(epoch)
        result = []
        for index in _order(len(batches), self.seed, name, epoch, "quartets"):
            entries = batches[index]
            batch = []
            for j in _order(4, self.seed, name, epoch, index, "members"):
                tid, di, eid, length = entries[j]
                batch.append(
                    WindowRef(name, tid, di, eid, 0, min(window, length), window)
                )
            result.append(tuple(batch))
        return iter(result)

    def grasp(self, *, root=None, window=32, epoch=0):
        """Cover Cubes-Colors through a steady pinch, retaining the original time.

        The first call needs all 20 pinned training files. Reuse the sampler
        across epochs to retain its 1,000 exclusive endpoints. A short prefix
        ends without a terminal record. The evaluation horizon is unchanged.
        """
        require(self.suites == (CUBES,), "grasp requires Cubes-Colors alone")
        window = _integer(window, minimum=1)
        epoch = _integer(epoch)
        if self._stops is None:
            self._stops = _grasp_stops(release_root(root))
        return self._sequential(window, epoch, self._stops)

    def _sequential(self, window, epoch, stops=None):
        visits = [
            (name, tid, di, 0)
            for name in self.suites
            for tid in range(len(_train(name)))
            for di in range(describe(name).demos_per_task)
        ]
        return self._refs(visits, window, None, epoch, stops)

    def balanced(
        self, *, window=32, windows_per_demo=4, visits_per_suite=None, epoch=0
    ):
        """Rotate tasks and demonstrations without replacement within each cycle.

        For fixed arguments use epochs 0, 1, ... . Remainders continue into the
        next epoch. A budget of one selects only the first window of each visit.
        """
        window = _integer(window, minimum=1)
        budget = _integer(windows_per_demo, minimum=1)
        epoch = _integer(epoch)
        count = (
            max(len(_train(name)) for name in self.suites)
            if visits_per_suite is None
            else _integer(visits_per_suite, minimum=1)
        )
        visits = []
        for name in self.suites:
            suite = _train(name)
            require(
                (budget - 1) * window < min(horizon(t) for t in suite),
                "Window budget exceeds the shortest demonstration",
            )
            tasks = _order(len(suite), self.seed, name)
            copies = describe(name).demos_per_task
            demos = [_order(copies, self.seed, name, tid) for tid in range(len(suite))]
            for index in range(epoch * count, (epoch + 1) * count):
                visit, task_index = divmod(index, len(tasks))
                tid = tasks[task_index]
                repeat, demo_index = divmod(visit, copies)
                visits.append((name, tid, demos[tid][demo_index], repeat))
        return self._refs(visits, window, budget, epoch)

    def _refs(self, visits, window, budget, epoch, stops=None):
        for i in _order(len(visits), self.seed, epoch, "visits"):
            name, tid, di, repeat = visits[i]
            episode_id, length = _episodes(name)[tid][di]
            if stops is not None:
                length = stops[tid, di]
            count = (length + window - 1) // window
            for k in _starts(count, budget, repeat, self.seed, episode_id):
                start = k * window
                yield WindowRef(
                    name,
                    tid,
                    di,
                    episode_id,
                    start,
                    min(length, start + window),
                    window,
                )


def _identity(ref):
    require(
        isinstance(ref, WindowRef) and ref.split == "train" and ref.suite in _SETS,
        "Expected a registered train window",
    )
    return ref.suite, _integer(ref.task_id), _integer(ref.demo_id), ref.episode_id


def read_windows(refs, *, root=None, wrist=False):
    """Yield (reference, sample) with one open HDF5 per consecutive episode.

    Verify a file against the packaged digest on first use and again on a
    metadata change. Use a stable local data directory for the entire iterator.
    """
    root = release_root(root)
    verified = {}
    for (name, tid, di, episode_id), group in groupby(refs, key=_identity):
        suite = _train(name)
        task = suite.get_demo_task(tid, di)
        require(
            episode_id == task.episode_id, "Expected the registered training episode"
        )
        path = Path(suite.get_task_demonstration(tid, root=root))
        stat = path.stat()
        identity = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)
        if verified.get(path) != identity:
            plan = fetch_demos(name, tid, root=root, dry_run=True)
            require(plan["files"][0]["status"] == "verified", "Missing training data")
            verified[path] = identity
        with suite.open_demo(tid, di, root=root, verify=False) as reader:
            for ref in group:
                require(
                    _integer(ref.start) < _integer(ref.stop) <= len(reader)
                    and ref.valid_length <= _integer(ref.window, minimum=1),
                    "Window does not match the registered demonstration",
                )
                yield ref, reader.read(ref.start, ref.stop, wrist=wrist)


def _flatten_quartets(groups):
    for group in groups:
        require(
            isinstance(group, (tuple, list))
            and len(group) == 4
            and all(isinstance(r, WindowRef) for r in group),
            "Expected four training references",
        )
        first = group[0]
        roster = _quartets(first.suite)
        ids = {r.episode_id for r in group}
        require(
            all(
                (r.suite, r.start, r.stop, r.window)
                == (first.suite, 0, first.stop, first.window)
                for r in group
            )
            and any(ids == {eid for _, _, eid, _ in batch} for batch in roster),
            "Mismatched scene, duration or prompt set",
        )
        yield from group


def read_contrasts(groups, *, root=None, wrist=False):
    """Yield four (reference, sample) pairs after checking actual reset inputs.

    Only the reset is matched. Subsequent camera images and robot states can
    diverge as soon as each trajectory takes its first action.
    """
    import numpy as np

    fields = (
        ("rgb", "proprio", "wrist_rgb", "ee_states") if wrist else ("rgb", "proprio")
    )
    with closing(
        read_windows(_flatten_quartets(groups), root=root, wrist=wrist)
    ) as stream:
        while batch := tuple(islice(stream, 4)):
            base = batch[0][1]["obs"]
            require(
                len(batch) == 4
                and len({s["obs"]["language"] for _, s in batch}) == 4
                and all(
                    np.array_equal(s["obs"][key][0], base[key][0])
                    for _, s in batch[1:]
                    for key in fields
                ),
                "Contrast batch has different reset inputs or repeated instructions",
            )
            yield batch
