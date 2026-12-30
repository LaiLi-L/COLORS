"""Revise only tray placements. Preserve the original registered resets and pick actions."""

import argparse
import gc
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

from colors.benchmark import load
from colors.cube_contacts import clean, watch
from colors.demonstrations import _station_file
from colors.matched import NAME, REPEATS, settled_scenes, train_groups
from colors.matched_tray import TASKS, VERSION, metadata, profile
from colors.openpi import validate_world
from colors.protocol import require
from colors.station import canonical, digest, HORIZON
from scripts.check_storage import check
from scripts.collect_matched import _array_id, _init, _trace, approach_ok
from scripts.scene_workers import wait_for_memory


def source_paths(folder, tid, did):
    base = folder / f"{tid:03d}" / f"{did:03d}"
    return base.with_suffix(".npz"), base.with_suffix(".json")


def check_pick(original, task, states, pose, actions):
    """The first four motion phases, all gripper commands and the task are fixed."""
    timing = profile(task)["timing"]
    n = sum(timing[:4])
    require(
        original.attrs["episode_id"] == task.episode_id
        and original.attrs["task_digest"] == digest(task.record())
        and np.array_equal(original["actions"][:n], actions[:n])
        and np.array_equal(original["actions"][:, 6], actions[:, 6])
        and np.array_equal(original["states"][: n + 1], states[: n + 1])
        and np.array_equal(original["robot_states"][: n + 1], pose[: n + 1])
        and not np.array_equal(original["actions"][n:], actions[n:])
        and approach_ok(
            task, states, pose, actions, settled=task.family in settled_scenes()
        ),
        "Prompt, reset, pickup, gripper timing or approach changed",
    )
    return n


def inspect(folder, tid, did, original):
    path, receipt = source_paths(folder, tid, did)
    row = json.loads(receipt.read_bytes())
    task = train_groups()[tid][did]
    with np.load(path, allow_pickle=False) as z:
        data = {k: z[k] for k in ("states", "pose", "actions")}
    require(
        row["dataset"] == VERSION
        and row["task_id"] == tid
        and row["demo_id"] == did
        and row["episode"] == task.episode_id
        and row["manifest_digest"] == metadata(tid)["manifest_digest"]
        and row["strict"]
        and row["first_correct"]
        and clean(row["contacts"], HORIZON)
        and row["hashes"] == {k: _array_id(a) for k, a in data.items()}
        and row["pick"] == check_pick(original, task, **data),
        "Invalid tray placement record",
    )
    return row, data


def collect(out, tid, did, original):
    path, receipt = source_paths(out, tid, did)
    if receipt.exists():
        return inspect(out, tid, did, original)[0]
    task = train_groups()[tid][did]
    with task.make_env() as world:
        validate_world(world)
        with watch(world, HORIZON) as contacts:
            verdict, states, pose, actions = _trace(
                world, task, world.transfer(task.target, **profile(task))
            )
        require(
            verdict["strict"]
            and verdict["first_correct"]
            and clean(contacts, HORIZON)
            and world.d.maxuse_arena < world.m.narena // 2
            and not any(world.d.warning.number),
            f"Placement failed for {tid}/{did}: {contacts}, {verdict['failure']}",
        )
    data = dict(states=states, pose=pose, actions=actions)
    row = dict(
        dataset=VERSION,
        task_id=tid,
        demo_id=did,
        manifest_digest=metadata(tid)["manifest_digest"],
        episode=task.episode_id,
        pick=check_pick(original, task, **data),
        strict=bool(verdict["strict"]),
        first_correct=bool(verdict["first_correct"]),
        contacts=contacts,
        hashes={k: _array_id(a) for k, a in data.items()},
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as temp:
        payload, meta = Path(temp) / path.name, Path(temp) / receipt.name
        np.savez_compressed(payload, **data)
        meta.write_text(canonical(row), "utf8")
        payload.replace(path)
        meta.replace(receipt)
    return row


def main():
    _init()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--original", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--pilot", action="store_true")
    p.add_argument("--task", type=int, choices=TASKS)
    a = p.parse_args()
    a.out.mkdir(exist_ok=True, parents=True)
    check(100_000_000, destination=a.out)
    start = perf_counter()
    suite = load(NAME, split="train")
    count = 0
    for tid in TASKS if a.task is None else [a.task]:
        with _station_file(suite, tid, root=a.original, verify=True) as h:
            for did in range(1 if a.pilot else REPEATS):
                if not wait_for_memory(a.out, margin=2.0):
                    return
                row = collect(a.out, tid, did, h[f"data/demo_{did}"])
                count += 1
                if a.pilot or count % 10 == 0:
                    print(
                        f"{perf_counter() - start:.1f}s {count} demos {tid}/{did} pick={row['pick']} contact={row['contacts']['touching']}",
                        flush=True,
                    )
                gc.collect()


if __name__ == "__main__":
    main()
