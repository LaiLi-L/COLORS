from dataclasses import replace
from collections import Counter
import pytest
from colors.binary import MODES, OFFSETS, pair_tasks, audit_pairs
from colors.length import length_tasks, audit_lengths
from colors.station import canonical
from colors import load


@pytest.mark.parametrize("fold", range(5))
def test_p1_visibility_and_shared_evaluation(fold):
    common = []
    for mode in MODES:
        rows = [
            t.record() for g in OFFSETS for t in pair_tasks(g, mode=mode, fold=fold)
        ]
        r = audit_pairs(rows, mode, fold)
        assert r["target_pairs"] == dict(train=18, val=6, id=6, test=6)
        assert r["heldout_target_count"] == 0
        assert bool(r["heldout_visible_as_training_distractors"]) == (
            mode == "target-only"
        )
        common.append(canonical([t for t in rows if t["group"] in ("id", "test")]))
    assert common[0] == common[1]


def test_reject_visual_leak():
    rows = [t.record() for t in pair_tasks("train", mode="target-only")]
    with pytest.raises(ValueError, match="Forbidden visual"):
        audit_pairs(rows, "visual-strict", 0, complete=False)
    assert len(load("colors_pairs")) == 60
    assert len(load("colors_pairs", split="train")) == 180


def test_length():
    rows = [t.record() for g in ("train", "val", "eval") for t in length_tasks(g)]
    assert audit_lengths(rows) == dict(train=16, val=16, id=16, test=48)
    assert Counter(len(t.steps) for t in load("colors_length")) == {
        1: 4,
        2: 12,
        3: 24,
        4: 24,
    }
    assert {t.objects for t in length_tasks("id")} == {
        t.objects for t in length_tasks("test")
    }
    rogue = next(iter(length_tasks("test")))
    with pytest.raises(ValueError, match="Length leakage"):
        audit_lengths([replace(rogue, group="train").record()])
    with pytest.raises(ValueError, match="Missing"):
        audit_lengths(rows[1:])
