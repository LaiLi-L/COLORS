from colors.contrast import quartet
from colors.judge import grade
import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("robosuite")
vision = pytest.importorskip("colors.vision")


@pytest.mark.parametrize(
    "shape,relation",
    [("triangular_prism", "inside"), ("sphere", "on"), ("cylinder", "front_left")],
)
def test_real_physics(shape, relation):
    task = quartet(("red", shape, relation), scope="ci")
    with task.make_env() as env:
        state = env.d.qpos.copy()
        img = env.render()
        info = vision.masks(env)
        np.testing.assert_array_equal(img, env.render())
        rgb = vision.resize(img)
        assert not vision.compare(vision.stats(rgb, info), task)["issues"]
        frames = [env.state()]
        for action in env.actions():
            env.step(action)
            frames.append(env.state())
        assert grade(task.record(), frames)["strict"]
        env.reset()
        np.testing.assert_allclose(state, env.d.qpos, atol=1e-9, rtol=0)
        np.testing.assert_array_equal(img, env.render())
