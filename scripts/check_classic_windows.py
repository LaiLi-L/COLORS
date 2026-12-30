"""Audit 4 Hz policy inputs, 20 Hz action targets and finger responses in each shard."""

import argparse
from collections import Counter
from pathlib import Path

import h5py
import numpy as np

from colors.archive import file_hash
from colors.classic_data import ClassicReader, STRIDE, _receipt, groups
from colors.demo_reader import VIEWS
from colors.protocol import require
from colors.station import HZ, digest
from colors.training_design import COPIES, CUBES
from scripts.audit_classic_archive import audit
from scripts.audit_training import _motion


def check_batch(batch, trace, end, *, hold, stride=STRIDE):
    require(0 < stride <= HZ, "Invalid training stride")
    actions = trace["actions"]
    n = len(actions)
    start = np.arange(0, end, stride)
    valid = np.arange(HZ)[None, :] + start[:, None] < end
    obs = batch["obs"]
    require(
        batch["mask"].dtype == bool
        and np.array_equal(batch["mask"], valid)
        and np.array_equal(batch["time"], trace["time"][start])
        and all(
            np.array_equal(obs[k], trace["obs"][k][start])
            for k in ("proprio", "ee_states")
        )
        and obs["language"] == trace["obs"]["language"],
        "Window contains stale observations or wrong masks",
    )
    labels = batch["actions"]
    require(
        labels.shape == (len(start), HZ, 7)
        and np.all(labels[~valid] == 0)
        and np.array_equal(labels[:, :stride].reshape(-1, 7)[:end], actions[:end])
        and np.array_equal(labels[1:, :-stride], labels[:-1, stride:]),
        "Prediction horizon is shifted, padded incorrectly or incomplete",
    )
    robot, ee = (
        np.vstack((trace["obs"][k], trace["terminal"][k]))
        for k in ("proprio", "ee_states")
    )
    metrics = _motion(actions, robot, ee, hold=hold)
    # Every requested gripper transition has a frame on or before it and a
    # subsequent physical response inside the training prefix.
    events = np.flatnonzero(np.diff(actions[:, -1])) + 1
    left = (events // stride) * stride
    aperture = np.abs(robot[:, 7] - robot[:, 8])
    require(
        (hold or end == n)
        and max(events) + 10 <= end
        and np.array_equal(
            labels[events // stride, events - left, -1], actions[events, -1]
        ),
        "Gripper event is missing from training windows",
    )
    response = 1000 * np.abs(aperture[events + 10] - aperture[events])
    prefix = np.linalg.norm(ee[10 : end + 1, :3] - ee[: end - 9, :3], axis=1)
    return dict(
        episodes=1,
        controls=n,
        active=end,
        windows=len(start),
        valid_labels=int(valid.sum()),
        masked_labels=int((~valid).sum()),
        closes=len(metrics["close"]),
        releases=len(metrics["release"]),
        saturated=metrics["translation_at_limit"],
        under_mm_raw=metrics["under_1mm"],
        intervals_raw=metrics["windows"],
        under_mm_active=int((prefix < 0.001).sum()),
        intervals_active=len(prefix),
        min_gripper_motion_mm=float(response.min()),
    )


def inspect(args, name, number):
    path, manifest = _receipt(args.root, name, number)
    require(file_hash(path) == manifest["sha256"], "Shard integrity failure")
    rows = Counter()
    response = []
    with h5py.File(path, "r") as h:
        for scene, attempt in zip(
            groups(name, number), manifest["attempts"], strict=True
        ):
            if (args.out / "pause").exists():
                return None
            for i, task in enumerate(scene.prompts(attempt)):
                g = h[f"data/demo_{rows['episodes']}"]
                ep = ClassicReader(g, task, scene, i, attempt)
                sample = ep.chunks(HZ, stride=STRIDE, wrist=True)
                stats = check_batch(
                    sample, ep.trajectory(), ep.active_steps, hold=name == CUBES
                )
                for key, field in zip(("rgb", "wrist_rgb"), VIEWS, strict=True):
                    saved = g["cameras"][field][:]
                    interior = saved[:, 37:186]
                    require(
                        np.array_equal(sample["obs"][key], saved[: stats["windows"]])
                        and (
                            interior.max(axis=(1, 2, 3)) > interior.min(axis=(1, 2, 3))
                        ).all(),
                        "Shifted or empty observation",
                    )
                    del interior, saved
                response.append(stats.pop("min_gripper_motion_mm"))
                rows.update(stats)
                del sample, ep
    require(
        rows["episodes"] == manifest["episodes"]
        and rows["controls"] == manifest["steps"],
        "Incorrect training batch size",
    )
    return dict(
        receipt=digest(manifest),
        sha256=manifest["sha256"],
        **rows,
        min_gripper_motion_mm=min(response),
    )


def validate(row, manifest, *, active, grasps, hold):
    require(
        row["receipt"] == digest(manifest)
        and row["sha256"] == manifest["sha256"]
        and row["episodes"] == manifest["episodes"]
        and row["controls"] == manifest["steps"]
        and row["active"] == active
        and row["closes"] == grasps
        and row["releases"] == (0 if hold else grasps)
        and row["min_gripper_motion_mm"] > 0
        and 0 <= row["saturated"] <= row["controls"]
        and 0 <= row["under_mm_active"] <= row["under_mm_raw"] <= row["intervals_raw"]
        and row["under_mm_active"] <= row["intervals_active"]
        and row["intervals_raw"] == row["controls"] - 9 * row["episodes"]
        and row["intervals_active"] == active - 9 * row["episodes"]
        and active <= STRIDE * row["windows"] < active + STRIDE * row["episodes"]
        and row["valid_labels"] + row["masked_labels"] == HZ * row["windows"]
        and row["valid_labels"] >= active
        and row["masked_labels"] >= 0,
        "Incomplete training window or motion evidence",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--suite", choices=tuple(COPIES))
    p.add_argument("--number", type=int)
    p.add_argument("--follow", action="store_true")
    audit(
        p.parse_args(),
        inspect,
        lambda r: f"windows={r['windows']} closes={r['closes']} releases={r['releases']}",
    )
