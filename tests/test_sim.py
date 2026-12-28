import pytest
from colors import load

np = pytest.importorskip("numpy")

pytest.importorskip("robosuite")


def test_repeated_reset():
    with load().get_task(1).make_env() as w:
        q = w.d.qpos.copy()
        for action in w.actions():
            w.step(action)
        assert 0 < w.d.maxuse_arena < w.m.narena // 2
        assert w.m.narena == 32 * 1024**2
        assert not any(w.d.warning.number)
        assert np.linalg.norm(w.d.qpos - q) > 0.1
        w.reset()
        np.testing.assert_allclose(w.d.qpos, q, atol=1e-9, rtol=0)
        with pytest.raises(ValueError):
            w.step([0] * 6)


def test_no_selection():
    from colors.evaluate import evaluate

    class Idle:
        def reset(self):
            self.n = 0

        def act(self, obs):
            assert set(obs) == {"rgb", "proprio", "language"}
            assert obs["rgb"].shape == (320, 480, 3)
            self.n += 1
            return [0.0] * 6 + [-1.0]

    policy = Idle()
    result = evaluate(load().get_task(1), policy)
    assert (
        policy.n == 183 and result["failure"] == "no_selection" and not result["strict"]
    )
