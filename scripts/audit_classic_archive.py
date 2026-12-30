"""Audit stored training shards and the comparisons they support, without a simulator."""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, sleep

import h5py
import numpy as np

from colors.archive import file_hash
from colors.classic_data import ClassicReader, _receipt, groups, shard_count, shard_name
from colors.demo_reader import VIEWS
from colors.protocol import require
from colors.station import HORIZON, HZ, canonical, digest
from colors.training_design import COPIES, CUBES, VERSION
from scripts.pack_classic import accept_record


def stored_episode(group, task, scene, index, attempt, record):
    reader = ClassicReader(group, task, scene, index, attempt)
    n = len(reader)
    states = np.vstack([group["states"][:], group["terminal/states"][:]])
    robot = np.vstack([group["obs/proprio"][:], group["terminal/proprio"][:]])
    pose = np.vstack(
        [
            group["robot_states"][:],
            np.r_[group["terminal/ee_states"][:], robot[-1, 7:9]].astype(np.float32),
        ]
    )
    actions = reader.trajectory()["actions"]
    require(
        [sha256(a).hexdigest() for a in (states, pose, actions)]
        == record["trajectory"],
        "State, pose or action differs from collection",
    )
    q = 9 + 7 * len(task.objects)
    require(
        np.isfinite(states).all()
        and np.isfinite(pose).all()
        and np.array_equal(robot, np.c_[states[:, 1:10], states[:, 1 + q : 10 + q]])
        and np.array_equal(group["obs/joint_states"][:], robot[:-1, :7])
        and np.array_equal(group["obs/gripper_states"][:], robot[:-1, 7:9])
        and np.array_equal(group["obs/ee_states"][:], pose[:-1, :6])
        and np.array_equal(robot[:, 7:9].astype(np.float32), pose[:, 6:]),
        "Robot observation is shifted or incomplete",
    )
    terminal = np.zeros(n, dtype=np.uint8)
    terminal[-1] = 1
    require(
        all(np.array_equal(group[k][:], terminal) for k in ("dones", "rewards")),
        "Incorrect reward or end marker",
    )
    require(
        record["episode"] == task.episode_id
        and record["task"] == digest(task.record())
        and record["active"] == reader.active_steps
        and record["n"] == n
        and record["strict"]
        and record["first"]
        and len(record["stages"]) == len(task.steps),
        "Incomplete demonstration",
    )
    close = np.flatnonzero(np.diff(actions[:, -1]) == 2) + 1
    release = np.flatnonzero(np.diff(actions[:, -1]) == -2) + 1
    require(
        close.tolist() == [step["close"] for step in record["stages"]]
        and release.tolist()
        == [step["open"] for step in record["stages"] if step["open"] is not None]
        and max(close) < reader.active_steps,
        "Missing gripper label",
    )
    for step, (name, _, _) in zip(record["stages"], task.steps, strict=True):
        require(
            step["passed"]
            and 0 <= step["xy_mm"] <= 5
            and 0 <= step["drift_mm"] <= 2
            and (task.item(name).shape == "sphere" or 0 <= step["tilt_deg"] <= 10),
            "Approach failed",
        )
    initial = []
    for field in VIEWS:
        frames = group["cameras"][field]
        first = frames[0]
        require(first.min() != first.max(), "Blank camera")
        initial.append(sha256(first).hexdigest())
        if reader.dense:
            # Read each tile once. Check every dense-to-sparse correspondence.
            stored = frames[:]
            for offset in range(0, n, 50):
                raw = group["obs"][field][offset : offset + 50]
                require(
                    np.array_equal(raw[::5], stored[offset // 5 : (offset + 50) // 5]),
                    "Misaligned cameras",
                )
            require(
                np.array_equal(group["terminal"][field][...], stored[-1]),
                "Wrong terminal camera",
            )
    return (task, actions, states, initial), len(reader.camera_steps), int(reader.dense)


def compare(scene, record, entries):
    common = destinations = pairs = 0
    for (a, x, s, im), (b, y, t, other) in combinations(entries, 2):
        require(
            a.language != b.language
            and a.objects == b.objects
            and im == other
            and np.array_equal(s[0], t[0]),
            "Same-scene reset changed",
        )
        pairs += 1
        if scene.axis == "destination":
            first = record["rows"][0]["stages"][0]["close"] + 1
            require(
                a.steps[0][0] == b.steps[0][0]
                and np.array_equal(x[:first], y[:first])
                and np.array_equal(s[: first + 1], t[: first + 1])
                and not np.array_equal(x[first:], y[first:]),
                "Destination changed before grasp or failed to change",
            )
            destinations += 1
        k = 0
        for before, after in zip(a.steps, b.steps):
            if before != after:
                break
            k += HORIZON
        if k:
            require(
                np.array_equal(x[:k], y[:k]) and np.array_equal(s[: k + 1], t[: k + 1]),
                "Future language changed a shared physical prefix",
            )
            common += 1
        if k < min(len(x), len(y)):
            require(
                not np.array_equal(x[k : k + HORIZON], y[k : k + HORIZON]),
                "Unchanged action after different instruction",
            )
    return pairs, destinations, common


def audit_shard(root, source, name, number):
    path, manifest = _receipt(root, name, number)
    require(file_hash(path) == manifest["sha256"], "Shard integrity failure")
    group_list = groups(name, number)
    sources = []
    count = steps = active = views = dense = 0
    pair_count = destinations = shared_prefix = 0
    errors = []
    drifts = []
    closes = Counter()
    initial = []
    lengths = Counter()
    with h5py.File(path, "r") as h:
        data = h["data"]
        header = dict(
            dataset=VERSION,
            suite=name,
            split="train",
            source="scripted",
            hz=HZ,
            image_orientation="upright",
            observation_order="pre_action",
            camera_stride=5,
            manifest_digest=manifest["source"],
            num_demos=manifest["episodes"],
            total=manifest["steps"],
            shard=number,
        )
        require(
            dict(data.attrs) == header and len(data) == manifest["episodes"],
            "Training header mismatch",
        )
        for j, scene in enumerate(group_list):
            receipt = source / name / (scene.key + ".json")
            rec = json.loads(receipt.read_bytes())
            require(
                rec["digest"] == file_hash(receipt.with_suffix(".npz"))
                and rec["attempt"] == manifest["attempts"][j]
                and rec["slow"] == manifest["slow"][j],
                "Scene source or schedule changed",
            )
            sources.append(accept_record(rec, scene))
            entries = []
            for i, (task, row) in enumerate(
                zip(scene.prompts(rec["attempt"]), rec["rows"], strict=True)
            ):
                g = data[f"demo_{count}"]
                item, cameras, is_dense = stored_episode(
                    g, task, scene, i, rec["attempt"], row
                )
                entries.append(item)
                views += cameras
                dense += is_dense
                count += 1
                steps += row["n"]
                active += row["active"]
                lengths[row["active"]] += 1
                for index, stage in enumerate(row["stages"]):
                    errors.append(stage["xy_mm"])
                    drifts.append(stage["drift_mm"])
                    closes[stage["close"] - index * HORIZON] += 1
            p, d, c = compare(scene, rec, entries)
            pair_count += p
            destinations += d
            shared_prefix += c
            initial.append(
                dict(
                    scene=scene.key,
                    desk=entries[0][3][0],
                    wrist=entries[0][3][1],
                    state=sha256(entries[0][2][0]).hexdigest(),
                )
            )
    require(
        digest(sources) == manifest["source"]
        and (count, steps, views)
        == (manifest["episodes"], manifest["steps"], manifest["views"]),
        "Shard totals disagree",
    )
    require(name == CUBES or active == steps, "Truncated transfer")
    return dict(
        suite=name,
        number=number,
        receipt=digest(manifest),
        sha256=manifest["sha256"],
        episodes=count,
        steps=steps,
        active=active,
        views=views,
        dense=dense,
        closes=dict(closes),
        prefixes=shared_prefix,
        pairs=pair_count,
        destinations=destinations,
        lengths=dict(lengths),
        max_xy_mm=max(errors),
        max_drift_mm=max(drifts),
        initial=initial,
    )


def ready_shards(args):
    """Visit each completed shard once, in order of availability."""
    names = (args.suite,) if args.suite else tuple(COPIES)
    require(args.suite or args.number is None, "Choose a suite first")
    pending = {
        (name, k)
        for name in names
        for k in (
            [args.number] if args.number is not None else range(shard_count(name))
        )
    }
    args.out.mkdir(exist_ok=True, parents=True)
    while pending:
        ready = False
        for name, k in sorted(pending, key=lambda x: (x[1], x[0])):
            if (args.out / "pause").exists():
                return
            filename = shard_name(name, k)
            if not (args.root / name / filename).with_suffix(".json").exists():
                continue
            ready = True
            target = (args.out / name / filename).with_suffix(".json")
            target.parent.mkdir(exist_ok=True)
            yield name, k, target
            pending.remove((name, k))
        if not ready:
            if not args.follow:
                break
            sleep(20)
    if args.number is not None:
        require(not pending, "Requested shard is incomplete")
    if pending:
        print(f"Shards not yet available: {len(pending)}", flush=True)


def audit(args, measure, detail):
    """Publish immutable measurements only after an entire shard has passed."""
    from scripts.scene_workers import wait_for_memory

    start = perf_counter()
    done = episodes = 0
    for name, k, target in ready_shards(args):
        if target.exists():
            row = json.loads(target.read_bytes())
            path, manifest = _receipt(args.root, name, k)
            require(
                row["receipt"] == digest(manifest)
                and row["sha256"] == manifest["sha256"] == file_hash(path),
                "Stale audit evidence",
            )
        else:
            if not wait_for_memory(args.out):
                return
            row = measure(args, name, k)
            if row is None:
                return
            with TemporaryDirectory(dir=target.parent) as tmp:
                out = Path(tmp) / target.name
                out.write_text(canonical(row) + "\n", "utf8")
                out.replace(target)
        done += 1
        episodes += row["episodes"]
        print(
            f"{perf_counter() - start:.1f}s {done} shards {episodes} episodes | {name} #{k} {detail(row)}",
            flush=True,
        )
    print(f"Checked {done} shards, {episodes} stored demos", flush=True)


def run(args):
    audit(
        args,
        lambda opts, name, k: audit_shard(opts.root, opts.source, name, k),
        lambda r: f"pairs={r['pairs']} shared={r['prefixes']}",
    )


if __name__ == "__main__":
    from scripts.collect_matched import _init

    _init()
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "out"):
        p.add_argument("--" + key, required=True, type=Path)
    p.add_argument("--suite", choices=tuple(COPIES))
    p.add_argument("--number", type=int)
    p.add_argument("--follow", action="store_true")
    run(p.parse_args())
