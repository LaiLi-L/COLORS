"""Check robot contact with fixed props at archived 20 Hz poses by forward kinematics.

Object motion is irrelevant to robot vs. fixture distances. No dynamics are
integrated and the measured end-effector coordinates must match the recording.
"""

import argparse
from collections import Counter
from contextlib import contextmanager
import gc
from pathlib import Path

import h5py
import numpy as np

from colors.archive import file_hash
from colors.classic_data import _receipt
from colors.protocol import require
from colors.station import digest
from colors.training_design import COPIES, CORE, CUBES, ORDER, PAIRS, LENGTH, scenes
from scripts.audit_classic_archive import audit
from scripts.collect_matched import _init


@contextmanager
def examiner(name):
    """Use one robot and static arena, ignoring all object contacts."""
    import mujoco as mj

    scene = scenes(name)[0]
    with scene.prompts()[0].make_env() as w:
        names = [w.m.geom(i).name for i in range(w.m.ngeom)]
        obstacles = {"table_collision"}
        if name in (CUBES, PAIRS, CORE):
            obstacles.update(
                ("platform", "tray", "wall_x-1", "wall_x1", "wall_y-1", "wall_y1")
            )
        if name in (PAIRS, CORE):
            obstacles.add("marker")
        if name in (ORDER, LENGTH):
            obstacles.update("pad" + c for c in "ABCD")
        require(obstacles <= set(names), "Incorrect fixture list")
        a = [i for i, k in enumerate(names) if k.startswith(("gripper", "robot"))]
        b = [i for i, k in enumerate(names) if k in obstacles]
        pairs = np.zeros((len(names), len(names)), bool)
        pairs[np.ix_(a, b)] = True
        pairs[np.ix_(b, a)] = True
        tcp = w.d.site("gripper0_right_grip_site")

        def examine(g):
            q = np.vstack((g["obs/proprio"][:, :9], g["terminal/proprio"][:9]))
            ee = np.vstack((g["obs/ee_states"][:, :3], g["terminal/ee_states"][:3]))
            require(len(q) == len(ee) == len(g["actions"]) + 1, "Missing poses")
            max_error = 0.0
            pose = np.empty_like(ee, dtype=np.float64)
            count = Counter()
            ticks = []
            depth = 0.0
            for i, joint in enumerate(q):
                w.d.qpos[:9] = joint
                mj.mj_fwdPosition(w.m, w.d)
                pose[i] = tcp.xpos
                cells = w.d.contact
                ids = cells.geom
                mask = pairs[ids[:, 0], ids[:, 1]] & (cells.dist <= 0)
                if mask.any():
                    ticks.append(i)
                    for j in np.flatnonzero(mask):
                        key = " / ".join(sorted(names[k] for k in ids[j]))
                        count[key] += 1
                        depth = max(depth, -float(cells.dist[j]) * 1000)
            max_error = float(np.max(np.abs(pose - ee)))
            require(
                max_error < 1e-6 and not any(w.d.warning.number),
                f"Arm geometry or pose mismatch {max_error}",
            )
            return dict(
                samples=len(q),
                max_error_m=max_error,
                contacts=dict(count),
                ticks=ticks,
                depth_mm=depth,
            )

        yield examine
    gc.collect()


def validate(record, manifest):
    """Bind each pose scan to a specific shard, including its terminal states."""
    require(
        record["receipt"] == digest(manifest)
        and record["sha256"] == manifest["sha256"]
        and record["episodes"] == manifest["episodes"]
        and record["samples"] == manifest["steps"] + manifest["episodes"]
        and 0 <= record["max_error_m"] < 1e-6
        and isinstance(record["affected"], list),
        "Stale or incomplete fixture audit",
    )
    seen = set()
    for case in record["affected"]:
        ref = case["task_id"], case["demo_id"]
        ticks = case["ticks"]
        require(
            ref not in seen
            and case["contacts"]
            and ticks
            and sorted(set(ticks)) == ticks
            and 0 <= min(ticks) <= max(ticks) < case["samples"]
            and 0 <= case["max_error_m"] <= record["max_error_m"]
            and case["depth_mm"] >= 0,
            "Invalid fixture audit case",
        )
        seen.add(ref)
    require(len(seen) <= manifest["episodes"], "Too many fixture cases")


def inspect(args, name, number):
    path, metadata = _receipt(args.root, name, number)
    require(file_hash(path) == metadata["sha256"], "Invalid fixture audit source")
    cases = []
    samples = 0
    peak = 0
    with examiner(name) as check, h5py.File(path, "r") as file:
        rows = file["data"]
        require(len(rows) == metadata["episodes"], "Incomplete shard")
        for i in range(len(rows)):
            if (args.out / "pause").exists():
                return None
            group = rows[f"demo_{i}"]
            result = check(group)
            samples += result["samples"]
            peak = max(peak, result["max_error_m"])
            if result["ticks"]:
                cases.append(
                    dict(
                        task_id=int(group.attrs["task_id"]),
                        demo_id=int(group.attrs["demo_id"]),
                        **result,
                    )
                )
    require(samples == metadata["steps"] + metadata["episodes"], "Incomplete pose scan")
    result = dict(
        receipt=digest(metadata),
        sha256=metadata["sha256"],
        episodes=metadata["episodes"],
        samples=samples,
        max_error_m=peak,
        affected=cases,
    )
    validate(result, metadata)
    return result


if __name__ == "__main__":
    _init()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--suite", choices=tuple(COPIES))
    p.add_argument("--number", type=int)
    p.add_argument("--follow", action="store_true")
    audit(
        p.parse_args(),
        inspect,
        lambda r: f"poses={r['samples']} affected={len(r['affected'])}",
    )
