import pytest

np = pytest.importorskip("numpy")


def test_axis_angle_convention():
    from colors.openpi import axis_angle

    for w in (1, -1):
        np.testing.assert_array_equal(axis_angle([w, 0, 0, 0]), np.zeros(3))
    np.testing.assert_allclose(axis_angle([0, 1, 0, 0]), [np.pi, 0, 0])
    a = np.sqrt(0.5)
    np.testing.assert_allclose(axis_angle([-a, 0, 0, a]), [0, 0, 1.5 * np.pi])
    with pytest.raises(ValueError):
        axis_angle([0, 0, 0, 0])


@pytest.mark.parametrize(
    "response",
    [
        {},
        {"actions": [0] * 7},
        {"actions": [[0] * 7] * 4},
        {"actions": [[0] * 6] * 10},
        {"actions": [[1.001] * 7] * 10},
        {"actions": [[float("nan")] * 7] * 10},
        {"actions": [["0"] * 7] * 10},
        {"actions": [[True] * 7] * 10},
    ],
)
def test_decode_invalid(response):
    from colors.openpi import decode, Config

    with pytest.raises(ValueError):
        decode(response, Config())


def test_pending_reset_input_cadence():
    from colors.openpi import Client, Config

    class Probe:
        def reset(self):
            self.calls = 0

        def infer(self, obs):
            assert obs == {"prompt": "one instruction"}
            self.calls += 1
            return {"actions": np.arange(28, dtype=float).reshape(4, 7) / 27}

    impl = Probe()
    c = Client(impl, Config(4, 2))
    obs = {"prompt": "one instruction"}
    with pytest.raises(ValueError):
        c.step(obs)
    c.reset()
    a = c.step(obs)
    assert not c.needs_observation and impl.calls == 1
    with pytest.raises(ValueError):
        c.step(obs)
    second = c.step()
    assert second[0] == 7 / 27
    assert c.needs_observation and impl.calls == 1
    np.testing.assert_array_equal(c.step(obs), a)
    assert impl.calls == 2
    c.reset()
    assert c.needs_observation and not c.log
    np.testing.assert_array_equal(c.step(obs), a)
    assert impl.calls == 1


def test_response_deadline(monkeypatch):
    import colors.openpi as pi

    class Slow:
        def reset(self):
            pass

        def infer(self, obs):
            return {"actions": np.zeros((10, 7))}

    times = iter([1.0, 7.0])
    monkeypatch.setattr(pi, "perf_counter", lambda: next(times))
    c = pi.Client(Slow())
    c.reset()
    with pytest.raises(TimeoutError):
        c.step({})
    assert not c.active and not c.pending
