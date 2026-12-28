"""Read the selected training episode without a simulator."""

from pathlib import Path
import json

import h5py
import numpy as np

ROOT = Path(__file__).resolve().parent


def main():
    ref = json.loads((ROOT / "task.json").read_text(encoding="utf8"))
    with h5py.File(ROOT / "demo.hdf5", "r") as file:
        data = file["data"]
        episode = data["demo_0"]
        obs = episode["obs"]
        n = len(episode["actions"])
        assert episode.attrs["episode_id"] == ref["episode_id"]
        assert data.attrs["suite"] == ref["suite"]
        assert episode["actions"].shape == (n, 7)
        assert np.array_equal(episode["time"][:], np.arange(n) / data.attrs["hz"])
        print(ref["suite"], episode.attrs["language"])
        print(n, "actions at", data.attrs["hz"], "Hz")
        for name in ("agentview_rgb", "eye_in_hand_rgb"):
            assert obs[name].shape == (n, 224, 224, 3)
            assert episode["terminal"][name].shape == (224, 224, 3)
            print(name, obs[name].shape, obs[name].dtype)
        action = episode["actions"][:, 6]
        close = np.flatnonzero(action > 0)
        if len(close):
            t = int(close[0])
            gap = obs["proprio"][t, 7] - obs["proprio"][t, 8]
            print(
                "First close", t, "opening before command", round(1000 * gap, 1), "mm"
            )
        print("First pre-action frame", obs["agentview_rgb"][0].shape)


if __name__ == "__main__":
    main()
