"""Connect an action-chunk predictor to the standard 20 Hz COLORS runner."""

from collections import deque

import numpy as np


def policy_input(obs):
    """One raw input row in the same layout as the table-only training example."""
    image = np.asarray(obs["rgb"])
    state = np.asarray(obs["proprio"])
    if image.shape != (224, 224, 3) or image.dtype != np.uint8:
        raise ValueError("Expected a 224 by 224 RGB image with uint8 channels")
    if (
        state.shape != (18,)
        or state.dtype.kind not in "fiu"
        or not np.isfinite(state).all()
    ):
        raise ValueError("Expected 18 finite proprioceptive values")
    if not isinstance(obs["language"], str) or not obs["language"].strip():
        raise ValueError("Missing instruction")
    return {
        "language": [obs["language"]],
        "observation.images.desk": image.transpose(2, 0, 1)[None].copy(),
        "observation.state": state[None].astype(np.float64, copy=True),
    }


class ChunkPolicy:
    """Predict W commands, execute the first K, then request a fresh observation.

    predict takes a one-row NumPy batch and returns (1, W, 7) in simulator units.
    reset_model clears any history kept inside the predictor between episodes.
    """

    def __init__(self, predict, *, predict_steps, execute_steps=None, reset_model=None):
        if execute_steps is None:
            execute_steps = predict_steps
        if (
            type(predict_steps) is not int
            or type(execute_steps) is not int
            or not 1 <= execute_steps <= predict_steps
        ):
            raise ValueError("Require 1 <= execute_steps <= predict_steps")
        if not callable(predict) or (
            reset_model is not None and not callable(reset_model)
        ):
            raise TypeError("Use callable prediction and reset functions")
        self.predict = predict
        self.predict_steps = predict_steps
        self.execute_steps = execute_steps
        self.reset_model = reset_model
        self._actions = deque()
        self._ready = False
        self._language = None

    def reset(self):
        self._ready = False
        self._actions.clear()
        self._language = None
        if self.reset_model is not None:
            self.reset_model()
        self._ready = True

    def act(self, obs):
        if not self._ready:
            raise RuntimeError("Call reset() before the first action of an episode")
        if self._language is not None and obs["language"] != self._language:
            raise ValueError("The instruction changed before reset()")
        if not self._actions:
            batch = policy_input(obs)
            prediction = np.asarray(self.predict(batch))
            if prediction.shape != (1, self.predict_steps, 7):
                raise ValueError(
                    f"Expected a (1, {self.predict_steps}, 7) action batch"
                )
            if (
                prediction.dtype.kind not in "fiu"
                or not np.isfinite(prediction).all()
                or np.any(prediction > 1)
                or np.any(prediction < -1)
            ):
                raise ValueError("Return finite simulator commands in [-1, 1]")
            self._language = obs["language"]
            # Own the queued values even if the model reuses its output buffer.
            commands = prediction[0, : self.execute_steps].astype(np.float64, copy=True)
            self._actions.extend(commands)
        return self._actions.popleft().copy()
