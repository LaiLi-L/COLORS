"""Retile a verified CUBES-COLORS collection for lossless HDF5 distribution.

Only the storage layout changes. A reader still sees ordinary uint8 arrays.
No decoder, video dependency or simulator is needed for the output.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import h5py
import numpy as np

from colors.cube_data import (
    open_task,
    read_index,
    task_file,
    validate_groups,
    verify_task,
)
from colors.dataset import fingerprint
from colors.protocol import require
from colors.station import canonical
from scripts.check_storage import check


def image_options(frames):
    """Compress local spatiotemporal neighbourhoods without changing axis order."""
    if frames.ndim == 4 and frames.shape[1:] == (224, 224, 3):
        return dict(
            chunks=(min(len(frames), 50), 16, 16, 3),
            compression="gzip",
            compression_opts=4,
            fletcher32=True,
        )
    if frames.ndim == 3 and frames.shape == (224, 224, 3):
        return dict(compression="gzip", compression_opts=4, fletcher32=True)
    return {}


def inventory(group, out=None):
    """Hash all logical data, including auxiliary robot arrays and attributes."""
    records = {}

    def visit(node, dest):
        attrs = dict(node.attrs)
        records[node.name] = [
            canonical({k: np.asarray(v).tolist() for k, v in attrs.items()})
        ]
        if dest is not None:
            dest.attrs.update(attrs)
        for key in node:
            child = node[key]
            if isinstance(child, h5py.Group):
                visit(child, dest.create_group(key) if dest is not None else None)
                continue
            arr = child[...]
            records[child.name] = [
                arr.dtype.str,
                arr.shape,
                sha256(np.ascontiguousarray(arr)).hexdigest(),
            ]
            require(not child.attrs, "Unexpected dataset attributes")
            if dest is not None:
                dest.create_dataset(key, data=arr, **image_options(arr))
            del arr

    visit(group, out)
    return records


def repack(job):
    source, dest, original = job
    tid = original["task_id"]
    output = task_file(dest, tid)
    receipt = output.with_suffix(".json")
    if output.is_file():
        result = verify_task(tid, dest)
        require(
            result.get("source_sha256") == original["sha256"], "Repack source changed"
        )
        return result
    require(
        not receipt.exists() and not (dest / "index.json").exists(), "Incomplete output"
    )
    with TemporaryDirectory(dir=dest) as tmp:
        path = Path(tmp) / output.name
        with open_task(tid, source, verify=True) as src, h5py.File(path, "x") as dst:
            before = inventory(src, dst)
        with h5py.File(path, "r") as dst:
            validate_groups(dst["data"], tid)
            require(inventory(dst) == before, "Lossless HDF5 verification failed")
        info = dict(
            original,
            source_sha256=original["sha256"],
            sha256=fingerprint(path),
            bytes=path.stat().st_size,
            storage="hdf5-gzip-tiles-v1",
        )
        path.rename(output)
        with receipt.open("x", encoding="utf8") as f:
            f.write(canonical(info) + "\n")
    print(f"{output.name}  {info['bytes']:,} bytes  all arrays identical", flush=True)
    return info


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("destination", type=Path)
    p.add_argument("--workers", type=int, choices=(1, 2, 3, 4), default=2)
    args = p.parse_args()
    source, dest = args.source, args.destination
    require(source.resolve() != dest.resolve(), "Choose a new destination")
    original = read_index(source)
    jobs = [(source, dest, info) for info in original["files"]]
    check(
        sum(info["bytes"] for _, _, info in jobs if not (dest / info["file"]).exists()),
        destination=dest,
    )
    dest.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(repack, jobs))
    index = dict(original, files=rows)
    path = dest / "index.json"
    if path.exists():
        require(read_index(dest) == index, "Different output catalog")
    else:
        with path.open("x", encoding="utf8", newline="\n") as f:
            f.write(json.dumps(index, indent=2) + "\n")
    print(
        "Verified",
        sum(r["episodes"] for r in rows),
        "episodes,",
        sum(r["bytes"] for r in rows),
        "bytes",
    )


if __name__ == "__main__":
    main()
