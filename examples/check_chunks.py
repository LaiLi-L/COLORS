"""Replay one training demonstration through the 20 Hz action-chunk interface."""

from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

import colors
from examples.action_chunks import EpisodeDataset
from examples.chunk_policy import ChunkPolicy, policy_input


def check(name, task_id, demo_id, *, root=None, predict_steps=20, execute_steps=5):
    """Feed recorded commands through a queue, checking the clock against the simulator."""
    seen = calls = exact = 0
    pixel_error = state_error = 0.0
    closes = []

    def recorded(batch):
        nonlocal calls
        if seen != calls * execute_steps or batch["language"] != [task.language]:
            raise ValueError(f"Unexpected predictor input at step {seen}")
        calls += 1
        commands = actions[seen : seen + predict_steps]
        out = np.zeros((1, predict_steps, 7), dtype=actions.dtype)
        out[0, : len(commands)] = commands
        return out

    class Replay(ChunkPolicy):
        def act(self, obs):
            nonlocal seen, exact, state_error, pixel_error
            # The training reader supplies one pre-action observation every second.
            if seen % 20 == 0:
                batch = policy_input(obs)
                row = seen // 20
                state = batch["observation.state"][0]
                desk = batch["observation.images.desk"][0]
                delta = np.abs(state - sample["observation.state"][row])
                state_error = max(state_error, float(delta.max()))
                ref = sample["observation.images.desk"][row]
                exact += int(np.array_equal(desk, ref))
                pixel_error += float(np.abs(desk.astype(np.int16) - ref).mean())
            action = super().act(obs)
            if not np.array_equal(action, actions[seen]):
                raise ValueError(f"Command changed at step {seen}")
            if action[-1] > 0 and (seen == 0 or actions[seen - 1, -1] <= 0):
                closes.append(seen)
            seen += 1
            return action

    playback = Replay(
        recorded, predict_steps=predict_steps, execute_steps=execute_steps
    )
    execute_steps = playback.execute_steps
    dataset = EpisodeDataset(
        name,
        root=root,
        task_ids=[task_id],
        demo_ids=[demo_id],
        chunk_size=20,
        wrist=False,
    )
    sample = dataset[0]
    actions = sample["action"][~sample["action_is_pad"]]
    task = colors.load(name, split="train").get_demo_task(task_id, demo_id)
    result = colors.evaluate(task, playback)
    if seen != len(actions) or calls != len(range(0, seen, execute_steps)):
        raise ValueError("Replay ended on a different control step")
    frames = len(sample["language"])
    return dict(
        suite=name,
        task_id=task_id,
        demo_id=demo_id,
        predict_steps=predict_steps,
        execute_steps=execute_steps,
        commands=seen,
        calls=calls,
        close_steps=closes,
        checked_frames=frames,
        exact_frames=exact,
        mean_absolute_rgb_error=pixel_error / frames,
        max_state_error=state_error,
        strict_replay=bool(result["strict"]),
    )


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument(
        "--suite",
        default="colors_matched",
        choices=colors.list_suites(category="benchmark", series="all"),
    )
    parser.add_argument("--task-id", type=int, default=0)
    parser.add_argument("--demo-id", type=int, default=0)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--predict-steps", type=int, default=20)
    parser.add_argument("--execute-steps", type=int, default=5)
    args = parser.parse_args()
    result = check(
        args.suite,
        args.task_id,
        args.demo_id,
        root=args.root,
        predict_steps=args.predict_steps,
        execute_steps=args.execute_steps,
    )
    print(json.dumps(result, indent=2, allow_nan=False))
    if not result["strict_replay"]:
        raise SystemExit("Recorded commands did not reproduce the training goal")


if __name__ == "__main__":
    main()
