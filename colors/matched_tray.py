"""Versioned tray placements for the unchanged matched-1.0 task registry."""

from contextlib import contextmanager
from functools import lru_cache
import json
from pathlib import Path

from .demonstrations import shard_metadata, validate_shard
from .matched import CELLS, NAME, REPEATS, motion_profile, train_groups
from .protocol import require
from .station import HORIZON, destination, digest
from .training_paths import available_file, training_filename

VERSION = "matched-tray-1.1"
INDEX = VERSION + ".json"
TASKS = tuple(i for i, cell in enumerate(CELLS) if cell[2] == "inside")
OFFSET_MM = 34
OPEN_TICKS = 3
DEFAULT = (27, 28, 13, 26, 36, 28, 14, 28)


def filename(tid):
    require(tid in TASKS, "Expected a tray instruction")
    return training_filename(NAME, tid)


def _previous(tid):
    return f"{NAME}-tray-1.1-{tid:03d}.hdf5"


def tray_path(root, tid):
    require(tid in TASKS, "Expected a tray instruction")
    return available_file(root, NAME, tid, _previous(tid))


@lru_cache(maxsize=256)
def is_tray_file(name):
    """Recognize the twelve revised shards even when a plan passes only a path."""
    return any(name in (filename(tid), _previous(tid)) for tid in TASKS)


def selected(root):
    """One revised shard selects this edition for all tray instructions."""
    if root is None:
        return False
    return (root / INDEX).is_file() or any(
        tray_path(root, t).is_file() for t in TASKS
    )


def profile(task):
    require(
        task.scope == "train" and task.cell[2] == "inside",
        "Expected a training tray placement",
    )
    base = motion_profile(task)
    tt = base.get("timing", DEFAULT)
    x, y, z = destination("inside")
    return dict(
        goal=(x, y, z + OFFSET_MM / 1000),
        clearance=base.get("clearance", 0.142),
        timing=(*tt[:6], OPEN_TICKS, sum(tt[6:]) - OPEN_TICKS),
    )


@lru_cache(maxsize=len(TASKS))
def metadata(tid):
    rows = train_groups()[tid]
    meta = shard_metadata(NAME, rows, tid)
    return dict(
        meta,
        dataset=VERSION,
        release_offset_mm=OFFSET_MM,
        withdrawal_ticks=OPEN_TICKS,
        manifest_digest=digest([(t.record(), profile(t)) for t in rows]),
    )


def checked_receipt(path, tid, row):
    from .archive import file_hash

    require(
        row["dataset"] == VERSION
        and row["task_id"] == tid
        and row["file"] == filename(tid)
        and path.name in (filename(tid), _previous(tid))
        and row["manifest_digest"] == metadata(tid)["manifest_digest"]
        and row["episodes"] == REPEATS
        and row["steps"] == HORIZON * REPEATS
        and row["bytes"] == path.stat().st_size
        and row["sha256"] == file_hash(path),
        "Invalid Contrasts tray shard",
    )
    return row


def _entry(index, tid):
    data = json.loads(index.read_bytes())
    rows = data["files"]
    require(
        data["dataset"] == VERSION
        and [r["task_id"] for r in rows] == list(TASKS)
        and digest(rows) == data["digest"],
        "Incomplete or inconsistent tray index",
    )
    return rows[TASKS.index(tid)]


def verify_file(path, tid):
    index = path.parent / INDEX
    installed = Path(__file__).parent / "resources" / INDEX
    pin = _entry(installed, tid) if installed.exists() else None
    sidecar = path.with_suffix(".json")
    if index.is_file():
        row = _entry(index, tid)
    elif sidecar.is_file():
        row = json.loads(sidecar.read_bytes())
    else:
        require(pin is not None, "Missing indexed reader or tray receipt")
        row = pin
    if row.get("file") == _previous(tid):
        row = dict(row, file=filename(tid))
    require(pin is None or pin == row, "Conflicting tray receipts")
    return checked_receipt(path, tid, row)


@contextmanager
def open_revised(path, tid, did, *, verify):
    import h5py
    from .matched_data import MatchedReader

    tasks = train_groups()[tid]
    if verify:
        verify_file(path, tid)
    with h5py.File(path, "r", rdcc_nbytes=2 << 20) as file:
        data = file["data"]
        validate_shard(data, metadata(tid), tasks)
        yield MatchedReader(data[f"demo_{did}"], tasks[did])
