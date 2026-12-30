"""Render and check training shards from accepted classic scene groups.

One GPU worker writes a temporary shard, reads it back and publishes a receipt
only after all controls, camera arrays and scene bindings have passed.
"""

import argparse
from collections import Counter
from hashlib import sha256
import gc
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, sleep

import h5py
import numpy as np

from colors.archive import file_hash
from colors.classic_data import camera_stride, groups, shard_count, shard_name, STRIDE
from colors.demo_reader import IMAGE, VIEWS
from colors.evaluate import horizon
from colors.openpi import WRIST, validate_world
from colors.protocol import require
from colors.station import HZ, canonical, digest
from colors.training_design import VERSION, COPIES, CUBES, SINGLE_TARGET
from colors.cube_contacts import clean
from scripts.check_storage import check
from scripts.scene_workers import wait_for_memory
from scripts.collect_matched import _init
from scripts.repack_cubes import image_options


def checksum(a):
    return sha256(np.ascontiguousarray(a)).hexdigest()


def stored_data(task, row, trace, index):
    n = horizon(task)
    q = 9 + 7 * len(task.objects)
    v = 9 + 6 * len(task.objects)
    states, pose, actions = (trace[f"{k}{index}"] for k in "spa")
    require(
        row["task"] == digest(task.record())
        and row["episode"] == task.episode_id
        and row["n"] == n
        and 0 < row["active"] <= n
        and row["strict"]
        and row["first"]
        and len(row["stages"]) == len(task.steps)
        and all(s["passed"] for s in row["stages"]),
        "Unaccepted demonstration",
    )
    require(
        states.shape == (n + 1, 1 + q + v)
        and pose.shape == (n + 1, 8)
        and actions.shape == (n, 7)
        and np.array_equal(pose[:, 6:], states[:, 8:10].astype(np.float32))
        and np.allclose(np.diff(states[:, 0]), 1 / HZ, rtol=0, atol=1e-9)
        and np.max(np.abs(actions)) <= 1.0
        and [checksum(x) for x in (states, pose, actions)] == row["trajectory"],
        "Control source integrity error",
    )
    proprio = np.c_[states[:, 1:10], states[:, q + 1 : q + 10]]
    end = np.zeros(n, np.uint8)
    end[-1] = 1
    return {
        "actions": actions,
        "time": np.arange(n) / HZ,
        "dones": end,
        "rewards": end,
        "states": states[:-1],
        "robot_states": pose[:-1],
        "obs/proprio": proprio[:-1],
        "obs/joint_states": proprio[:-1, :7],
        "obs/gripper_states": proprio[:-1, 7:9],
        "obs/ee_states": pose[:-1, :6],
        "terminal/proprio": proprio[-1],
        "terminal/ee_states": pose[-1, :6],
        "terminal/states": states[-1],
    }, states


def capture(w, states, stride, cache, common):
    from colors.matched_camera import restore
    from colors.vision import resize

    out = np.empty((len(VIEWS), 1 + (len(states) - 1) // stride, *IMAGE), np.uint8)
    calls = 0
    for i, state in enumerate(states[::stride]):
        token = state.tobytes()
        if token in cache:
            out[:, i] = cache[token]
        else:
            restore(w, state)
            for j, cam in enumerate(("desk", WRIST)):
                out[j, i] = resize(w.render(cam))
            calls += 1
            if common[token] > 1 and len(cache) < 256:
                cache[token] = out[:, i].copy()
        common[token] -= 1
        if not common[token]:
            cache.pop(token, None)
    require(
        np.all(out[:, :, 37:186].max((2, 3, 4)) > out[:, :, 37:186].min((2, 3, 4))),
        "Blank camera frame",
    )
    return out, calls


def write_demo(group, scene, task, row, numeric, views, stride, attempt):
    n = row["n"]
    group.attrs.update(
        task_id=row["task_id"],
        demo_id=row["demo_id"],
        episode_id=task.episode_id,
        language=task.language,
        task_digest=row["task"],
        num_samples=n,
        active_steps=row["active"],
        scene=scene.index,
        attempt=attempt,
        camera_stride=stride,
    )
    arrays = dict(numeric)
    arrays["cameras/step"] = np.arange(0, n + 1, STRIDE, dtype=np.int32)
    for k, images in zip(VIEWS, views, strict=True):
        arrays["cameras/" + k] = images[:: STRIDE // stride]
        if stride == 1:
            arrays["obs/" + k] = images[:-1]
            arrays["terminal/" + k] = images[-1]
    hashed = {}
    for key, data in arrays.items():
        opts = image_options(data) if data.ndim > 2 else dict(fletcher32=True)
        group.create_dataset(key, data=data, **opts)
        hashed[key] = checksum(data)
    return hashed


def accept_record(record, scene):
    require(
        record["version"] == VERSION
        and record["scene"] == scene.key
        and [(r["task_id"], r["demo_id"]) for r in record["rows"]] == list(scene.refs),
        "Unbound training scene",
    )
    require(type(record["slow"]) is bool, "Missing schedule")
    if scene.suite in SINGLE_TARGET:
        require(
            (scene.suite != CUBES or record["attempt"] == 0)
            and all(
                "contacts" in r and clean(r["contacts"], r["n"]) for r in record["rows"]
            ),
            "Cube layout changed or single-target robot contact detected",
        )
    return digest(
        {
            k: record[k]
            for k in ("scene", "attempt", "slow", "digest", "rows", "version")
        }
    )


def write_scene(data, scene, record, source, offset):
    from OpenGL.GL import glGetString, GL_RENDERER

    tasks = scene.prompts(record["attempt"])
    require(
        file_hash(source) == record["digest"]
        and all(t.objects == tasks[0].objects for t in tasks),
        "Changed observations or reset",
    )
    first_state = initial_rgb = None
    cache = {}
    common = Counter()
    calls = frames = 0
    sums = []
    with np.load(source, allow_pickle=False) as trace, tasks[0].make_env() as w:
        validate_world(w)
        for i, (_, demo_id) in enumerate(scene.refs):
            stride = camera_stride(scene.suite, demo_id)
            common.update(s.tobytes() for s in trace[f"s{i}"][::stride])
        for i, (task, row) in enumerate(zip(tasks, record["rows"], strict=True)):
            numeric, states = stored_data(task, row, trace, i)
            stride = camera_stride(scene.suite, row["demo_id"])
            views, fresh = capture(w, states, stride, cache, common)
            if i == 0:
                first_state, initial_rgb = states[0].copy(), views[:, 0].copy()
            require(
                np.array_equal(first_state, states[0])
                and np.array_equal(initial_rgb, views[:, 0]),
                "Initial views vary across prompts",
            )
            sums.append(
                write_demo(
                    data.create_group(f"demo_{offset + i}"),
                    scene,
                    task,
                    row,
                    numeric,
                    views,
                    stride,
                    record["attempt"],
                )
            )
            frames += views.shape[1]
            calls += fresh
            del views, numeric, states
        device = glGetString(GL_RENDERER).decode("utf8")
        require(not cache and not any(common.values()), "Unresolved camera states")
    return sums, frames, calls, device


def verify(path, expected, hashes):
    with h5py.File(path, "r") as h:
        data = h["data"]
        require(
            dict(data.attrs) == expected and len(data) == len(hashes),
            "Shard header or episode count changed",
        )
        for j, fields in enumerate(hashes):
            g = data[f"demo_{j}"]
            for key, value in fields.items():
                a = g[key]
                fingerprint = sha256()
                if a.ndim == 4:
                    for i in range(0, len(a), 50):
                        fingerprint.update(a[i : i + 50])
                else:
                    fingerprint.update(a[...])
                require(
                    fingerprint.hexdigest() == value,
                    f"Readback failed in demo {j}, {key}",
                )


def build(name, number, src, out):
    block = groups(name, number)
    path = out / name / shard_name(name, number)
    receipt = path.with_suffix(".json")
    files = [src / name / (s.key + ".json") for s in block]
    if not all(f.is_file() for f in files):
        return None
    records = [json.loads(f.read_bytes()) for f in files]
    sources = [accept_record(r, s) for r, s in zip(records, block, strict=True)]
    manifest = digest(sources)
    if receipt.exists():
        cached = json.loads(receipt.read_bytes())
        require(
            cached["source"] == manifest and cached["sha256"] == file_hash(path),
            "Cached shard differs from the registered training input",
        )
        return cached
    attempts = [r["attempt"] for r in records]
    steps = sum(row["n"] for r in records for row in r["rows"])
    count = sum(len(s.refs) for s in block)
    expected = dict(
        dataset=VERSION,
        suite=name,
        split="train",
        source="scripted",
        hz=HZ,
        observation_order="pre_action",
        image_orientation="upright",
        camera_stride=STRIDE,
        manifest_digest=manifest,
        num_demos=count,
        total=steps,
        shard=number,
    )
    path.parent.mkdir(exist_ok=True, parents=True)
    hashes = []
    devices = set()
    frames = calls = 0
    with TemporaryDirectory(dir=path.parent) as temp:
        tmp = Path(temp) / path.name
        with h5py.File(tmp, "x") as h:
            data = h.create_group("data")
            data.attrs.update(expected)
            for scene, rec, f in zip(block, records, files, strict=True):
                if not wait_for_memory(out, margin=0.5):
                    return None
                arrays, n, fresh, device = write_scene(
                    data, scene, rec, f.with_suffix(".npz"), len(hashes)
                )
                hashes.extend(arrays)
                frames += n
                calls += fresh
                devices.add(device)
                # Release simulator reference cycles before the next render context.
                gc.collect()
        require(
            len(hashes) == count and len(devices) == 1,
            "Incomplete shard or inconsistent renderer",
        )
        verify(tmp, expected, hashes)
        result = dict(
            version=VERSION,
            suite=name,
            number=number,
            file=path.name,
            episodes=count,
            steps=steps,
            attempts=attempts,
            slow=[r["slow"] for r in records],
            source=manifest,
            bytes=tmp.stat().st_size,
            sha256=file_hash(tmp),
            views=frames,
            calls=calls,
            renderer=next(iter(devices)),
            content=digest(hashes),
        )
        meta = tmp.with_suffix(".json")
        meta.write_text(canonical(result), "utf8")
        tmp.replace(path)
        meta.replace(receipt)
    gc.collect()
    return result


def main():
    _init()
    import cv2

    cv2.setNumThreads(1)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--suite", choices=tuple(COPIES))
    p.add_argument("--number", type=int)
    p.add_argument(
        "--follow",
        action="store_true",
        help="Process shards as physics receipts become ready",
    )
    args = p.parse_args()
    require(args.number is None or args.suite, "Select a suite first")
    names = [args.suite] if args.suite else COPIES
    todo = [
        (name, k)
        for name in names
        for k in (
            [args.number] if args.number is not None else range(shard_count(name))
        )
    ]
    todo.sort(key=lambda item: item[1])
    for name, k in todo:
        shard_name(name, k)
    args.out.mkdir(exist_ok=True, parents=True)
    check(5_000_000_000, destination=args.out)
    begun = perf_counter()
    completed = 0
    total = 0
    checked = 0
    while todo:
        found = False
        for name, k in todo.copy():
            if (args.out / "pause").exists():
                print("Stopped at a shard boundary", flush=True)
                return
            if not all(
                (args.source / name / (s.key + ".json")).is_file()
                for s in groups(name, k)
            ):
                continue
            cached = (args.out / name / shard_name(name, k)).is_file()
            if not cached and not wait_for_memory(args.out):
                return
            if total - checked >= 4_000_000_000:
                check(5_000_000_000, destination=args.out)
                checked = total
            start = perf_counter()
            result = build(name, k, args.source, args.out)
            if result is None and (args.out / "pause").is_file():
                return
            require(result is not None, "Lost physics input")
            completed += 1
            if not cached:
                total += result["bytes"]
            todo.remove((name, k))
            found = True
            print(
                f"{perf_counter() - begun:.1f}s {name} #{k} {result['episodes']} demos "
                f"{result['views']} pairs ({result['calls']} renders) {result['bytes'] / 1e6:.2f} MB "
                f"{perf_counter() - start:.1f}s {result['renderer']} remaining={len(todo)}",
                flush=True,
            )
        if not found:
            if not args.follow:
                break
            sleep(10)


if __name__ == "__main__":
    main()
