"""Small counterexamples to silent timing, gripper and exposure errors."""

import pytest

np = pytest.importorskip("numpy")


def test_motion_requires_real_finger_response_and_one_grasp_per_atom():
    from scripts.audit_training import _motion

    actions = np.zeros((200, 7))
    actions[:, 6] = -1
    actions[55:158, 6] = 1
    prop = np.zeros((201, 18))
    prop[:, 7] = 0.04
    prop[60:163, 7] = 0.02
    ee = np.zeros((201, 6))
    ee[:, 0] = np.arange(201) * 0.01
    result = _motion(actions, prop, ee, hold=False)
    assert result["close"] == [55] and result["release"] == [158]
    assert result["windows"] == 191 and result["under_1mm"] == 0
    with pytest.raises(ValueError, match="Finger"):
        _motion(actions, np.zeros_like(prop), ee, hold=False)
    with pytest.raises(ValueError, match="sequence"):
        _motion(actions, prop, ee, hold=True)
    actions[158:, 6] = 1
    assert _motion(actions, prop, ee, hold=True)["release"] == []
    actions[80, 6] = -1
    with pytest.raises(ValueError, match="sequence"):
        _motion(actions, prop, ee, hold=True)


def test_shared_images_are_not_independent_visual_starts():
    from scripts.audit_training import summarize

    rows = [
        dict(
            id=i,
            prompt=p,
            rgb=(a, b),
            close=[55],
            release=[],
            steps=200,
            translation_at_limit=0,
            under_1mm=0,
            windows=191,
        )
        for i, (p, a, b) in enumerate(
            [("a", 1, 2), ("b", 1, 2), ("a", 1, 3), ("a", 1, 2)]
        )
    ]
    result = summarize(rows)
    assert result["initial_image_pairs"] == 2
    assert result["initial_image_pairs_with_multiple_prompts"] == 1
    assert result["distinct_image_pair_and_prompt"] == 3
    assert result["close_step_within_atom"] == {"55": 4}
    with pytest.raises(ValueError, match="duplicate"):
        summarize(rows + rows)
