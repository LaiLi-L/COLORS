"""Length extrapolation on independent pad destinations, separate from parity tests."""

from collections import Counter
from itertools import permutations
from pathlib import Path
from random import Random
import gzip
import json
from tempfile import TemporaryDirectory
from .sequence import ROLES, four
from .program import TaskProgram, Selector, Step, Relation, order_edges, restore_program
from .program_score import grade_program
from .protocol import require
from .station import seed_for, canonical, HORIZON
from .trials import freeze
from .validation import read_manifest


def length_tasks(partition="eval", seed=2909, layout=0):
    require(partition in ("train", "val", "id", "test", "eval"), "Unknown length split")
    region = "eval" if partition in ("id", "test", "eval") else partition
    base = four("ABCD", scope="length-" + region, seed=seed, layout=layout)
    lengths = {"eval": range(1, 5), "test": (3, 4)}.get(partition, (1, 2))
    orders = ["".join(p) for n in lengths for p in permutations(ROLES, n)]
    layout_seed = seed_for("sequence-0.1", seed, "length-" + region, layout)
    Random(seed_for("length-order", seed, layout, region)).shuffle(orders)
    for order in orders:
        nodes = tuple(
            Step(k, "STACK", Selector(*ROLES[k]), Relation("on", "pad" + k))
            for k in order
        )
        group = (
            ("id" if len(order) <= 2 else "test") if partition == "eval" else partition
        )
        yield TaskProgram(
            f"{base.family}-{order}",
            base.family,
            base.objects,
            nodes,
            order_edges(nodes),
            "pads",
            "p3-length",
            group,
            layout_seed,
            seed_for("colour", layout_seed),
        )


def audit_lengths(entries):
    from .corpus import layout_key

    counts = Counter()
    owner = {}
    words = set()
    for row in entries:
        t = restore_program(row)
        word = "".join(t.order)
        group = t.group
        require(
            t.arena == "pads"
            and t.scope == "p3-length"
            and group in ("train", "val", "id", "test"),
            "Unexpected length task",
        )
        require(
            (len(word) <= 2) == (group != "test") and t.before == order_edges(t.nodes),
            "Length leakage",
        )
        require((group, word) not in words, "Repeated order")
        words.add((group, word))
        for node in t.nodes:
            obj = t.item(t.bindings[node.id])
            require(
                (obj.color, obj.shape) == ROLES[node.id]
                and node.goal == Relation("on", "pad" + node.id),
                "Role relabelling",
            )
        region = "eval" if group in ("id", "test") else group
        for k in (t.family, layout_key(row)):
            require(
                owner.setdefault(k, region) == region, "Length split shares a layout"
            )
        counts[group] += 1
    require(counts == dict(train=16, val=16, id=16, test=48), "Missing length programs")
    return counts


def execute_length(root, limit=None):
    from .production import record

    tasks = list(length_tasks())
    root = freeze(
        root, tasks, "scripted", dict(suite="length-0.1", seed=2909, layout=0)
    )
    done = 0
    for i, t in enumerate(tasks):
        path = root / t.episode_id
        if path.exists():
            continue
        if limit is not None and done >= limit:
            break
        with TemporaryDirectory(dir=root, prefix=".pending-") as tmp:
            stage = Path(tmp) / "ready"
            stage.mkdir()
            record(t, stage)
            stage.rename(path)
        done += 1
        print(i + 1, len(tasks), t.episode_id, flush=True)
    return score_length(root, partial=bool(limit))


def score_length(root, partial=False):
    from .production import read_attempt

    root = Path(root)
    h, raw = read_manifest(root)
    tasks = list(length_tasks())
    require(
        h["policy"] == "scripted"
        and canonical(raw) == canonical([t.record() for t in tasks]),
        "Wrong length evaluation set",
    )
    audit_lengths(
        [t.record() for g in ("train", "val", "eval") for t in length_tasks(g)]
    )
    initial = set()
    rows = []
    for t in tasks:
        path = root / t.episode_id
        if not path.exists() and partial:
            continue
        read_attempt(t, path, True)
        meta = json.loads((path / "result.json").read_text())
        initial.add(meta["initial_physics"])
        full = meta["score"]
        with gzip.open(path / "states.json.gz", "rt", encoding="utf8") as f:
            states = json.load(f)
        capped = grade_program(t, states[: 2 * HORIZON + 1])
        rows.append(
            dict(
                id=t.episode_id,
                group=t.group,
                order="".join(t.order),
                length=len(t.order),
                full=full["strict"],
                full_prefix=full["prefix"],
                capped=capped["strict"],
                capped_prefix=capped["prefix"],
                events=full["events"],
            )
        )
    require(len(initial) <= 1, "Different length trial snapshots")
    by_length = {}
    for k in range(1, 5):
        sub = [r for r in rows if r["length"] == k]
        if sub:
            by_length[k] = dict(
                n=len(sub),
                **{x: sum(r[x] for r in sub) for x in ("full", "capped")},
                **{
                    x: sum(r[x] for r in sub) / len(sub)
                    for x in ("full_prefix", "capped_prefix")
                },
            )
    result = dict(
        n=len(rows),
        missing=len(tasks) - len(rows),
        by_length=by_length,
        families=len(initial),
        full_budget="200 actions per instructed transfer",
        capped_budget="post hoc truncation at 400 actions, no replanning",
    )
    if not partial:
        (root / "summary.json").write_text(json.dumps(result, indent=2))
        (root / "results.jsonl").write_text("".join(canonical(r) + "\n" for r in rows))
    print(result)
    return result
