from dataclasses import dataclass, asdict
from itertools import product
from operator import index
from random import Random
from .cubes import STORAGE_ID, SUITE as CUBES

VERSION = "tiny-0.1"
# Positions in observer coordinates, metres above tabletop.
PALETTE = {"red": (0.64, 0.044, 0.042), "blue": (0.045, 0.18, 0.66)}
SHAPES = ("cube", "cylinder")
SIDES = {"left": -0.12, "right": 0.12}


@dataclass(frozen=True)
class Object:
    name: str
    shape: str
    rgb: tuple
    xy: tuple


@dataclass(frozen=True)
class Task:
    episode_id: str
    family: str
    cell: tuple
    level: str
    objects: tuple
    steps: tuple  # (object name, relation, anchor)
    language: str
    protocol: str = VERSION

    def record(self):
        return asdict(self)

    def make_env(self):
        from .world import World

        return World(self)


def tiny():
    for i, cell in enumerate(product(PALETTE, SHAPES, SIDES)):
        color, shape, side = cell
        other = next(s for s in SHAPES if s != shape)
        for layout in range(2):
            key = 43 + 2 * i + layout
            rng = Random(key)
            slots = [
                (x + rng.uniform(-0.009, 0.009), -0.052 + rng.uniform(-0.012, 0.012))
                for x in (-0.145, 0, 0.145)
            ]
            rng.shuffle(slots)
            names = ["obj0", "obj1", "obj2"]
            rng.shuffle(names)
            family = f"tiny-{key}"
            for level, value in (("far", 0.89), ("near", 0.23)):
                target = PALETTE[color]
                light = tuple(v + (1 - v) * value for v in target)
                specs = [(shape, target), (shape, light), (other, target)]
                objs = tuple(
                    sorted(
                        (
                            Object(n, s, rgb, xy)
                            for n, (s, rgb), xy in zip(names, specs, slots)
                        ),
                        key=lambda o: o.name,
                    )
                )
                yield Task(
                    f"{family}-{level}",
                    family,
                    cell,
                    level,
                    objs,
                    ((names[0], side, "reference"),),
                    f"Move the darker of the two {shape}s to the {side} of the grey marker.",
                )


def towers():
    objs = (
        Object("obj0", "cube", PALETTE["red"], (-0.13, -0.055)),
        Object("obj1", "cylinder", PALETTE["blue"], (0.13, -0.055)),
    )
    steps = (("obj0", "on", "left"), ("obj1", "on", "right"))
    clauses = [
        "put the red cube on the left base",
        "put the blue cylinder on the right base",
    ]
    for order, stride in [("AB", 1), ("BA", -1)]:
        yield Task(
            "towers-" + order,
            "towers-43",
            (order,),
            "control",
            objs,
            steps[::stride],
            "First " + ", then ".join(clauses[::stride]) + ".",
        )


class Suite:
    def __init__(self, tasks, *, name=None, split=None, fold=None, template=None):
        self.name = name
        self.split = split
        self.fold = fold
        self.template = template
        self.tasks = tuple(tasks)
        self.n_tasks = len(self.tasks)

    def __len__(self):
        return self.n_tasks

    def __iter__(self):
        return iter(self.tasks)

    def get_task(self, task_id):
        try:
            if isinstance(task_id, bool):
                raise TypeError
            task_id = index(task_id)
        except TypeError:
            raise IndexError("task_id must be an integer index") from None
        if not 0 <= task_id < self.n_tasks:
            raise IndexError(f"task_id must be in [0, {self.n_tasks})")
        return self.tasks[task_id]

    def __getitem__(self, task_id):
        return self.get_task(task_id)

    def make(self, task_id=0):
        """Open one environment without reparsing the full certified catalog."""
        from .evaluate import Environment

        return Environment(self.get_task(task_id))

    def get_task_init_states(self, task_id):
        """Matched training tasks expose all recorded starting layouts."""
        task = self.get_task(task_id)
        if self.name == "colors_matched" and self.split == "train":
            from .matched import train_groups

            return tuple(d.objects for d in train_groups()[index(task_id)])
        return (task.objects,)

    def get_task_demonstration(self, task_id, *, root=None):
        """Return the HDF5 containing this task. See demo_groups for group paths."""
        if self.name and self.name != CUBES:
            from .demonstrations import location

            return str(location(self, task_id, root=root)[0])
        from .cube_data import demo_path, check_task

        task = self.get_task(task_id)
        check_task(index(task_id), task)
        return str(demo_path(index(task_id), root))

    def demos(self, task_id, *, root=None, wrist=False, verify=True):
        """Stream public observations, actions and terminal frames one episode at a time."""
        if self.name and self.name != CUBES:
            from .demonstrations import episodes

            return episodes(self, task_id, root=root, wrist=wrist, verify=verify)
        from .cube_data import episodes, check_task

        task = self.get_task(task_id)
        check_task(index(task_id), task)
        return episodes(index(task_id), root=root, wrist=wrist, verify=verify)

    def demo_groups(self, task_id):
        """Ordered HDF5 group paths for a local demonstration file."""
        from .demonstrations import group_paths

        return group_paths(self, task_id)

    def get_demo_task(self, task_id, demo_id=0):
        """Resolve the exact recorded prompt and starting layout for action replay."""
        from .demonstrations import demo_task

        return demo_task(self, task_id, demo_id)

    def open_demo(self, task_id, demo_id=0, *, root=None, verify=True):
        """Open one checked episode for random-access windows or sequential reads."""
        from .demonstrations import open_demo

        return open_demo(self, task_id, demo_id, root=root, verify=verify)

    def get_demo(self, task_id, demo_id=0, *, root=None, wrist=False, verify=True):
        """Read a chosen demonstration without decoding the preceding episodes."""
        with self.open_demo(task_id, demo_id, root=root, verify=verify) as episode:
            return episode.read(wrist=wrist)


SUITES = (
    CUBES,
    "colors_matched",
    "colors_tiny",
    "colors_towers",
    "colors_station",
    "colors_questions",
    "colors_core",
    "colors_sequence",
    "colors_order_language",
    "colors_twins",
    "colors_compass",
    "colors_pairs",
    "colors_length",
)


def suite_name(name):
    """Resolve a display title or a shard prefix to its stable protocol ID."""
    if name == STORAGE_ID or (isinstance(name, str) and name.lower() == CUBES.lower()):
        return CUBES
    if isinstance(name, str) and name.startswith("Primitives-"):
        from .training_paths import suite_ids

        return suite_ids().get(name, name)
    return name


def load(
    name="colors_tiny",
    *,
    manifest=None,
    split=None,
    fold=None,
    template=None,
    seed=None,
):
    """Fetch an immutable suite. Core uses only screened, frozen physical episodes."""
    name = suite_name(name)
    if name not in SUITES:
        raise ValueError(f"Unknown suite {name!r}, choose from {SUITES}")
    if name == "colors_matched":
        from .matched import partition

        if any(x is not None for x in (manifest, fold, template, seed)):
            raise ValueError("Matched layouts and wording are fixed by the protocol")
        split = "test" if split is None else split
        return Suite(partition(split), name=name, split=split)
    if name == CUBES:
        from .cubes import tasks, DEFAULT_SEED

        if any(x is not None for x in (manifest, fold, template)):
            raise ValueError("Use seed for the cubes layout")
        if seed is None:
            seed = 1 if split == "train" else DEFAULT_SEED
        split = "test" if split is None else split
        return Suite(tasks(seed, split), name=name, split=split)
    if seed is not None:
        raise ValueError(f"Only {CUBES} accepts a layout seed")
    if name == "colors_order_language":
        from .order_language import suite

        if manifest is not None:
            raise ValueError("P3 layouts are defined by the registered suite")
        opts = dict(
            fold=0 if fold is None else fold,
            split="eval" if split is None else split,
            template="direct" if template is None else template,
        )
        return Suite(suite(**opts), name=name, **opts)
    if fold is not None or template is not None:
        raise ValueError("fold and template apply to colors_order_language")
    if name == "colors_core":
        from .catalog import core_tasks
        from .corpus import reference_tasks
        from .eligibility import load_frozen

        if manifest is None and split in ("train", "val"):
            return Suite(reference_tasks(split), name=name, split=split, fold=0)
        if split not in (None, "id", "test", "eval"):
            raise ValueError("A certified evaluation manifest accepts id, test or eval")
        external = core_tasks() if manifest is None else load_frozen(manifest)
        return Suite(
            (t for t in external if split in (None, "eval") or t.group == split),
            name=name,
            split=split or "eval",
            fold=0 if manifest is None else None,
        )
    if name == "colors_pairs" and manifest is None:
        from .binary import pair_tasks

        split = "test" if split is None else split
        return Suite(pair_tasks(split), name=name, split=split, fold=0)
    if name == "colors_length" and manifest is None:
        from .length import length_tasks

        split = "eval" if split is None else split
        return Suite(length_tasks(split), name=name, split=split)
    if (
        name in ("colors_twins", "colors_compass", "colors_questions")
        and split == "diagnostic"
    ):
        split = None
    if manifest is not None or split is not None:
        raise ValueError("Unsupported manifest or split for this suite")
    if name in ("colors_twins", "colors_compass"):
        from .packs import twins, compass

        return Suite(
            twins() if name == "colors_twins" else compass(),
            name=name,
            split="diagnostic",
        )
    if name == "colors_sequence":
        from .sequence import orders

        return Suite(orders())
    if name == "colors_station":
        from .station import suite_tasks

        return Suite(suite_tasks(scope="coverage", seed=1831))
    if name == "colors_questions":
        from .contrast import selection_suite

        return Suite(selection_suite(), name=name, split="diagnostic")
    return Suite({"colors_tiny": tiny, "colors_towers": towers}[name]())
