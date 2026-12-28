"""Read eight demonstrations from the same training scene, with no simulator."""

from pathlib import Path
import json

import h5py
import numpy as np


def read_scene(root):
    """Yield the original reference, instruction, RGB pairs and action chunks."""
    root = Path(root)
    refs = json.loads((root / "tasks.json").read_text(encoding="utf8"))["tasks"]
    if len(refs) != 8 or len({r["episode_id"] for r in refs}) != 8:
        raise ValueError("Expected eight distinct demonstrations")
    with h5py.File(root / "scene.hdf5", "r") as file:
        data = file["data"]
        initial = None
        for i, ref in enumerate(refs):
            group = data[f"demo_{i}"]
            if ref["episode_id"] != group.attrs["episode_id"]:
                raise ValueError("Check the order in tasks.json")
            cameras = group["cameras"]
            ticks = cameras["step"][:]
            actions = group["actions"][:]
            if actions.shape != (200, 7) or not np.array_equal(
                ticks, np.arange(0, 201, 20)
            ):
                raise ValueError("Unexpected camera or action clock")
            desk = cameras["agentview_rgb"][:]
            wrist = cameras["eye_in_hand_rgb"][:]
            state = group["obs/proprio"][:]
            start = (desk[0], wrist[0], state[0])
            if initial is None:
                initial = tuple(x.copy() for x in start)
            elif not all(
                np.array_equal(a, b) for a, b in zip(initial, start, strict=True)
            ):
                raise ValueError("Initial observations differ")
            # Image t precedes its 20 commands. The final image has no action.
            yield (
                ref,
                {
                    "language": group.attrs["language"],
                    "desk": desk[:-1],
                    "wrist": wrist[:-1],
                    "state": state[ticks[:-1]],
                    "actions": actions.reshape(10, 20, 7),
                },
            )


def main():
    root = Path(__file__).resolve().parent
    for ref, row in read_scene(root):
        print(
            f"Task {ref['task_id']:02d} / demo {ref['demo_id']:02d}   {row['language']}"
        )
    print("One reset, eight training instructions")
    for key in ("desk", "wrist", "state", "actions"):
        print(key, row[key].shape, row[key].dtype)


if __name__ == "__main__":
    main()
