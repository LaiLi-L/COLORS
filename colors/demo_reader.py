"""Bounded reads of pre-action observations from one registered HDF5 episode."""

from operator import index

from .protocol import require
from .station import HZ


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

    def __len__(self):
        return len(self._actions)

    def read(self, start=0, stop=None, *, wrist=False):
        """Read [start, stop), retaining original times and the real terminal frame only at the end."""
        import numpy as np

        start = _integer(start)
        stop = len(self) if stop is None else _integer(stop)
        require(0 <= start < stop <= len(self), "Window outside the demonstration")
        require(bool(self._group), "Demonstration is closed")
        interval = slice(start, stop)
        sample = dict(
            actions=self._actions[interval].copy(),
            time=self._time[interval].copy(),
        )
        keys = dict(rgb="agentview_rgb", proprio="proprio")
        if wrist:
            keys.update(wrist_rgb="eye_in_hand_rgb", ee_states="ee_states")
        for name in ("obs", "terminal"):
            if name == "terminal" and stop < len(self):
                continue
            prefix = (len(self),) if name == "obs" else ()
            selection = interval if name == "obs" else Ellipsis
            values = {}
            for key, field in keys.items():
                dataset = self._group[name][field]
                if key in ("proprio", "ee_states"):
                    width = 18 if key == "proprio" else 6
                    require(
                        dataset.shape == prefix + (width,), "Invalid proprioception"
                    )
                    arr = dataset[selection]
                    require(np.isfinite(arr).all(), "Invalid proprioception")
                else:
                    require(
                        dataset.shape == prefix + (224, 224, 3)
                        and dataset.dtype == np.uint8,
                        "Invalid RGB camera",
                    )
                    arr = dataset[selection]
                values[key] = arr
            sample[name] = values
        sample["obs"]["language"] = self.language
        return sample

    def windows(self, size, *, wrist=False):
        """Stream non-overlapping chunks. Keep the last short chunk without padding."""
        size = _integer(size)
        require(size > 0, "Window size must be positive")
        for start in range(0, len(self), size):
            yield self.read(start, min(len(self), start + size), wrist=wrist)
