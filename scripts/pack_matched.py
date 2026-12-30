"""Assemble, read back and pin the 120 task shards of Primitives-Contrasts."""

from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from tempfile import TemporaryDirectory
from time import perf_counter
import argparse
import json

import h5py
import numpy as np

from colors.dataset import fingerprint
from colors.demonstrations import (
    MATCHED_INDEX,
    MATCHED_VERSION,
    shard_metadata,
    shard_name,
    validate_shard,
)
from colors.matched import NAME, VERSION, REPEATS, CELLS, train_groups
from colors.matched_data import (
    STRIDE,
    TICKS,
    VIEWS,
    IMAGE,
    MatchedReader,
    validate_structure,
)
from colors.protocol import require
from colors.station import HORIZON, HZ, canonical, digest
from scripts.collect_matched import _array_id, _init, approach_ok
from scripts.repack_cubes import image_options
from scripts.check_storage import check


def block_key(task):
    return task.family.split("-a", 1)[0].removeprefix("grid-")


def _source(task, physics, cameras, *, dense=False):
    key = block_key(task)
    folder = physics / key
    record = json.loads((folder / "result.json").read_text(encoding="utf8"))
    require(
        task.scope == "train"
        and task.group == "train"
        and record["version"] == VERSION
        and record["key"] == key,
        "Not a training trace",
    )
    matches = [
        (j, r) for j, r in enumerate(record["rows"]) if r["id"] == task.episode_id
    ]
    require(len(matches) == 1, "Missing registered episode")
    j, info = matches[0]
    require(
        info["ok"]
        and info["first"] == task.target
        and info["task"] == digest(task.record()),
        "Wrong expert result or instruction",
    )
    raw = folder / "trace.npz"
    require(fingerprint(raw) == record["file"], "Trace file checksum mismatch")
    with np.load(raw, allow_pickle=False) as data:
        arrays = {k: data[k][j] for k in ("states", "actions", "pose")}
    from colors.matched import settled_scenes

    settled = task.family in settled_scenes()
    require(
        (record.get("approach") == "settled") == settled
        and approach_ok(task, **arrays, settled=settled),
        "Trajectory does not meet the registered approach requirements",
    )
    require(
        all(
            _array_id(arr) == info[k] and np.isfinite(arr).all()
            for k, arr in arrays.items()
        ),
        "Invalid simulation output",
    )
    views = {}
    with h5py.File(cameras / (key + ".hdf5"), "r") as h:
        stride = int(h.attrs["stride"])
        require(
            h.attrs["source"] == digest(record) and stride > 0 and STRIDE % stride == 0,
            "Camera source or rate mismatch",
        )
        for name in VIEWS:
            d = h[task.episode_id][name]
            all_frames = d[:]
            require(
                all_frames.dtype == np.uint8
                and all_frames.shape == (1 + HORIZON // stride, *IMAGE)
                and _array_id(all_frames) == d.attrs["sha256"],
                "Damaged camera stream",
            )
            if dense:
                require(stride == 1, "Dense cameras require every control step")
                views[name] = all_frames
            else:
                views[name] = np.ascontiguousarray(all_frames[:: STRIDE // stride])
    return arrays, views


def _validate_trace(arrays):
    states, pose, actions = (arrays[k] for k in ("states", "pose", "actions"))
    require(
        states.shape == (HORIZON + 1, 71)
        and pose.shape == (HORIZON + 1, 8)
        and actions.shape == (HORIZON, 7)
        and np.abs(actions).max() <= 1,
        "Unexpected state or control shape",
    )
    require(
        np.allclose(np.diff(states[:, 0]), 1 / HZ, rtol=0, atol=1e-9)
        and np.array_equal(pose[:, 6:], states[:, 8:10].astype(np.float32)),
        "Clock or gripper alignment error",
    )
    return np.concatenate([states[:, 1:10], states[:, 38:47]], axis=1)


def write_episode(g, task, tid, physics, cameras, *, dense=None):
    arrays, views = _source(task, physics, cameras)
    full = None if dense is None else _source(task, physics, dense, dense=True)[1]
    return write_record(g, task, tid, arrays, views, full=full)


def write_record(g, task, tid, arrays, views, *, full=None):
    """Write one verified motion and its registered 1 Hz and optional 20 Hz views."""
    proprio = _validate_trace(arrays)
    states, pose, actions = (arrays[k] for k in ("states", "pose", "actions"))
    g.attrs.update(
        task_id=tid,
        num_samples=HORIZON,
        episode_id=task.episode_id,
        task_digest=digest(task.record()),
        language=task.language,
    )
    end = np.zeros(HORIZON, dtype=np.uint8)
    end[-1] = 1
    for key, val in dict(
        actions=actions,
        states=states[:-1],
        robot_states=pose[:-1],
        time=np.arange(HORIZON) / HZ,
        dones=end,
        rewards=end,
    ).items():
        g.create_dataset(key, data=val, fletcher32=True)
    obs = g.create_group("obs")
    for k, v in dict(
        proprio=proprio[:-1],
        joint_states=proprio[:-1, :7],
        gripper_states=proprio[:-1, 7:9],
        ee_states=pose[:-1, :6],
    ).items():
        obs.create_dataset(k, data=v, fletcher32=True)
    terminal = g.create_group("terminal")
    for k, v in dict(
        proprio=proprio[-1], ee_states=pose[-1, :6], states=states[-1]
    ).items():
        terminal.create_dataset(k, data=v, fletcher32=True)
    rgb = g.create_group("cameras")
    rgb.create_dataset("step", data=np.asarray(TICKS, dtype=np.int32), fletcher32=True)
    for name, frames in views.items():
        rgb.create_dataset(name, data=frames, **image_options(frames))
    proof = dict(
        views={k: _array_id(v) for k, v in views.items()},
        arrays={k: _array_id(v) for k, v in arrays.items()},
    )
    if full is not None:
        proof["dense"] = {}
        for k, seq in full.items():
            require(
                np.array_equal(seq[::STRIDE], views[k]),
                "Camera disagreement at a shared tick",
            )
            obs.create_dataset(k, data=seq[:-1], **image_options(seq[:-1]))
            terminal.create_dataset(k, data=seq[-1], **image_options(seq[-1]))
            proof["dense"][k] = _array_id(seq)
    return proof


def readback(g, task):
    """Reconstruct the collection arrays and the exact paired camera streams."""
    validate_structure(g)
    reader = MatchedReader(g, task)
    paired = reader.decisions(wrist=True)
    trace = reader.trajectory()
    terminal = trace["terminal"]
    states = np.vstack((g["states"][:], g["terminal/states"][:]))
    pose = np.vstack(
        (
            g["robot_states"][:],
            np.r_[terminal["ee_states"], terminal["proprio"][7:9]].astype(np.float32),
        )
    )
    arrays = dict(states=states, pose=pose, actions=trace["actions"])
    robot = _validate_trace(arrays)
    require(
        np.array_equal(robot[:-1], trace["obs"]["proprio"])
        and np.array_equal(robot[-1], terminal["proprio"])
        and np.array_equal(pose[:-1, :6], trace["obs"]["ee_states"])
        and np.array_equal(robot[:-1, :7], g["obs/joint_states"][:])
        and np.array_equal(robot[:-1, 7:9], g["obs/gripper_states"][:])
        and np.array_equal(paired["obs"]["proprio"], robot[:-1:STRIDE])
        and np.array_equal(paired["actions"].reshape(-1, 7), trace["actions"])
        and np.array_equal(paired["time"], np.arange(len(TICKS) - 1))
        and np.array_equal(g["dones"][:], np.arange(HORIZON) == HORIZON - 1)
        and np.array_equal(g["rewards"][:], g["dones"][:]),
        "Time, proprioception or action mismatch",
    )
    views = {}
    for key, name in zip(("rgb", "wrist_rgb"), VIEWS, strict=True):
        seq = np.concatenate((paired["obs"][key], paired["terminal"][key][None]))
        require(
            np.all(np.ptp(seq[:, 37:186], axis=(1, 2, 3)) > 16)
            and not seq[:, :37].any()
            and not seq[:, 186:].any(),
            "Blank or unaligned images",
        )
        views[name] = _array_id(seq)
    proof = dict(views=views, arrays={k: _array_id(v) for k, v in arrays.items()})
    if reader.dense:
        sample = reader.read(wrist=True)
        proof["dense"] = {}
        for key, name in zip(("rgb", "wrist_rgb"), VIEWS, strict=True):
            seq = np.concatenate((sample["obs"][key], sample["terminal"][key][None]))
            require(
                _array_id(seq[::STRIDE]) == views[name],
                "Dense and paired camera timestamps differ",
            )
            proof["dense"][name] = _array_id(seq)
    return proof


def pack(tid, out, physics, cameras, dense):
    tasks = train_groups()[tid]
    metadata = shard_metadata(NAME, tasks, tid)
    filename = shard_name(NAME, tid)
    dest = out / filename
    receipt = dest.with_suffix(".json")
    if dest.exists() and receipt.is_file():
        row = json.loads(receipt.read_text(encoding="utf8"))
        require(
            row["sha256"] == fingerprint(dest)
            and row["manifest_digest"] == metadata["manifest_digest"]
            and row["file"] == filename
            and row["first_task"] == tid,
            "Existing shard changed",
        )
        return row
    require(not dest.exists() and not receipt.exists(), "Unpaired file or receipt")
    with TemporaryDirectory(dir=out) as temp:
        path = Path(temp) / filename
        with h5py.File(path, "x") as h:
            data = h.create_group("data")
            data.attrs.update(**metadata)
            proof = [
                write_episode(
                    data.create_group(f"demo_{i}"),
                    t,
                    tid,
                    physics,
                    cameras,
                    dense=dense if i == 0 else None,
                )
                for i, t in enumerate(tasks)
            ]
        with h5py.File(path, "r") as h:
            validate_shard(h["data"], metadata, tasks)
            for i, t in enumerate(tasks):
                require(
                    readback(h[f"data/demo_{i}"], t) == proof[i],
                    "Final shard differs from collection",
                )
        row = dict(
            file=filename,
            suite=NAME,
            first_task=tid,
            episodes=REPEATS,
            steps=metadata["total"],
            bytes=path.stat().st_size,
            sha256=fingerprint(path),
            manifest_digest=metadata["manifest_digest"],
            content_digest=digest(proof),
        )
        tmp_receipt = path.with_suffix(".json")
        tmp_receipt.write_text(canonical(row) + "\n", encoding="utf8")
        path.rename(dest)
        tmp_receipt.rename(receipt)
    return row


def bundle(rows):
    require(
        [r["first_task"] for r in rows] == list(range(len(CELLS)))
        and all(
            r["suite"] == NAME
            and r["episodes"] == REPEATS
            and r["steps"] == REPEATS * HORIZON
            and r["file"] == shard_name(NAME, i)
            for i, r in enumerate(rows)
        ),
        "Incomplete matched data",
    )
    return dict(
        dataset=MATCHED_VERSION,
        protocol=VERSION,
        suite=NAME,
        split="train",
        source="scripted",
        hz=HZ,
        camera_stride=STRIDE,
        tasks=len(rows),
        dense_demo_id=0,
        dense_episodes=len(rows),
        episodes=sum(r["episodes"] for r in rows),
        steps=sum(r["steps"] for r in rows),
        files=rows,
    )


def main(args):
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    start = perf_counter()
    tids = range(len(CELLS)) if args.task_id is None else [args.task_id]
    require(all(0 <= i < len(CELLS) for i in tids), "Task out of range")
    require(1 <= args.workers <= 4, "Use one to four workers")
    require(not args.pin or args.task_id is None, "Only the full dataset can be pinned")
    check(
        55_000_000 * sum(not (out / shard_name(NAME, i)).is_file() for i in tids),
        destination=out,
    )
    rows = []
    worker = partial(
        pack, out=out, physics=args.physics, cameras=args.cameras, dense=args.dense
    )
    with ProcessPoolExecutor(args.workers, initializer=_init) as pool:
        for row in pool.map(worker, tids):
            print(
                f"{perf_counter() - start:.1f}s {row['file']} {row['bytes']:,} bytes",
                flush=True,
            )
            rows.append(row)
    if args.task_id is None:
        index = canonical(bundle(rows)) + "\n"
        (out / MATCHED_INDEX).write_text(index, encoding="utf8", newline="\n")
        if args.pin:
            pin = (
                Path(__file__).resolve().parents[1]
                / "colors"
                / "resources"
                / MATCHED_INDEX
            )
            pin.write_text(index, encoding="utf8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for path in ("out", "physics", "cameras", "dense"):
        parser.add_argument("--" + path, type=Path, required=True)
    parser.add_argument("--task-id", type=int)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--pin", action="store_true")
    main(parser.parse_args())
