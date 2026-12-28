"""Check the boundary between batch-major action predictions and the 20 Hz runner."""

import pytest

np = pytest.importorskip("numpy")
from examples.chunk_policy import ChunkPolicy, policy_input  # noqa: E402


def observation(step, language="Lift the red cube."):
    image = np.empty((224, 224, 3), dtype=np.uint8)
    image[:] = [step, step + 1, step + 2]
    return dict(
        language=language,
        rgb=image,
        proprio=np.full(18, step),
        episode_id="fixture",
        target="fixture",
        wrist_rgb=image,
    )


def test_only_the_three_standard_observations_are_visible():
    obs = observation(3)
    batch = policy_input(obs)
    assert set(batch) == {"language", "observation.state", "observation.images.desk"}
    assert batch["language"] == [obs["language"]]
    assert batch["observation.state"].shape == (1, 18)
    assert batch["observation.state"].dtype == np.float64
    image = batch["observation.images.desk"]
    assert image.shape == (1, 3, 224, 224)
    assert image.dtype == np.uint8 and image.flags.c_contiguous
    np.testing.assert_array_equal(image[0, :, 0, 0], [3, 4, 5])
    assert not np.shares_memory(image, obs["rgb"])
    for key, value in [
        ("rgb", image),
        ("language", " "),
        ("proprio", np.zeros(17)),
        ("proprio", np.full(18, np.nan)),
    ]:
        with pytest.raises(ValueError):
            policy_input(dict(obs, **{key: value}))


@pytest.mark.parametrize("execute", [1, 5, 13, 20])
def test_only_execute_the_chosen_prefix(execute):
    requests = []
    controls = np.zeros((220, 7), np.float64)
    controls[:, 0] = np.arange(220) / 220
    controls[:, -1] = np.where(np.arange(220) < 55, -1, 1)

    def predict(batch):
        tick = int(batch["observation.state"][0, 0])
        requests.append(tick)
        return controls[None, tick : tick + 20]

    policy = ChunkPolicy(predict, predict_steps=20, execute_steps=execute)
    policy.reset()
    actual = [policy.act(observation(i)) for i in range(200)]
    assert requests == list(range(0, 200, execute))
    np.testing.assert_array_equal(actual, controls[:200])


def test_reset_drops_leftovers_and_handles_reused_buffers():
    history = []
    output = np.zeros((1, 10, 7))

    def predict(batch):
        output.fill(batch["observation.state"][0, 0] / 100)
        return output

    policy = ChunkPolicy(
        predict, predict_steps=10, reset_model=lambda: history.append("reset")
    )
    with pytest.raises(RuntimeError):
        policy.act(observation(0))
    policy.reset()
    first = policy.act(observation(20))
    output.fill(-1)
    next_action = policy.act(observation(21))
    assert np.all(first == 0.2) and np.all(next_action == 0.2)
    with pytest.raises(ValueError, match="instruction"):
        policy.act(observation(22, "Lift the blue cube."))
    policy.reset()
    assert np.all(policy.act(observation(70, "Lift the blue cube.")) == 0.7)
    assert len(history) == 2


@pytest.mark.parametrize(
    "shape, value",
    [
        ((7,), 0),
        ((20, 7), 0),
        ((1, 20, 6), 0),
        ((1, 20, 7), np.nan),
        ((1, 20, 7), np.inf),
        ((1, 20, 7), -1.001),
        ((1, 20, 7), 1.001),
        ((1, 20, 7), 1j),
        ((1, 20, 7), True),
    ],
)
def test_invalid_outputs_are_rejected_without_clipping(shape, value):
    policy = ChunkPolicy(lambda _: np.full(shape, value), predict_steps=20)
    policy.reset()
    with pytest.raises(ValueError):
        policy.act(observation(0))


def test_execution_clock_configuration():
    for width, steps in [(0, 1), (32, 33), (1, False), (True, 1), (4, 1.0), (1, 0)]:
        with pytest.raises(ValueError):
            ChunkPolicy(lambda _: None, predict_steps=width, execute_steps=steps)


def test_clock_check_replays_a_training_task_and_keeps_the_last_prefix(monkeypatch):
    from types import SimpleNamespace
    from examples import check_chunks

    commands = np.zeros((40, 7))
    commands[:, 0] = np.arange(40) / 40
    commands[25:, -1] = 1.0
    task = SimpleNamespace(language=observation(0)["language"])

    def mock_dataset(name, **options):
        assert options["wrist"] is False
        return [
            {
                "language": [task.language] * 2,
                "action": commands.reshape(2, 20, 7),
                "action_is_pad": np.zeros((2, 20), dtype=bool),
                **{
                    k: np.concatenate(
                        [policy_input(observation(t))[k] for t in (0, 20)]
                    )
                    for k in ("observation.state", "observation.images.desk")
                },
            }
        ]

    def load(name, *, split):
        assert split == "train"
        return SimpleNamespace(get_demo_task=lambda t, d: task)

    def evaluate(episode, policy):
        assert episode is task
        policy.reset()
        for i, action in enumerate(commands):
            np.testing.assert_array_equal(policy.act(observation(i)), action)
        return {"strict": True}

    monkeypatch.setattr(check_chunks, "EpisodeDataset", mock_dataset)
    monkeypatch.setattr(check_chunks.colors, "load", load)
    monkeypatch.setattr(check_chunks.colors, "evaluate", evaluate)
    result = check_chunks.check("CUBES-COLORS", 0, 0, predict_steps=32, execute_steps=7)
    assert result["commands"] == 40 and result["calls"] == 6
    assert result["close_steps"] == [25] and result["strict_replay"]
    assert result["checked_frames"] == result["exact_frames"] == 2
    assert result["max_state_error"] == 0.0
