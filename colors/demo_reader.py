"""Bounded reads of pre-action observations from one registered HDF5 episode."""

from operator import index

from .protocol import require
from .station import HZ

IMAGE = (224, 224, 3)
VIEWS = ("agentview_rgb", "eye_in_hand_rgb")


def _integer(value):
    try:
        if isinstance(value, bool):
            raise TypeError
        return index(value)
    except TypeError:
        raise ValueError("Use integer control indices") from None


class DemoReader:
    """Use via Suite.open_demo. The HDF5 handle belongs to its context manager."""

    def __init__(self, group, length):
        import numpy as np

        self._group = group
        self.language = group.attrs["language"]
        self._actions = group["actions"][:]
        self._time = group["time"][:]
        require(
            self._actions.shape == (length, 7)
            and np.isfinite(self._actions).all()
            and np.abs(self._actions).max() <= 1,
            "Invalid control",
        )
        require(
            np.array_equal(self._time, np.arange(length) / HZ), "Invalid control clock"
        )
        self.active_steps = length
        self.dense = True
        self.camera_steps = tuple(range(length + 1))

    def __len__(self):
        return len(self._actions)

    def _robot(self, start, stop, wrist):
        import numpy as np

        require(bool(self._group), "Demonstration is closed")
        require(0 <= start < stop <= len(self), "Window outside the demonstration")
        sample = dict(
            actions=self._actions[start:stop].copy(),
            time=self._time[start:stop].copy(),
        )
        fields = {"proprio": 18}
        if wrist:
            fields["ee_states"] = 6
        for name, sl in (("obs", slice(start, stop)), ("terminal", Ellipsis)):
            if name == "terminal" and stop < len(self):
                continue
            part = self._group[name]
            prefix = (len(self),) if name == "obs" else ()
            values = {}
            for field, width in fields.items():
                dataset = part[field]
                require(dataset.shape == prefix + (width,), "Invalid proprioception")
                arr = dataset[sl]
                require(np.isfinite(arr).all(), "Invalid proprioception")
                values[field] = arr
            sample[name] = values
        sample["obs"]["language"] = self.language
        return sample

    def trajectory(self, start=0, stop=None):
        """Read controls, times and robot state in [start, stop) without opening RGB."""
        start = _integer(start)
        stop = len(self) if stop is None else _integer(stop)
        return self._robot(start, stop, True)

    def _camera(self, section, field):
        import numpy as np

        dataset = self._group[section][field]
        prefix = (len(self),) if section == "obs" else ()
        require(
            dataset.shape == prefix + IMAGE and dataset.dtype == np.uint8,
            "Invalid RGB camera",
        )
        return dataset

    def _decision_frames(self, field):
        import numpy as np

        dataset = self._camera("obs", field)
        frames = np.empty((len(self) // HZ + 1, *IMAGE), np.uint8)
        # The release compresses tiles across 50 ticks. Read each block once,
        # keeping the global clock when a tile starts between two decisions.
        for first in range(0, len(self), 50):
            stop = min(first + 50, len(self))
            lo, hi = (first + HZ - 1) // HZ, (stop + HZ - 1) // HZ
            frames[lo:hi] = dataset[first:stop][(-first) % HZ :: HZ]
        frames[-1] = self._camera("terminal", field)[...]
        return frames

    def _chunk_frames(self, field, offsets, stride, end):
        if stride % HZ == 0:
            return self._decision_frames(field)[offsets // HZ]
        return self._camera("obs", field)[:end:stride]

    def chunks(self, steps=20, *, stride=None, wrist=False, trim_hold=True):
        """Return recorded inputs and future commands. Only true mask entries are labels."""
        import numpy as np

        require(
            type(trim_hold) is bool and type(wrist) is bool, "Use boolean chunk options"
        )
        steps = _integer(steps)
        stride = steps if stride is None else _integer(stride)
        require(
            0 < steps <= len(self)
            and 0 < stride <= len(self)
            and stride % self.camera_steps[1] == 0,
            "Use a stride on the recorded camera grid",
        )
        end = self.active_steps if trim_hold else len(self)
        offsets = np.arange(0, end, stride)
        ids = offsets[:, None] + np.arange(steps)
        mask = ids < end
        actions = np.zeros((len(offsets), steps, 7), self._actions.dtype)
        actions[mask] = self._actions[ids[mask]]
        obs = self.trajectory(0, end)["obs"]
        for key in ("proprio", "ee_states"):
            obs[key] = obs[key][offsets]
        for key, field in zip(("rgb", "wrist_rgb"), VIEWS, strict=True):
            if key == "wrist_rgb" and not wrist:
                continue
            obs[key] = self._chunk_frames(field, offsets, stride, end)
        return dict(obs=obs, actions=actions, mask=mask, time=self._time[offsets])

    def decisions(self, *, wrist=False):
        """One recorded input per second followed by its 20 expert actions."""
        require(len(self) % HZ == 0, "Expected whole seconds of controls")
        sample = self._robot(0, len(self), wrist)
        sample["time"] = sample["time"][::HZ].copy()
        sample["actions"] = sample["actions"].reshape(-1, HZ, 7)
        obs = sample["obs"]
        for key in ("proprio", "ee_states"):
            if key in obs:
                obs[key] = obs[key][::HZ].copy()
        for key, field in zip(("rgb", "wrist_rgb"), VIEWS, strict=True):
            if key == "wrist_rgb" and not wrist:
                continue
            frames = self._decision_frames(field)
            obs[key], sample["terminal"][key] = frames[:-1], frames[-1]
        return sample

    def read(self, start=0, stop=None, *, wrist=False):
        """Read [start, stop), retaining original times and the real terminal frame only at the end."""
        start = _integer(start)
        stop = len(self) if stop is None else _integer(stop)
        sample = self._robot(start, stop, wrist)
        for key, field in zip(("rgb", "wrist_rgb"), VIEWS, strict=True):
            if key == "wrist_rgb" and not wrist:
                continue
            sample["obs"][key] = self._camera("obs", field)[start:stop]
            if "terminal" in sample:
                sample["terminal"][key] = self._camera("terminal", field)[...]
        return sample

    def windows(self, size, *, wrist=False):
        """Stream non-overlapping chunks. Keep the last short chunk without padding."""
        size = _integer(size)
        require(size > 0, "Window size must be positive")
        for start in range(0, len(self), size):
            yield self.read(start, min(len(self), start + size), wrist=wrist)
