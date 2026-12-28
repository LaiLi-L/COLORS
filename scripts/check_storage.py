"""Optional local preflight for large exports. Never modify or follow indirect paths."""

import argparse
import json
import os
from pathlib import Path
import shutil
import stat

PROJECT = Path(__file__).resolve().parents[1]
CONFIG = Path("runs/storage-budget.json")


def logical_bytes(root):
    """Conservative file-size sum. Count hard-linked names separately."""
    total = 0
    with os.scandir(root) as entries:
        for entry in entries:
            info = entry.stat(follow_symlinks=False)
            if (
                getattr(info, "st_file_attributes", 0)
                & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                continue
            if stat.S_ISDIR(info.st_mode):
                total += logical_bytes(entry.path)
            elif stat.S_ISREG(info.st_mode):
                total += info.st_size
    return total


def check(extra, root=PROJECT, *, destination=None, report=False):
    """Run before a batch. Does not reserve capacity against concurrent writers."""
    config = root / CONFIG
    if not config.exists() and not report:
        return
    if type(extra) is not int or extra < 0:
        raise ValueError("Expected nonnegative additional bytes")
    limit = None
    if config.exists():
        limit = json.loads(config.read_text(encoding="utf8"))["max_bytes"]
        if type(limit) is not int or limit <= 0:
            raise ValueError("Invalid local storage budget")
    used = logical_bytes(root)
    # The output can live on another volume. Budget this operation even there.
    volume = (Path(destination) if destination is not None else root).resolve()
    while not volume.exists() and volume.parent != volume:
        volume = volume.parent
    free = shutil.disk_usage(volume).free
    result = dict(
        current_bytes=used,
        additional_bytes=extra,
        estimated_peak_bytes=used + extra,
        max_bytes=limit,
        free_bytes=free,
    )
    if report:
        print(json.dumps(result, indent=2))
    if limit is not None and used + extra > limit:
        raise ValueError(
            f"Projected workspace size {used + extra} exceeds {limit} bytes"
        )
    if extra > free:
        raise ValueError("Insufficient disk space")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extra-bytes", type=int, default=0)
    parser.add_argument("--destination", type=Path)
    args = parser.parse_args()
    check(args.extra_bytes, destination=args.destination, report=True)
