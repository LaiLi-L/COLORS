"""Replay design fixed by the task registry. Results never drive the base selection."""

from collections import Counter, defaultdict
from functools import lru_cache
from random import Random

from colors.demonstrations import registered
from colors.protocol import require
from colors.station import digest, seed_for
from colors.training_design import CUBES, PAIRS, CORE, COPIES, scenes

DESIGN = "classic-1.1-replay-ten-percent-v1"


def _paired(name):
    """Select distinct prompt pairs before choosing a balanced slot rotation.

    Each task occurs in four pairings with four rotations per pairing. Match
    the ten percent quotas on each axis, with one or two draws per task.
    """
    blocks = defaultdict(list)
    for s in scenes(name)[::4]:
        blocks[s.axis].append(s)
    rng = Random(seed_for(DESIGN, name))
    target = {axis: len(items) * 4 // 10 for axis, items in blocks.items()}
    for _ in range(256):
        degree = Counter()
        chosen = []
        for axis in sorted(blocks, key=lambda k: (target[k], k)):
            todo = list(blocks[axis])
            rng.shuffle(todo)
            for __ in range(target[axis]):

                def priority(scene):
                    x, y = scene.task_ids
                    return (
                        max(degree[x], degree[y]) >= 2,
                        degree[x] + degree[y],
                        max(degree[x], degree[y]),
                    )

                item = min(todo, key=priority)
                todo.remove(item)
                chosen.append(item)
                degree.update(item.task_ids)
        if len(degree) == len(registered(name)) and max(degree.values()) <= 2:
            turns = {k: list(range(4)) * (n // 4) for k, n in target.items()}
            for v in turns.values():
                rng.shuffle(v)
            return frozenset(s.index + turns[s.axis].pop() for s in chosen)
    raise ValueError(f"Cannot construct balanced paired sample for {name}")


@lru_cache(maxsize=5)
def sampled_indices(name):
    """Select whole resets, with exactly 10% in each suite and comparison axis."""
    rows = scenes(name)
    if name in (PAIRS, CORE):
        picks = _paired(name)
    else:
        # The registry stores 50 consecutive scenes per cube triple.
        picks = frozenset(
            i + seed_for(DESIGN, name, i) % 10 for i in range(0, len(rows), 10)
        )
    chosen = [rows[i] for i in sorted(picks)]
    require(
        len(chosen) * 10 == len(rows)
        and Counter(s.axis for s in rows)
        == Counter(s.axis for s in chosen for _ in range(10)),
        "Wrong base sample size or comparison axis",
    )
    requests = Counter(
        (tid, did % 3 if name == CUBES else 0) for s in chosen for tid, did in s.refs
    )
    n = 3 if name == CUBES else 1
    per = COPIES[name] // n
    require(
        len(requests) == n * len(registered(name))
        and all(per // 10 <= v <= (per + 9) // 10 for v in requests.values()),
        "Missing or unbalanced instruction coverage",
    )
    return picks


def base_sample(scene):
    return scene.index in sampled_indices(scene.suite)


def retry_case(scene, manifest):
    """Include every group with a new layout or a conservative retry."""
    from colors.classic_data import groups

    slot = groups(scene.suite, manifest["number"]).index(scene)
    return bool(manifest["attempts"][slot] or manifest["slow"][slot])


def required(scene, manifest):
    return base_sample(scene) or retry_case(scene, manifest)


def plan_digest():
    return digest(
        dict(design=DESIGN, resets={n: sorted(sampled_indices(n)) for n in COPIES})
    )


@lru_cache(maxsize=5)
def camera_tasks(name):
    """Cover cube color/slot pairs, all paired factors and every sequence program."""
    tasks = registered(name)
    if name not in (CUBES, PAIRS, CORE):
        return tuple(range(len(tasks)))
    atoms = {
        i: set(enumerate(t.colors if name == CUBES else t.cell))
        for i, t in enumerate(tasks)
    }
    missing = set.union(*atoms.values())
    selected = [0]
    missing -= atoms.pop(0)
    while missing or len(selected) < (6 if name == CUBES else 18):
        k = min(
            atoms,
            key=lambda i: (
                -len(missing & atoms[i]),
                seed_for(DESIGN, name, "camera", i),
            ),
        )
        missing -= atoms.pop(k)
        selected.append(k)
    return tuple(sorted(selected))
