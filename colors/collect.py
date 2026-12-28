"""Record raw rollouts before grading. Re-running never replaces evidence."""

import json
from pathlib import Path
import time
import numpy as np
from .benchmark import load


def record(task, folder, fixed=False, rgb=False):
    start = time.perf_counter()
    path = folder / task.episode_id
    path.mkdir()
    states, proprio, qpos, qvel, actions, images = [], [], [], [], [], []
    with task.make_env() as env:

        def capture():
            states.append(env.state())
            proprio.append(env.proprio())
            qpos.append(env.d.qpos.copy())
            qvel.append(env.d.qvel.copy())
            if rgb:
                images.append(env.render())

        capture()
        for a in env.actions(True) if fixed else env.actions():
            actions.append(a)
            env.step(a)
            capture()
        np.savez_compressed(
            path / "trace.npz",
            proprio=proprio,
            qpos=qpos,
            qvel=qvel,
            action=actions,
            time=[f["t"] for f in states],
        )
        if rgb:
            np.save(path / "rgb.npy", np.asarray(images))
    (path / "states.json").write_text(json.dumps(states), encoding="utf8")
    meta = dict(
        task=task.record(),
        policy="fixed-order" if fixed else "scripted",
        seconds=time.perf_counter() - start,
        steps=len(actions),
        rgb=rgb,
    )
    (path / "run.json").write_text(json.dumps(meta, indent=2), encoding="utf8")
    print(task.episode_id, round(meta["seconds"], 2), flush=True)


def collect(folder, suite="colors_tiny", fixed=False, rgb=False):
    tasks = load(suite).tasks
    if fixed and suite != "colors_towers":
        raise ValueError("fixed-order requires colors_towers")
    folder = Path(folder)
    folder.mkdir(parents=True)
    (folder / "manifest.jsonl").write_text(
        "".join(json.dumps(t.record()) + "\n" for t in tasks), encoding="utf8"
    )
    for t in tasks:
        record(t, folder, fixed, rgb)
