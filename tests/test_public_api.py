"""Use the same policy wrapper for named suites, existing manifests and generated tasks."""

import importlib
import pytest
import colors


def test_suite_reuses_objects_and_rejects_unintended_indices(monkeypatch):
    api = importlib.import_module("colors.evaluate")
    s = colors.load("colors_twins")
    assert s.get_task(0) is s[0]

    class Index:
        def __index__(self):
            return 1

    assert s[Index()] is s[1]
    for invalid in (True, False, 1.0, "1", -1, len(s)):
        with pytest.raises(IndexError):
            s.get_task(invalid)
    monkeypatch.setattr(
        api, "load", lambda *a, **k: pytest.fail("Unexpected second manifest load")
    )
    monkeypatch.setattr(api, "Environment", lambda task: task)
    assert s.make(0) is s[0]
    assert colors.make(s, task_id=1) is s[1]
    task = colors.sample(seed=43, total=(12, 15)).task
    assert colors.make(task) is task
    with pytest.raises(IndexError):
        colors.make(task, task_id=1)
    with pytest.raises(ValueError):
        colors.make(s, split="id")
    with pytest.raises(TypeError):
        colors.make({"steps": []})


def test_generated_environment_has_same_public_contract():
    pytest.importorskip("robosuite")
    np = pytest.importorskip("numpy")
    t = colors.sample(seed=43, total=(12, 15)).task
    with colors.make(t) as env:
        with pytest.raises(RuntimeError):
            env.step([0.0] * 7)
        obs, info = env.reset(options={"state": t.objects})
        assert (
            set(obs) == {"language", "proprio", "rgb"} and obs["language"] == t.language
        )
        assert obs["rgb"].shape == (224, 224, 3) and obs["proprio"].shape == (18,)
        assert info == {"horizon": len(t.steps) * 200}
        _, reward, done, truncated, meta = env.step([0.0] * 6 + [-1.0])
        assert not reward and not done and not truncated and not meta
        redo, _ = env.reset()
        assert np.array_equal(redo["rgb"], obs["rgb"]) and np.allclose(
            redo["proprio"], obs["proprio"]
        )
        with pytest.raises(ValueError):
            env.reset(options={"state": ()})
    with pytest.raises(RuntimeError):
        env.reset()
