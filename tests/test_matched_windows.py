"""Check the 4- and 8-prompt Contrasts families independently of HDF5 and MuJoCo."""

from types import SimpleNamespace

import pytest

from colors.matched import REPEATS
from colors.matched_data import _cohorts
from scripts.check_matched_windows import summarize


class Registry:
    version = "matched-1.0"

    def __len__(self):
        return 120

    def refs(self):
        return ((t, d) for t in range(len(self)) for d in range(REPEATS))

    def scene_refs(self):
        return _cohorts().values()

    def get_demo_task(self, t, d):
        return SimpleNamespace(language=f"{t}/{d}")


def test_mixed_edition_scene_validation():
    train = Registry()
    rows = [
        dict(
            counts=dict(episodes=50, controls=10000, windows=500),
            reset_hashes=[None] * REPEATS,
            min_gripper_motion_mm=2.5,
            sha256=str(t),
        )
        for t in range(len(train))
    ]
    for i, refs in enumerate(train.scene_refs()):
        for t, d in refs:
            rows[t]["reset_hashes"][d] = str(i)
    proof = summarize(train, rows)
    assert proof["resets"] == 1140
    assert proof["groups"] == {4: 780, 8: 360}
    assert proof["counts"]["episodes"] == 6000
    assert proof["updated"] == 12 and proof["reused"] == 108
    rows[9]["reset_hashes"][0] = "different"
    with pytest.raises(ValueError, match="Inconsistent Contrasts scene"):
        summarize(train, rows)
