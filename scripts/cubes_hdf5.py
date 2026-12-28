"""Export COLORS training demonstrations in a LIBERO-style per-task layout.

The script never adds ground-truth object states to public observations. Files
are written atomically and training can use complete tasks before the last file.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import gzip
import json
from pathlib import Path
import time
from tempfile import TemporaryDirectory

import h5py
import numpy as np
from PIL import Image

from colors.cube_data import (
    DEFAULT_ROOT,
    DATA_VERSION,
    plan,
    task_file,
    training_tasks,
    verify_task,
)
from colors.cubes import grade
from colors.dataset import fingerprint
from colors.openpi import payload, validate_world
from colors.production import read_attempt
from colors.protocol import require
from colors.station import HZ, HORIZON, canonical, digest
from scripts.check_storage import check as check_storage


def write_demo(group, path, task, w):
    check = read_attempt(task, path, deep=True)
    require(check["accepted"], "Rejected demonstration")
    with gzip.open(path / "states.json.gz", "rt", encoding="utf8") as f:
        measured = json.load(f)
    with np.load(path / "trace.npz") as trace:
        actions = trace["action"]
        q, v = trace["qpos"], trace["qvel"]
    w.task = w.env.task_spec = task
    w.reset()
    require(len(actions) == HORIZON, "Wrong horizon")
    views = np.empty((2, HORIZON + 1, 224, 224, 3), dtype=np.uint8)
    pos = np.empty((HORIZON + 1, 8), dtype=np.float32)
    states = []
    for i in range(HORIZON + 1):
        if i:
            w.step(actions[i - 1])
        if np.max(abs(q[i] - w.d.qpos)) > 1e-9 or np.max(abs(v[i] - w.d.qvel)) > 1e-9:
            raise ValueError(f"{task.episode_id} drift at {i}")
        states.append(w.state())
        obs = payload(w)
        views[0, i] = obs["observation/image"]
        views[1, i] = obs["observation/wrist_image"]
        pos[i] = obs["observation/state"]
    require(
        canonical(measured) == canonical(states) and grade(task, states)["strict"],
        "Replayed state or score changed",
    )
    for i, name in ((0, "initial.png"), (-1, "final.png")):
        with Image.open(path / name) as im:
            np.testing.assert_array_equal(views[0, i], np.asarray(im))
    require(all(v[0].std() > 5 for v in views), "Blank camera")
    proprio = np.c_[q[:, :9], v[:, :9]]
    public = group.create_group("obs")
    terminal = group.create_group("terminal")
    for key, imgs in zip(("agentview_rgb", "eye_in_hand_rgb"), views):
        public.create_dataset(
            key, data=imgs[:-1], compression="lzf", chunks=(1, 224, 224, 3)
        )
        terminal.create_dataset(key, data=imgs[-1], compression="lzf")
    public["proprio"] = proprio[:-1]
    public["joint_states"] = proprio[:-1, :7]
    public["gripper_states"] = proprio[:-1, 7:9]
    public["ee_states"] = pos[:-1, :6]
    public["ee_pos"] = pos[:-1, :3]
    public["ee_ori"] = pos[:-1, 3:6]
    terminal["proprio"] = proprio[-1]
    terminal["ee_states"] = pos[-1, :6]
    group["actions"] = actions
    group["time"] = np.arange(HORIZON) / HZ
    group["robot_states"] = pos[:-1]
    done = np.zeros(HORIZON, dtype=np.uint8)
    done[-1] = 1
    group["dones"] = done
    group["rewards"] = done.astype(np.float32)
    group.attrs.update(
        num_samples=HORIZON,
        language=task.language,
        episode_id=task.episode_id,
        seed=task.seed,
    )
    return [digest_bytes(v) for v in views] + [
        digest_bytes(x) for x in (actions, proprio, pos)
    ]


def digest_bytes(x):
    from hashlib import sha256

    return sha256(np.ascontiguousarray(x)).hexdigest()


def verify(path, tid, hashes):
    with h5py.File(path, "r") as file:
        data = file["data"]
        tasks = training_tasks(tid)
        require(
            data.attrs["dataset"] == DATA_VERSION
            and len(data) == len(tasks) == len(hashes),
            "Wrong task length",
        )
        for k, task in enumerate(tasks):
            demo = data[f"demo_{k}"]
            require(
                demo.attrs["language"] == task.language
                and demo.attrs["episode_id"] == task.episode_id,
                "Wrong query",
            )
            obs = demo["obs"]
            terminal = demo["terminal"]
            values = [
                np.concatenate((obs[key][:], terminal[key][...][None]))
                for key in ("agentview_rgb", "eye_in_hand_rgb")
            ]
            proprio = np.vstack((obs["proprio"][:], terminal["proprio"][:]))
            pose = np.c_[
                np.vstack((obs["ee_states"][:], terminal["ee_states"][:])),
                proprio[:, 7:9],
            ].astype(np.float32)
            require(
                [digest_bytes(x) for x in [*values, demo["actions"][:], proprio, pose]]
                == hashes[k],
                "HDF5 round-trip changed",
            )
            np.testing.assert_array_equal(pose[:-1], demo["robot_states"][:])


def check_destination(directory, tid):
    output = task_file(directory, tid)
    receipt = output.with_suffix(".json")
    if output.exists():
        require(receipt.is_file(), "An existing dataset has no receipt")
    else:
        require(
            not receipt.exists() and not (directory / "index.json").exists(),
            "Preserving a registered demonstration catalog. Rebuild with --out in a separate directory.",
        )
    return output


def build(job, *, destination=None):
    root, tid, wait = job
    tasks = training_tasks(tid)
    directory = root if destination is None else destination
    output = check_destination(directory, tid)
    receipt = output.with_suffix(".json")
    if output.exists():
        return verify_task(tid, directory)
    with TemporaryDirectory(dir=directory) as tmp, tasks[0].make_env() as w:
        validate_world(w)
        stage = Path(tmp) / output.name
        hashes = []
        with h5py.File(stage, "w") as h:
            data = h.create_group("data")
            data.attrs.update(
                dataset=DATA_VERSION,
                source="scripted",
                split="train",
                task_id=tid,
                num_demos=len(tasks),
                total=len(tasks) * HORIZON,
                hz=HZ,
                observation_order="pre_action",
                controller="Panda OSC_POSE delta + GRIP",
                image_orientation="upright",
            )
            for k, t in enumerate(tasks):
                source = root / "raw" / t.episode_id
                start = time.monotonic()
                while wait and not source.exists() and time.monotonic() - start < 1200:
                    time.sleep(2)
                hashes.append(write_demo(data.create_group(f"demo_{k}"), source, t, w))
                if (k + 1) % 5 == 0:
                    print(f"task {tid:02} {k + 1}/50", flush=True)
        verify(stage, tid, hashes)
        info = dict(
            task_id=tid,
            file=output.name,
            episodes=len(tasks),
            steps=HORIZON * len(tasks),
            sha256=fingerprint(stage),
            bytes=stage.stat().st_size,
            verified=digest(hashes),
        )
        require(
            not output.exists() and not receipt.exists(),
            "A concurrent export already exists",
        )
        stage.rename(output)
        with receipt.open("x", encoding="utf8") as stream:
            stream.write(canonical(info) + "\n")
        return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument(
        "--out",
        type=Path,
        help="Write HDF5 to a separate directory, keeping the original raw records in --root",
    )
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--wait", action="store_true")
    parser.add_argument("--task-id", type=int)
    args = parser.parse_args()
    require(
        (args.root / "plan.json").read_text() == canonical(plan()) + "\n",
        "Different training plan",
    )
    ids = range(20) if args.task_id is None else [args.task_id]
    # Original shards are ~1.01 GB. Include a margin for LZF and HDF5 metadata.
    dest = args.out or args.root
    missing = sum(not check_destination(dest, i).exists() for i in ids)
    check_storage(missing * 1_300_000_000, destination=dest)
    dest.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows = list(
            pool.map(
                partial(build, destination=dest),
                [(args.root, i, args.wait) for i in ids],
            )
        )
    if len(rows) == 20:
        index = dict(dataset=DATA_VERSION, plan_digest=digest(plan()), files=rows)
        catalog = dest / "index.json"
        if catalog.exists():
            require(
                json.loads(catalog.read_text(encoding="utf8")) == index,
                "Different existing catalog",
            )
        else:
            with catalog.open("x", encoding="utf8") as stream:
                stream.write(json.dumps(index, indent=2) + "\n")
        print(
            "Verified",
            len(rows),
            "tasks",
            sum(r["episodes"] for r in rows),
            "demos",
            sum(r["bytes"] for r in rows),
            "bytes",
            flush=True,
        )


if __name__ == "__main__":
    main()
