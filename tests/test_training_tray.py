"""The tray update reuses the existing scene registry and never edits a base file."""

import json
import pytest

from colors import load_training
from colors.archive import file_hash
from colors.demonstrations import shard_name
from colors.matched import NAME, CELLS, REPEATS, train_groups, motion_profile
from colors.matched_tray import (
    TASKS,
    VERSION,
    INDEX,
    DEFAULT,
    filename,
    metadata,
    profile,
    verify_file,
)
from colors.station import HORIZON, destination, digest


def test_all_revised_tasks_preserve_the_gripper_schedule():
    assert TASKS == tuple(i for i, t in enumerate(CELLS) if t[2] == "inside")
    assert len(TASKS) * REPEATS == 600
    for tid in TASKS:
        for t in train_groups()[tid]:
            adjusted = profile(t)
            old = motion_profile(t)
            timing = adjusted["timing"]
            assert timing[:6] == old.get("timing", DEFAULT)[:6]
            assert sum(timing) == HORIZON and timing[6] == 3 and min(timing) > 0
            assert adjusted["clearance"] == old.get("clearance", 0.142)
            x, y, z = destination("inside")
            assert adjusted["goal"] == pytest.approx((x, y, z + 0.034))
    with pytest.raises(ValueError, match="tray"):
        profile(train_groups()[0][0])


def test_revised_root_never_falls_back_to_an_old_tray(tmp_path):
    a, b = tmp_path / "old", tmp_path / "new"
    a.mkdir()
    b.mkdir()
    first, second = TASKS[:2]
    for k in (0, first, second):
        (a / shard_name(NAME, k)).touch()
    with pytest.raises(ValueError, match="Missing revised"):
        load_training(NAME, root=b, original_root=a)
    (b / filename(first)).touch()
    train = load_training(NAME, root=b, original_root=a)
    original = load_training(NAME, root=a)
    assert train.revised_tray and not original.revised_tray
    assert train.location(0) == original.location(0)
    assert original.location(first)[0].parent == a
    assert train.location(first)[0] == b / filename(first)
    with pytest.raises(FileNotFoundError, match="revised"):
        train.location(second)
    with pytest.raises(FileNotFoundError, match="revised"):
        train.open_demo(second)
    for k in TASKS:
        assert train.same_scene(k, 0) == original.same_scene(k, 0)
        assert train.get_demo_task(k, 0) == original.get_demo_task(k, 0)
    with pytest.raises(ValueError, match="Contrasts"):
        load_training("CUBES-COLORS", root=b, original_root=a)


def test_tray_index_requires_all_bindings_and_pins_payload(tmp_path, monkeypatch):
    from colors import matched_tray

    # Exercise the standalone receipt path independently of the wheel's pinned files.
    monkeypatch.setattr(matched_tray, "__file__", str(tmp_path / "module.py"))
    tid = TASKS[0]
    path = tmp_path / filename(tid)
    path.write_bytes(b"example")
    rows = [
        dict(
            dataset=VERSION,
            task_id=i,
            file=filename(i),
            episodes=REPEATS,
            steps=HORIZON * REPEATS,
            bytes=path.stat().st_size,
            sha256=file_hash(path),
            manifest_digest=metadata(i)["manifest_digest"],
        )
        for i in TASKS
    ]
    f = tmp_path / INDEX

    def save(data):
        f.write_text(
            json.dumps(dict(dataset=VERSION, files=data, digest=digest(data))), "utf8"
        )

    for data in (rows[:-1], rows[::-1], [rows[0]] + rows[:-1]):
        save(data)
        with pytest.raises(ValueError, match="index"):
            verify_file(path, tid)
    save(rows)
    assert verify_file(path, tid) == rows[0]
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Invalid"):
        verify_file(path, tid)
