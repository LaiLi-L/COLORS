"""Distinguish visually identical and genuinely matched multi-prompt resets."""

import pytest

np = pytest.importorskip("numpy")


def test_stationary_tail_checks_terminal_pose_fingers_and_grip():
    from scripts.audit_demonstrations import _terminal_tail

    xyz = np.zeros((9, 3))
    fingers = np.zeros((9, 2))
    grip = np.ones(8)
    assert _terminal_tail(xyz, fingers, grip) == 8
    xyz[2, 1] = 0.01
    assert _terminal_tail(xyz, fingers, grip) == 5
    fingers[4, 0] = 0.002
    assert _terminal_tail(xyz, fingers, grip) == 3
    grip[-2] = -1
    assert _terminal_tail(xyz, fingers, grip) == 1
    xyz[-1, 0] = 0.002
    assert _terminal_tail(xyz, fingers, grip) == 0


def test_pairing_needs_scene_both_views_and_same_proprio():
    from scripts.audit_demonstrations import _paired

    row = dict(scene="a", rgb=("d", "w"), initial_proprio="p", prompt="red", slot=0)
    blue = dict(row, prompt="blue", slot=1)
    assert _paired([row, dict(row)])["shared_reset_episodes"] == 0
    for change in (
        dict(scene="b"),
        dict(rgb=("d", "v")),
        dict(rgb=("b", "w")),
        dict(initial_proprio="q"),
    ):
        assert _paired([row, dict(blue, **change)])["shared_reset_groups"] == 0
    result = _paired([row, blue, dict(row), dict(blue, initial_proprio="q")])
    assert result["shared_reset_groups"] == 1 and result["shared_reset_episodes"] == 3
    assert result["prompts_per_group"] == {2: 1}
    assert result["distinct_first_slots_per_group"] == {2: 1}
    assert result["inconsistent_reset_scenes"] == 1


def test_first_target_uses_workspace_slot_independent_of_name():
    from scripts.audit_demonstrations import _scene, _target
    from colors.contrast import quartet, queries

    first = quartet(("red", "cube", "on"), cue="hue", other="cylinder", foil="green")
    tasks = list(queries(first))
    assert len({_scene(t) for t in tasks}) == 1
    assert sorted(_target(t)["slot"] for t in tasks) == [0, 1, 2, 3]
    assert _target(first)["destination"] == ("on", "platform")
