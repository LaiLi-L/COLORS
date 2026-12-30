"""Assemble the revised Contrasts tray shards without changing the original files."""

import argparse
from collections import Counter
import gc
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import h5py
import numpy as np

from colors.archive import file_hash
from colors.benchmark import load
from colors.demonstrations import _station_file, validate_shard, location
from colors.matched import NAME, REPEATS, train_groups
from colors.matched_data import STRIDE, VIEWS
from colors.matched_tray import TASKS, VERSION, filename, metadata, verify_file
from colors.protocol import require
from colors.station import HORIZON, canonical, digest
from scripts.check_storage import check
from scripts.collect_matched import _init
from scripts.collect_matched_tray import inspect
from scripts.pack_classic import capture
from scripts.pack_matched import readback, write_record
from scripts.scene_workers import wait_for_memory


def views_for(task, original, states, pick, *, dense):
    """Keep the exact frames through lift. Render the changed motion at its stored rate."""
    stride = 1 if dense else STRIDE
    keep = pick // stride + 1
    require(
        np.array_equal(original["states"][: pick + 1], states[: pick + 1]),
        "Invalid camera prefix",
    )
    tail = states[keep * stride :]
    with task.make_env() as world:
        if dense:
            first, _ = capture(world, states[:1], 1, {}, Counter([states[0].tobytes()]))
            reference = np.stack([original["cameras"][v][0] for v in VIEWS])
            require(
                np.abs(first[:, 0].astype(np.int16) - reference).max() <= 1,
                "Renderer differs from the original Contrasts sensor at reset",
            )
        common = Counter(x.tobytes() for x in tail[::stride])
        frames, calls = capture(world, tail, stride, {}, common)
    require(
        calls > 0 and frames.shape[1] + keep == 1 + HORIZON // stride,
        "Missing camera frames",
    )
    prefix = "obs" if dense else "cameras"
    whole = {
        v: np.concatenate((original[prefix][v][:keep], frames[i]))
        for i, v in enumerate(VIEWS)
    }
    paired = {v: a[::STRIDE] for v, a in whole.items()} if dense else whole
    require(
        all(
            np.array_equal(
                original["cameras"][v][: pick // STRIDE + 1],
                paired[v][: pick // STRIDE + 1],
            )
            for v in VIEWS
        ),
        "Paired views changed before transport",
    )
    return paired, whole if dense else None


def pack(args, tid):
    suite = load(NAME, split="train")
    path = args.out / filename(tid)
    original = location(suite, tid, root=args.original)[0]
    original_sha = file_hash(original)
    if path.exists():
        row = verify_file(path, tid)
        require(row["original_sha256"] == original_sha, "Source has changed")
        return row
    require(not path.with_suffix(".json").exists(), "Receipt without tray shard")
    tasks = train_groups()[tid]
    header = metadata(tid)
    proof = []
    traces = []
    with TemporaryDirectory(dir=args.out) as tmpdir:
        tmp = Path(tmpdir) / path.name
        with (
            _station_file(suite, tid, root=args.original, verify=True) as h0,
            h5py.File(tmp, "x") as h,
        ):
            data = h.create_group("data")
            data.attrs.update(header)
            for did, task in enumerate(tasks):
                if not wait_for_memory(args.out, margin=1.6):
                    return None
                old = h0[f"data/demo_{did}"]
                record, arrays = inspect(args.source, tid, did, old)
                paired, whole = views_for(
                    task, old, arrays["states"], record["pick"], dense=did == 0
                )
                g = data.create_group(f"demo_{did}")
                fields = write_record(g, task, tid, arrays, paired, full=whole)
                require(
                    fields["arrays"] == record["hashes"],
                    "Stored arrays differ from the collector",
                )
                proof.append(fields)
                traces.append(digest(record))
                del paired, whole
                gc.collect()
        with h5py.File(tmp, "r") as h:
            validate_shard(h["data"], header, tasks)
            for i, task in enumerate(tasks):
                require(
                    readback(h[f"data/demo_{i}"], task) == proof[i],
                    "Tray HDF5 readback failed",
                )
        row = dict(
            dataset=VERSION,
            task_id=tid,
            file=path.name,
            original_sha256=original_sha,
            manifest_digest=header["manifest_digest"],
            episodes=REPEATS,
            steps=REPEATS * HORIZON,
            bytes=tmp.stat().st_size,
            sha256=file_hash(tmp),
            source=digest(traces),
            content=digest(proof),
        )
        meta = tmp.with_suffix(".json")
        meta.write_text(canonical(row) + "\n", "utf8")
        tmp.rename(path)
        meta.rename(path.with_suffix(".json"))
    return row


def main():
    _init()
    import cv2

    cv2.setNumThreads(1)
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ("original", "source", "out"):
        p.add_argument("--" + flag, type=Path, required=True)
    p.add_argument("--task", choices=TASKS, type=int)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    require(
        args.original.resolve() != args.out.resolve(), "Use a separate output folder"
    )
    check(800_000_000, destination=args.out)
    t0 = perf_counter()
    for tid in TASKS if args.task is None else (args.task,):
        if not wait_for_memory(args.out):
            return
        row = pack(args, tid)
        if row is None:
            return
        print(
            f"{perf_counter() - t0:.1f}s {row['file']} {row['episodes']} placements {row['bytes'] / 1e6:.2f} MB",
            flush=True,
        )


if __name__ == "__main__":
    main()
