"""Validate by playing back actions through fresh physics, then export observations only."""

import json
from pathlib import Path
import subprocess
import numpy as np
from .evaluate import score, horizon
from .station import VERSION, canonical


def verify(task, folder, video=False):
    p = Path(folder) / task.episode_id
    meta = json.loads((p / "run.json").read_text())
    if meta["task"] != json.loads(json.dumps(task.record())):
        raise ValueError("Wrong task version")
    rgb = np.load(p / "rgb.npy", mmap_mode="r")
    frames = json.loads((p / "states.json").read_text())
    checks = []
    with np.load(p / "trace.npz") as data, task.make_env() as w:
        actions = data["action"]
        if not len(rgb) == len(frames) == len(actions) + 1:
            raise ValueError("Observation count mismatch")
        if len(actions) != horizon(task):
            raise ValueError("Incomplete trajectory")
        w.reset()
        for i in range(len(rgb)):
            if i:
                w.step(actions[i - 1])
            for key, actual in [
                ("qpos", w.d.qpos),
                ("qvel", w.d.qvel),
                ("proprio", w.proprio()),
                ("time", w.d.time),
            ]:
                np.testing.assert_allclose(actual, data[key][i], atol=1e-9, rtol=0)
            if canonical(w.state()) != canonical(frames[i]):
                raise ValueError(f"Replayed event evidence diverged at frame {i}")
            if i in (0, len(actions) // 2, len(actions)):
                np.testing.assert_array_equal(w.render(), rgb[i])
                checks.append(i)
        verdict = score(task, frames)
        if not verdict["strict"] or meta["policy"] != "scripted":
            raise ValueError("Not an accepted expert demonstration")
        import h5py

        if task.protocol == VERSION:
            from .vision import resize

            public = np.stack([resize(x) for x in rgb])
        else:
            public = rgb
        with h5py.File(p / "demo.h5", "w") as h:
            h.attrs.update(
                format="colors-actions-v1"
                if task.protocol == VERSION
                else "colors-tiny-v1",
                language=task.language,
                purpose="diagnostic_only",
                protocol=task.protocol,
                hz=20,
                controller="Panda OSC_POSE delta + GRIP",
            )
            h.create_dataset(
                "obs/rgb",
                data=public[:-1],
                chunks=(1, *public.shape[1:]),
                compression="lzf",
            )
            h["obs/proprio"] = data["proprio"][:-1]
            h["actions"] = actions
            h["time"] = data["time"][:-1]
            h["terminal/rgb"] = public[-1]
            h["terminal/proprio"] = data["proprio"][-1]
        with h5py.File(p / "demo.h5", "r") as h:
            for i in (0, len(actions) // 2, len(actions) - 1):
                np.testing.assert_array_equal(h["obs/rgb"][i], public[i])
                np.testing.assert_array_equal(h["obs/proprio"][i], data["proprio"][i])
                np.testing.assert_array_equal(h["actions"][i], actions[i])
            np.testing.assert_array_equal(h["terminal/rgb"][:], public[-1])
    result = dict(actions=len(actions), checked_rgb=checks, verdict=verdict)
    (p / "verified.json").write_text(json.dumps(result, indent=2))
    if video:
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb24",
                "-s",
                "480x320",
                "-r",
                "20",
                "-i",
                "-",
                "-c:v",
                "libx264",
                "-crf",
                "15",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(p / "replay.mp4"),
            ],
            input=rgb.tobytes(),
            check=True,
        )
    return result
