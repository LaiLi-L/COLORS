"""Portable Studio references. Resolve each reference using the Python registry."""

from functools import lru_cache
import json
from pathlib import Path

from .benchmark import load
from .catalog import describe
from .cubes import CubeTask, SUITE as CUBES
from .protocol import require

VERSION = "colors-task-1"
CATALOG_KEYS = {"version", "kind", "suite", "split", "task_id", "variant", "episode_id"}
DEMO_KEYS = {"version", "kind", "suite", "task_id", "demo_id", "episode_id"}
CUBE_KEYS = {
    "version",
    "kind",
    "colors",
    "target",
    "seed",
    "positions_mm",
    "sizes_mm",
    "jitter_mm",
}


@lru_cache(maxsize=32)
def _partition(name, split):
    return load(name, split=split)


@lru_cache(maxsize=2)
def _paraphrases(split):
    return {
        (t.family, t.order): t
        for t in load("colors_order_language", split=split, template="reversed-mention")
    }


def variants(name, split, t):
    if name == CUBES:
        rows = {color: t.for_color(color) for color in t.colors}
        if split == "test":
            rows["swap"] = t.swap_target(
                t.colors[(t.colors.index(t.target_color) + 1) % 3]
            )
        return rows
    if name == "colors_order_language" and split in ("id", "test"):
        return {"main": t, "paraphrase": _paraphrases(split)[t.family, t.order]}
    return {"main": t}


def _custom(config):
    require(set(config) == CUBE_KEYS, "Unexpected fields in a custom cube scene")
    colors = config["colors"]
    positions = config["positions_mm"]
    sizes = config["sizes_mm"]
    jitter = config["jitter_mm"]
    seed = config["seed"]
    require(
        isinstance(colors, list)
        and all(isinstance(c, str) for c in colors)
        and isinstance(config["target"], str),
        "Supply named colours",
    )
    require(
        type(seed) is int and 0 <= seed < 2**31,
        "Seed must be an integer from 0 to 2147483647",
    )
    require(
        type(jitter) is int and 0 <= jitter <= 30, "Jitter must be 0 to 30 millimetres"
    )
    require(
        isinstance(positions, list)
        and isinstance(sizes, list)
        and len(positions) == len(sizes) == len(colors)
        and all(
            isinstance(p, list)
            and len(p) == 2
            and all(type(v) is int and abs(v) <= 250 for v in p)
            for p in positions
        )
        and all(type(s) is int and 32 <= s <= 48 for s in sizes),
        "Supply integer millimetres for every cube position and side",
    )
    return CubeTask(
        tuple(colors),
        config["target"],
        seed=seed,
        positions=tuple((x / 1000, y / 1000) for x, y in positions),
        sizes=tuple(s / 1000 for s in sizes),
        jitter=jitter / 1000,
        group="diagnostic",
    )


def _unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate keys in task configuration")
    return result


def task_reference(name, task_id=0, *, split=None, variant=None, demo_id=None):
    """Select a registered task or training episode for use in Studio or Python."""
    spec = describe(name)
    name = spec.name
    base = dict(version=VERSION, suite=name, task_id=task_id)
    require(type(task_id) is int, "Task IDs must be integers")
    if demo_id is not None:
        require(
            split in (None, "train")
            and variant is None
            and spec.demonstrations > 0
            and type(demo_id) is int,
            "A recorded demonstration specifies its own training prompt and layout",
        )
        t = _partition(name, "train").get_demo_task(task_id, demo_id)
        return dict(
            base, kind="demonstration", demo_id=demo_id, episode_id=t.episode_id
        )
    if split is None:
        split = "test" if spec.category == "benchmark" else "diagnostic"
    require(split in spec.splits, f"Use one of {tuple(spec.splits)} for {name}")
    task = _partition(name, split).get_task(task_id)
    choices = variants(name, split, task)
    if variant is None:
        variant = task.target_color if name == CUBES else "main"
    require(
        isinstance(variant, str) and variant in choices,
        f"Choose a variant from {tuple(choices)}",
    )
    return dict(
        base,
        kind="registered",
        split=split,
        variant=variant,
        episode_id=choices[variant].episode_id,
    )


def load_task(config):
    """Load an exported JSON file or object. The input never specifies a file to execute."""
    if isinstance(config, (Path, str)):
        path = Path(config)
        require(path.stat().st_size <= 4096, "Task configuration exceeds 4 KiB")
        config = json.loads(path.read_text(encoding="utf8"), object_pairs_hook=_unique)
    require(
        isinstance(config, dict) and config.get("version") == VERSION,
        "Unknown task configuration",
    )
    if config.get("kind") == "cubes":
        return _custom(config)
    if config.get("kind") == "demonstration":
        require(
            set(config) == DEMO_KEYS
            and type(config["suite"]) is str
            and type(config["episode_id"]) is str
            and type(config["task_id"]) is int
            and type(config["demo_id"]) is int,
            "Invalid demonstration reference",
        )
        name = config["suite"]
        spec = describe(name)
        require(
            name == spec.name
            and spec.demonstrations
            and 0 <= config["task_id"] < spec.splits["train"]
            and 0 <= config["demo_id"] < spec.demos_per_task,
            "Unknown training task or demonstration",
        )
        task = _partition(name, "train").get_demo_task(
            config["task_id"], config["demo_id"]
        )
        require(
            task.episode_id == config["episode_id"], "Training demonstration changed"
        )
        return task
    require(
        set(config) == CATALOG_KEYS
        and config["kind"] == "registered"
        and all(type(config[k]) is str for k in CATALOG_KEYS - {"task_id"})
        and type(config["task_id"]) is int,
        "Invalid task reference",
    )
    name, split = config["suite"], config["split"]
    spec = describe(name)
    require(
        name == spec.name
        and split in spec.splits
        and 0 <= config["task_id"] < spec.splits[split],
        "Unregistered task or split",
    )
    task = _partition(name, split)[config["task_id"]]
    options = variants(name, split, task)
    variant = config["variant"]
    require(
        variant in options and options[variant].episode_id == config["episode_id"],
        "Task variant or episode ID changed",
    )
    return options[variant]
