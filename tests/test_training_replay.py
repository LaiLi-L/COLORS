"""Independent replay keeps the first image comparison even if a redraw matches."""

from types import SimpleNamespace
from contextlib import nullcontext
import sys
import pytest

from colors import playback

np = pytest.importorskip("numpy")


@pytest.mark.parametrize("dense", [True, False])
@pytest.mark.parametrize("pixels", ["none", "all"])
def test_replay_preserves_motion_and_first_measurement(dense, pixels, monkeypatch):
    g = np.zeros((1, 1, 3), np.uint8)

    def camera(t, arm=False):
        return g + int(t) + int(arm)

    class World:
        def __init__(self):
            self.d = SimpleNamespace(
                time=0.0,
                qpos=np.zeros(9),
                qvel=np.zeros(9),
                warning=SimpleNamespace(number=[0]),
                maxuse_arena=2304,
            )
            self.t = 0
            self.step_count = 0

        def proprio(self):
            return np.zeros(18)

        def state(self):
            return self.t

        def step(self, a):
            self.t += 1
            self.d.time = self.t / 20
            self.step_count += 1

        def render(self, key):
            return camera(self.t, key == "wrist")

    world = World()

    def live(w):
        desk = w.render("desk")
        if w.t == 0:
            desk[0, 0, 1] += 1
        return {"observation/image": desk, "observation/wrist_image": w.render("wrist")}

    monkeypatch.setitem(
        sys.modules, "colors.openpi", SimpleNamespace(payload=live, WRIST="wrist")
    )
    monkeypatch.setitem(
        sys.modules, "colors.vision", SimpleNamespace(resize=lambda a: a)
    )
    monkeypatch.setattr(playback, "horizon", lambda task: 2)
    monkeypatch.setattr(
        playback,
        "score",
        lambda task, states: dict(strict=states == [0, 1, 2], first_correct=True),
    )
    obs = {
        key: np.stack([camera(t, j) for t in (0, 1, 2)])
        for j, key in enumerate(("rgb", "wrist_rgb"))
    }
    states = np.zeros((3, 19))
    states[:, 0] = np.arange(3) / 20
    sample = dict(
        obs=dict(
            proprio=np.zeros((2, 18)),
            rgb=obs["rgb"][:2],
            wrist_rgb=obs["wrist_rgb"][:2],
        ),
        actions=np.zeros((2, 7)),
        terminal=dict(
            proprio=np.zeros(18), rgb=obs["rgb"][2], wrist_rgb=obs["wrist_rgb"][2]
        ),
    )

    class Demo:
        language = "test"

        def __len__(self):
            return 2

        def trajectory(self):
            return sample

        def windows(self, size, wrist):
            yield sample

    ep = Demo()
    ep.dense = dense
    ep.camera_steps = (0, 1, 2) if dense else (0, 2)
    ep._group = {
        "states": states[:2],
        "terminal/states": states[-1],
        "cameras": {
            "agentview_rgb": obs["rgb"][::2],
            "eye_in_hand_rgb": obs["wrist_rgb"][::2],
        },
    }
    task = SimpleNamespace(
        language="test",
        objects=[],
        episode_id="test0",
        make_env=lambda: nullcontext(world),
    )
    r = playback._replay(
        "test_suite", 0, 0, task, nullcontext(ep), pixels, repeat_differences=3
    )
    assert r["max_proprio_error"] == r["max_simulator_error"] == 0
    assert r["strict"] and r["first_correct"] and world.step_count == 2
    details = r["cameras"]
    if pixels == "none":
        assert details["frames"] == 0 and "differences" not in details
    else:
        assert details["frames"] == (6 if dense else 4)
        assert details["identical"] == details["frames"] - 1
        assert details["differences"] == [
            dict(
                step=0,
                view="rgb",
                maximum=1,
                total=1,
                channels=1,
                repeats=3,
                reproduced=3,
                changed=3,
                variants=2,
                spread=1,
            )
        ]
