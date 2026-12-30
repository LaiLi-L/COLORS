"""The offline check must visit each selected training file exactly once."""

from contextlib import contextmanager

import pytest

from examples.verify_training import MATCHED, check


class Collection:
    name = MATCHED
    revised_tray = True
    demonstrations = 3

    def __init__(self, root):
        self.paths = [root / "first.hdf5", root / "second.hdf5"]
        for path in self.paths:
            path.write_bytes(b"test")
        self.opened = []

    def refs(self):
        return iter(((0, 0), (1, 0), (0, 1)))

    def location(self, task_id, demo_id):
        return self.paths[task_id], f"data/demo_{demo_id}"

    @contextmanager
    def open_demo(self, task_id, demo_id, *, verify):
        assert verify
        self.opened.append((task_id, demo_id))
        if self.paths[task_id].read_bytes() != b"test":
            raise ValueError("checksum mismatch")
        yield


def test_each_file_checked_once(tmp_path):
    ds = Collection(tmp_path)
    log = []
    result = check(ds, on_file=lambda *a: log.append(a))
    assert result == dict(files=2, episodes=3, bytes=8)
    assert ds.opened == [(0, 0), (1, 0)]
    assert log == [(1, 2, ds.paths[0]), (2, 2, ds.paths[1])]


def test_preserve_name_when_verification_fails(tmp_path):
    ds = Collection(tmp_path)
    ds.paths[1].write_bytes(b"bad")
    with pytest.raises(ValueError, match="second.hdf5.*checksum mismatch"):
        check(ds)


def test_reject_missing_update_duplicate_or_short_mapping(tmp_path):
    ds = Collection(tmp_path)
    ds.revised_tray = False
    with pytest.raises(ValueError, match="matched-tray"):
        check(ds)
    ds.revised_tray = True
    ds.demonstrations = 4
    with pytest.raises(ValueError, match="Incomplete"):
        check(ds)
    ds.paths[1] = ds.paths[0]
    with pytest.raises(ValueError, match="Duplicate"):
        check(ds)
    assert not ds.opened
