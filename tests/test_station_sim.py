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
        assert 0 < env.d.maxuse_arena < env.m.narena // 2
        assert env.m.narena == 32 * 1024**2
        assert not any(env.d.warning.number)
        assert grade(task.record(), frames)["strict"]
        env.reset()
        np.testing.assert_allclose(state, env.d.qpos, atol=1e-9, rtol=0)
        np.testing.assert_array_equal(img, env.render())


@pytest.mark.parametrize("flag", ["mjWARN_CONTACTFULL", "mjWARN_CNSTRFULL"])
def test_exhausted_simulation_workspace_invalidates_the_step(flag):
    import mujoco
    from colors import load

    task = load("colors_matched", split="train").get_demo_task(0, 0)
    with task.make_env() as env:
        assert env.m.narena == 32 * 1024**2
        env.d.warning.number[getattr(mujoco.mjtWarning, flag)] = 1
        with pytest.raises(RuntimeError, match="workspace exhausted"):
            env.step([0.0] * 6 + [-1.0])
        env.reset()
        assert not any(env.d.warning.number)
