"""Measure training-set coverage and timing from the distributed HDF5s, without a simulator."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

import colors
from colors.cube_data import open_task
from colors.cubes import SUITE as CUBES
from colors.demo_reader import DemoReader
from colors.demonstrations import _station_file
from colors.evaluate import horizon
from colors.protocol import require
from colors.station import HZ, HORIZON

SUITES = colors.list_suites(category="benchmark")
WINDOW = 10


def _motion(actions, proprio, ee, *, hold):
    """Check sign and subsequent finger motion independently of task scoring."""
    n = len(actions)
    require(
        n % HORIZON == 0
        and ee.shape == (n + 1, 6)
        and proprio.shape == (n + 1, 18)
        and np.isfinite(ee).all()
        and np.isfinite(proprio).all(),
        "Invalid trajectory length or state",
    )
    g = actions[:, 6]
    require(np.isin(g, (-1, 1)).all() and g[0] == -1, "Unexpected gripper command")
    close = np.flatnonzero(np.diff(g) > 0) + 1
    release = np.flatnonzero(np.diff(g) < 0) + 1
    atoms = np.arange(n // HORIZON)
    require(
        np.array_equal(close // HORIZON, atoms)
        and np.array_equal(release // HORIZON, [] if hold else atoms)
        and (hold or np.all(close < release)),
        "Missing or out-of-sequence gripper transitions",
    )
    aperture = np.abs(proprio[:, 7] - proprio[:, 8])
    for at, direction in ((close, -1), (release, 1)):
        require(np.all(at + WINDOW <= n), "Gripper event too late to verify")
        delta = direction * (aperture[at + WINDOW] - aperture[at])
        require(np.all(delta > 0), "Finger positions disagree with gripper direction")
    distance = np.linalg.norm(ee[WINDOW:, :3] - ee[:-WINDOW, :3], axis=1)
    return dict(
        close=(close % HORIZON).tolist(),
        release=(release % HORIZON).tolist(),
        translation_at_limit=int((np.abs(actions[:, :3]) >= 0.99999).any(axis=1).sum()),
        under_1mm=int((distance < 0.001).sum()),
        windows=len(distance),
        steps=n,
    )


def inspect_episode(group, task, hold):
    """Use the public reader, cross-check the redundant raw arrays and hash both reset views."""
    n = horizon(task)
    episode = DemoReader(group, n)
    require(episode.language == task.language, "Instruction mismatch")
    expected = np.zeros(n)
    expected[-1] = 1
    for key in ("dones", "rewards"):
        require(np.array_equal(group[key][:], expected), f"Invalid {key}")
    rgb = None
    props, poses, actions = [], [], []
    # Read all camera blocks once. Do not retain the raw images in the report.
    for part in episode.windows(50, wrist=True):
        obs = part["obs"]
        if rgb is None:
            rgb = tuple(sha256(obs[k][0]).hexdigest() for k in ("rgb", "wrist_rgb"))
        for key in ("rgb", "wrist_rgb"):
            frames = obs[key]
            require(
                np.all(frames.max(axis=(1, 2, 3)) > frames.min(axis=(1, 2, 3))),
                "Blank frame",
            )
        props.append(obs["proprio"])
        poses.append(obs["ee_states"])
        actions.append(part["actions"])
        if "terminal" in part:
            terminal = part["terminal"]
            for key in ("rgb", "wrist_rgb"):
                require(
                    terminal[key].max() > terminal[key].min(), "Blank terminal frame"
                )
            props.append(terminal["proprio"][None])
            poses.append(terminal["ee_states"][None])
    proprio = np.concatenate(props)
    ee = np.concatenate(poses)
    actions = np.concatenate(actions)
    for key, a in (
        ("obs/joint_states", proprio[:-1, :7]),
        ("obs/gripper_states", proprio[:-1, 7:9]),
        ("obs/ee_pos", ee[:-1, :3]),
        ("obs/ee_ori", ee[:-1, 3:]),
        ("robot_states", np.c_[ee[:-1], proprio[:-1, 7:9]].astype(np.float32)),
    ):
        require(np.array_equal(group[key][:], a), f"Misaligned {key}")
    return dict(
        id=task.episode_id,
        prompt=task.language,
        rgb=rgb,
        **_motion(actions, proprio, ee, hold=hold),
    )


def measurements(name, root):
    spec = colors.describe(name)
    suite = colors.load(name, split="train")
    for first in range(0, len(suite), spec.shard_size):
        print(name, "train", first, file=sys.stderr, flush=True)
        source = (
            open_task(first, root)
            if name == CUBES
            else _station_file(suite, first, root=root, verify=True)
        )
        with source as h:
            for tid in range(first, min(first + spec.shard_size, len(suite))):
                for di, key in enumerate(suite.demo_groups(tid)):
                    task = suite.get_demo_task(tid, di)
                    yield inspect_episode(h[key], task, name == CUBES)


def summarize(rows):
    views = defaultdict(set)
    for row in rows:
        views[row["rgb"]].add(row["prompt"])

    def events(key):
        counts = Counter(i for row in rows for i in row[key])
        return {str(i): v for i, v in sorted(counts.items())}

    unique = len({row["id"] for row in rows})
    require(unique == len(rows) and unique > 0, "Missing or duplicate demonstrations")
    return dict(
        episodes=len(rows),
        prompts=len({row["prompt"] for row in rows}),
        initial_image_pairs=len(views),
        initial_image_pairs_with_multiple_prompts=sum(
            len(s) > 1 for s in views.values()
        ),
        distinct_image_pair_and_prompt=sum(map(len, views.values())),
        close_step_within_atom=events("close"),
        release_step_within_atom=events("release"),
        **{
            k: sum(r[k] for r in rows)
            for k in ("steps", "translation_at_limit", "under_1mm", "windows")
        },
    )


def audit(names, root):
    result = dict(
        version=colors.__version__,
        hz=HZ,
        atom_steps=HORIZON,
        displacement_interval=WINDOW,
        suites={},
    )
    for name in names:
        rows = list(measurements(name, root))
        require(
            len(rows) == colors.describe(name).demonstrations,
            "Incomplete training suite",
        )
        result["suites"][name] = summarize(rows)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--suite", choices=SUITES)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    result = audit([args.suite] if args.suite else SUITES, args.root)
    text = json.dumps(result, indent=2, ensure_ascii=False)
    if args.out:
        with args.out.open("x", encoding="utf8", newline="\n") as f:
            f.write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
