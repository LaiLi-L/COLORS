"""Collect or replay registered training tasks and write lossless HDF5 shards.

Supply --source to reuse a frozen run. With no source, perform a fresh scripted
rollout followed by an independent replay. An error stops the shard in either
case. Validation, test and diagnostic tasks are never demonstration sources.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import h5py
import numpy as np
from PIL import Image

from colors import describe, list_suites
from colors.demo_reader import DemoReader
from colors.cubes import SUITE as CUBES
from colors.dataset import fingerprint
from colors.demonstrations import (
    VERSION,
    INDEX,
    shard_name,
    shard_metadata,
    validate_shard,
    receipt,
    shard_tasks,
)
from colors.evaluate import horizon, score
from colors.openpi import payload, validate_world
from colors.production import record
from colors.protocol import require
from colors.station import HZ, canonical, digest
from colors.validation import check_trace
from scripts.check_storage import check
from scripts.repack_cubes import image_options

NAMES = tuple(n for n in list_suites(category="benchmark") if n != CUBES)


def _hashes(arrays):
    return {k: sha256(np.ascontiguousarray(v)).hexdigest() for k, v in arrays.items()}


def replay(task, folder):
    """Recompute events and compare every state, not just the final pose."""
    meta = json.loads((folder / "result.json").read_text(encoding="utf8"))
    require(
        meta["task_digest"] == digest(task.record())
        and meta["score"]["strict"]
        and meta.get("policy_error") is None
        and not meta.get("observed", {}).get("issues"),
        f"Unverified source {task.episode_id}",
    )
    n = horizon(task)
    with gzip.open(folder / "states.json.gz", "rt", encoding="utf8") as f:
        recorded = json.load(f)
    check_trace(task.record(), folder, meta, recorded, n)
    with np.load(folder / "trace.npz", allow_pickle=False) as trace:
        actions, q, v = trace["action"], trace["qpos"], trace["qvel"]
    views = np.empty((2, n + 1, 224, 224, 3), np.uint8)
    pose = np.empty((n + 1, 8), np.float32)
    frames = []
    with task.make_env() as w:
        validate_world(w)
        for i in range(n + 1):
            if i:
                w.step(actions[i - 1])
            require(
                np.max(np.abs(q[i] - w.d.qpos)) <= 1e-9
                and np.max(np.abs(v[i] - w.d.qvel)) <= 1e-9,
                f"Physics drift at {task.episode_id} frame {i}",
            )
            frames.append(w.state())
            obs = payload(w)
            views[0, i] = obs["observation/image"]
            views[1, i] = obs["observation/wrist_image"]
            pose[i] = obs["observation/state"]
    require(
        canonical(frames) == canonical(recorded)
        and canonical(score(task, frames)) == canonical(meta["score"]),
        f"Changed motion or verdict for {task.episode_id}",
    )
    require(all(view[0].std() > 5 for view in views), "Blank camera")
    last = folder / "final.png"
    if not last.exists():
        last = folder / f"after-{len(task.steps)}.png"
    for i, path in ((0, folder / "initial.png"), (-1, last)):
        with Image.open(path) as im:
            np.testing.assert_array_equal(views[0, i], np.asarray(im))
    proprio = np.c_[q[:, :9], v[:, :9]]
    dones = np.zeros(n, dtype=np.uint8)
    dones[-1] = 1
    arrays = {
        "actions": actions,
        "time": np.arange(n) / HZ,
        "robot_states": pose[:-1],
        "dones": dones,
        "rewards": dones.astype(np.float32),
        "obs/proprio": proprio[:-1],
        "obs/joint_states": proprio[:-1, :7],
        "obs/gripper_states": proprio[:-1, 7:9],
        "obs/ee_states": pose[:-1, :6],
        "obs/ee_pos": pose[:-1, :3],
        "obs/ee_ori": pose[:-1, 3:6],
        "terminal/proprio": proprio[-1],
        "terminal/ee_states": pose[-1, :6],
    }
    for key, imgs in zip(("agentview_rgb", "eye_in_hand_rgb"), views, strict=True):
        arrays[f"obs/{key}"] = imgs[:-1]
        arrays[f"terminal/{key}"] = imgs[-1]
    return meta["physics"], arrays


def write_episode(group, tid, task, source):
    with TemporaryDirectory(dir=Path(group.file.filename).parent) as tmp:
        if source is None:
            folder = Path(tmp)
            record(task, folder)
        else:
            folder = source / task.episode_id
        physics, arrays = replay(task, folder)
        group.attrs.update(
            task_id=tid,
            task_digest=digest(task.record()),
            episode_id=task.episode_id,
            language=task.language,
            num_samples=horizon(task),
            physics=physics,
        )
        for key, a in arrays.items():
            group.create_dataset(key, data=a, **image_options(a))
        return _hashes(arrays)


def verify_content(path, tasks, metadata, checks):
    with h5py.File(path, "r") as h:
        data = h["data"]
        validate_shard(data, metadata, tasks)
        for i, task in enumerate(tasks):
            g = data[f"demo_{i}"]
            cameras = {
                "obs/agentview_rgb": sha256(),
                "obs/eye_in_hand_rgb": sha256(),
            }
            for part in DemoReader(g, horizon(task)).windows(50, wrist=True):
                cameras["obs/agentview_rgb"].update(part["obs"]["rgb"])
                cameras["obs/eye_in_hand_rgb"].update(part["obs"]["wrist_rgb"])
            for k, ref in checks[i].items():
                actual = (
                    cameras[k]
                    if k in cameras
                    else sha256(np.ascontiguousarray(g[k][...]))
                )
                require(
                    actual.hexdigest() == ref,
                    f"Array changed in {task.episode_id} at {k}",
                )


def build(job):
    name, number, source, out = job
    size = describe(name).shard_size
    start = number * size
    tasks = shard_tasks(name, start)
    copies = describe(name).demos_per_task
    require(tasks, "Invalid training shard")
    metadata = shard_metadata(name, tasks, start)
    path = out / shard_name(name, number)
    rec = path.with_suffix(".json")
    if path.is_file():
        return receipt(path, metadata)
    require(
        not rec.exists() and not (out / INDEX).exists(), "Existing receipt without HDF5"
    )
    with TemporaryDirectory(dir=out, prefix=".build-") as tmp:
        stage = Path(tmp) / path.name
        with h5py.File(stage, "x") as h:
            data = h.create_group("data")
            data.attrs.update(metadata)
            checks = []
            for i, task in enumerate(tasks):
                checks.append(
                    write_episode(
                        data.create_group(f"demo_{i}"),
                        start + i // copies,
                        task,
                        source,
                    )
                )
                print(
                    name, start + i // copies, "replayed", task.episode_id, flush=True
                )
        verify_content(stage, tasks, metadata, checks)
        info = dict(
            suite=name,
            file=path.name,
            first_task=start,
            episodes=len(tasks),
            steps=metadata["total"],
            bytes=stage.stat().st_size,
            sha256=fingerprint(stage),
            manifest_digest=metadata["manifest_digest"],
            verified=digest(checks),
        )
        stage.rename(path)
        with rec.open("x", encoding="utf8") as f:
            f.write(canonical(info) + "\n")
    print("verified", path.name, info["bytes"], flush=True)
    return info


def jobs_for(name, source, out):
    spec = describe(name)
    return [
        (name, i, source, out)
        for i in range((spec.splits["train"] + spec.shard_size - 1) // spec.shard_size)
    ]


def finalize(out):
    rows = []
    for name in NAMES:
        for job in jobs_for(name, None, out):
            require((out / shard_name(name, job[1])).is_file(), "Missing HDF5 shard")
            rows.append(build(job))
    bundle = dict(dataset=VERSION, files=rows)
    dest = out / INDEX
    if dest.is_file():
        require(
            json.loads(dest.read_text(encoding="utf8")) == bundle,
            "Collection has changed",
        )
    else:
        with dest.open("x", encoding="utf8", newline="\n") as f:
            f.write(json.dumps(bundle, indent=2) + "\n")
    print(
        "Verified",
        sum(r["episodes"] for r in rows),
        "episodes,",
        sum(r["steps"] for r in rows),
        "steps",
    )
    return bundle


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_mutually_exclusive_group(required=True)
    sub.add_argument("--suite", choices=NAMES)
    sub.add_argument("--finalize", action="store_true")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--source", type=Path)
    p.add_argument("--workers", type=int, choices=(1, 2, 3, 4), default=1)
    p.add_argument("--shard", type=int)
    args = p.parse_args()
    out = args.out
    if args.finalize:
        if args.source is not None or args.shard is not None:
            p.error("Finalization checks all completed shards")
        finalize(out)
        return
    jobs = jobs_for(args.suite, args.source, out)
    if args.shard is not None:
        require(0 <= args.shard < len(jobs), "Invalid shard number")
        jobs = [jobs[args.shard]]
    out.mkdir(exist_ok=True, parents=True)

    def preflight(batch):
        steps = sum(
            horizon(task)
            for name, number, _, _ in batch
            if not (out / shard_name(name, number)).exists()
            for task in shard_tasks(name, number * describe(name).shard_size)
        )
        check(steps * 310_000 + 200_000_000, destination=out)

    if args.workers == 1:
        for job in jobs:
            preflight([job])
            build(job)
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            for start in range(0, len(jobs), args.workers):
                batch = jobs[start : start + args.workers]
                preflight(batch)
                list(pool.map(build, batch))


if __name__ == "__main__":
    main()
