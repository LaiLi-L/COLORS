from pathlib import Path
import pytest
from colors.author import load_program
from colors.program_score import grade_program
from colors import sample
from colors.probe import preview

pytest.importorskip("robosuite")


def test_authored_physics_and_event_independence():
    task = load_program(Path(__file__).parents[1] / "recipes/my_first_stack.yaml")
    with task.make_env() as world:
        frames = [world.state()]
        for a in world.actions():
            world.step(a)
            frames.append(world.state())
    verdict = grade_program(task, frames)
    assert verdict["strict"] and verdict["first_correct"]
    assert verdict["valid_fraction"] == 1 and verdict["prefix"] is None
    from dataclasses import replace

    conflicting = replace(task, before=task.before + (("store", "base"),))
    reaction = grade_program(conflicting, frames)
    assert reaction["final"] and not reaction["process"] and reaction["masked"]
    assert reaction["first_error"]["step"] == "base"


def test_new_gripper_clearance():
    s = sample(seed=811, index=4)
    assert s.axes["shape"] == 2 and s.axes["operation"] == 4
    _, image, metrics = preview(s)
    assert not metrics["issues"] and metrics["delta_e76"] >= 3
    assert image.shape == (224, 224, 3) and metrics["source_separation_px"] > 0
    assert 0 < metrics["aligned_visible_iou"] < 1
    with s.task.make_env() as w:
        states = [w.state()]
        for a in w.actions():
            w.step(a)
            states.append(w.state())
    assert grade_program(s.task, states)["strict"]


def test_invalid_policy_is_a_failure():
    from colors.openpi import Config, Client, rollout

    class Mistake:
        def reset(self):
            pass

        def infer(self, obs):
            assert len(obs) == 4 and obs["observation/state"].shape == (8,)
            return {"actions": [0] * 7}

    task = sample(seed=11, sequence=1, operation=2, space=1).task
    result = rollout(task, Client(Mistake(), Config()))
    assert result["failure"] == dict(kind="policy_error", step=0, error="ValueError")
    assert not result["strict"] and result["calls"] == 1
    assert result["actions"].shape == (200, 7)
