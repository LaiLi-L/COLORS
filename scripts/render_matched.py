"""Capture exact table and wrist images from accepted training blocks only."""

from concurrent.futures import ProcessPoolExecutor, FIRST_COMPLETED, wait
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
import argparse
import json
import h5py
import numpy as np

from colors.matched import blocks
from colors.protocol import require
from colors.station import digest, HORIZON
from scripts.collect_matched import _init, _array_id, prioritize
from scripts.repack_cubes import image_options
from scripts.check_storage import check


def render(block, source, path, stride):
    from colors.matched_camera import cameras

    receipt = json.loads((source / "result.json").read_text())
    tasks = next(block.scenes(receipt["attempt"]))
    expected = digest(receipt)
    require(
        block.phase == "train" and all(t.scope == "train" for t in tasks),
        "Training only",
    )
    if path.exists():
        with h5py.File(path, "r") as h:
            require(
                h.attrs["source"] == expected
                and stride % h.attrs["stride"] == 0
                and len(h) == len(tasks),
                "Incompatible images",
            )
        return len(tasks), 0
    require(
        sha256((source / "trace.npz").read_bytes()).hexdigest() == receipt["file"],
        "Source changed",
    )
    with np.load(source / "trace.npz", allow_pickle=False) as raw:
        states = raw["states"]
    require(
        np.array_equal(states[:, 0], np.broadcast_to(states[0, 0], states[:, 0].shape)),
        "Initial states differ",
    )
    with TemporaryDirectory(dir=path.parent) as temp:
        dest = Path(temp) / path.name
        with h5py.File(dest, "x") as h, cameras(tasks[0]) as read:
            h.attrs.update(source=expected, stride=stride)
            cache = {}

            def frame(s):
                # Two different destination prompts can share the complete
                # approach. Reuse only bitwise identical simulator states
                # within the very same camera / object model.
                key = s.tobytes()
                if key not in cache:
                    cache[key] = read(s)
                return cache[key]

            first = frame(states[0, 0])
            require(all(a.std() > 5 for a in first), "Blank initial observation")
            for task, seq, info in zip(tasks, states, receipt["rows"], strict=True):
                require(
                    info["ok"]
                    and info["task"] == digest(task.record())
                    and info["states"] == _array_id(seq),
                    "Task mismatch",
                )
                views = np.stack([frame(s) for s in seq[::stride]])
                require(len(views) == 1 + HORIZON // stride, "Missing camera step")
                g = h.create_group(task.episode_id)
                for i, k in enumerate(("agentview_rgb", "eye_in_hand_rgb")):
                    video = np.ascontiguousarray(views[:, i])
                    d = g.create_dataset(k, data=video, **image_options(video))
                    d.attrs["sha256"] = _array_id(video)
        with h5py.File(dest, "r") as h:
            for g in h.values():
                for d in g.values():
                    require(
                        d.attrs["sha256"] == _array_id(d[:]), "Camera readback mismatch"
                    )
        dest.rename(path)
    return len(tasks), len(cache)


def run(args):
    require(
        args.stride in (1, 2, 4, 5, 10, 20) and 1 <= args.workers <= 4,
        "Bad render options",
    )
    folder = args.out
    folder.mkdir(exist_ok=True, parents=True)
    roster = prioritize(
        sorted(blocks("train"), key=lambda b: b.repeat), args.first_task
    )
    if args.limit:
        roster = roster[: args.limit]
    queue = {b.key: b for b in roster}
    reserve = min(len(queue) * 8, 6000) * (8100000 // args.stride + 450000)
    check(reserve, destination=folder)
    start = perf_counter()
    n = pairs = 0
    with ProcessPoolExecutor(args.workers, initializer=_init) as pool:
        pending = set()
        while pending or queue:
            if (folder / "STOP").is_file():
                queue.clear()
            for key in list(queue):
                if len(pending) >= args.workers:
                    break
                source = args.physics / key
                if not (source / "result.json").is_file():
                    continue
                b = queue.pop(key)
                pending.add(
                    pool.submit(
                        render, b, source, folder / (key + ".hdf5"), args.stride
                    )
                )
            if not pending:
                if queue and args.follow:
                    sleep(8)
                    continue
                break
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for fut in done:
                episodes, images = fut.result()
                n += episodes
                pairs += images
                elapsed = perf_counter() - start
                if images:
                    print(
                        f"{elapsed:.1f}s episodes={n} fresh_pairs={pairs} throughput={pairs / elapsed:.2f}/s remaining_blocks={len(queue) + len(pending)}",
                        flush=True,
                    )
    print("Completed", n, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--physics", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--stride", type=int, default=20)
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--limit", type=int)
    p.add_argument("--first-task", type=int)
    p.add_argument("--follow", action="store_true")
    run(p.parse_args())
