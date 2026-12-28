"""Produce compact, shareable local previews without touching an existing recording."""

from pathlib import Path
import json
from .benchmark import load


def demo(task, out, video=True):
    from .collect import record
    from .verify import verify

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    print(task.language, flush=True)
    record(task, out, rgb=True)
    result = verify(task, out, video)
    print(result["verdict"])
    print(out / task.episode_id, flush=True)


def showcase_tasks():
    return [
        *load("colors_twins"),
        load("colors_compass").get_task(9),
        load("colors_sequence").get_task(0),
    ]


def showcase(root):
    from .viewer import write_viewer
    from .verify import verify

    root = Path(root)
    tasks = showcase_tasks()
    for t in tasks:
        if not (root / t.episode_id / "run.json").exists():
            demo(t, root)
        elif not (root / t.episode_id / "replay.mp4").exists():
            verify(t, root, True)
    (root / "index.json").write_text(json.dumps([t.record() for t in tasks], indent=2))

    write_viewer(root, tasks)
