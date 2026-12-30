"""Select the exact published shards for a training collection."""

import json
import os
from pathlib import Path

from .benchmark import suite_name
from .cube_data import release_root
from .fetch import RESOURCES, TRAINING_TAG, _retrieve
from .matched import NAME
from .protocol import require
from .training_paths import suite_directory, training_filename


def training_root(root=None):
    if root is None:
        root = os.getenv("COLORS_TRAINING_DATA") or release_root() / "training-1.2"
    return Path(root).expanduser()


def training_files(name):
    """Return immutable-release locations with shard numbers in canonical order."""
    from .classic_data import _installed, shard_count, shard_name
    from .demonstrations import MATCHED_INDEX, MATCHED_VERSION
    from .matched_tray import INDEX, TASKS, _entry, filename
    from .training_design import COPIES

    name = suite_name(name)
    require(name in COPIES or name == NAME, "Choose a suite with demonstrations")
    entries = []
    if name == NAME:
        original = json.loads((RESOURCES / MATCHED_INDEX).read_bytes())
        require(
            original["dataset"] == MATCHED_VERSION and len(original["files"]) == 120,
            "Incomplete Contrasts collection",
        )
        for number, row in enumerate(original["files"]):
            expected = f"colors_matched_{number:02d}_demo.hdf5"
            require(
                row["first_task"] == number
                and row["file"] == expected
                and row["suite"] == NAME,
                "Contrasts file order changed",
            )
            if number in TASKS:
                update = _entry(RESOURCES / INDEX, number)
                require(
                    update["original_sha256"] == row["sha256"]
                    and update["file"] == filename(number),
                    "Tray update does not match the original collection",
                )
                row = update
            entries.append(row)
    else:
        records = _installed()
        require(records is not None, "Install the indexed COLORS 1.2 reader")
        for number in range(shard_count(name)):
            row = records[shard_name(name, number)]
            require(
                row["suite"] == name and row["number"] == number,
                "Training shard does not match the selected suite",
            )
            entries.append(row)
    result = []
    for number, row in enumerate(entries):
        info = {key: row[key] for key in ("bytes", "sha256", "episodes")}
        result.append(
            dict(info, file=training_filename(name, number), shard=number, tag=TRAINING_TAG)
        )
    return result


def fetch_training(
    name,
    shard=0,
    *,
    root=None,
    source=None,
    dry_run=False,
    progress=None,
    workers=2,
    updates_only=False,
):
    """Fetch shard 0 by default. Pass None for a suite or just its tray updates.

    Data edition 1.2 uses suite directories beneath root. The reader includes
    the indexes and can open an individual HDF5 file without any sidecars.
    """
    require(type(workers) is int and workers in (1, 2), "Use one or two download workers")
    name = suite_name(name)
    files = training_files(name)
    if updates_only:
        require(
            name == NAME and shard is None,
            "Tray updates require colors_matched with shard=None",
        )
        from .matched_tray import TASKS

        files = [row for row in files if row["shard"] in TASKS]
    elif shard is not None:
        require(
            type(shard) is int and 0 <= shard < len(files),
            f"Choose a shard number between 0 and {len(files) - 1}",
        )
        files = [files[shard]]
    parent = training_root(root)
    target = suite_directory(parent, name)
    require(
        parent.suffix.lower() != ".zip"
        and (not parent.exists() or parent.is_dir())
        and not target.is_symlink()
        and target.resolve().parent == parent.resolve(),
        "Choose a training directory with regular suite folders",
    )
    if source is not None:
        source = Path(source).expanduser()
        folder = suite_directory(source, name)
        if folder.is_dir():
            source = folder
    return _retrieve(
        target, None, files, TRAINING_TAG, source, dry_run, progress, workers
    )
