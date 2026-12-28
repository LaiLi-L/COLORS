"""Local Studio media derived from the same immutable program and raw evidence."""

import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import which, copyfile
from .generator import check
from .protocol import require
from .station import digest, canonical
from .author import write_program


def inspect_eligible(s, photo):
    from .program import TaskProgram

    t = s.task
    require(
        isinstance(t, TaskProgram) and photo["task_digest"] == digest(t.record()),
        "Program identity mismatch",
    )
    return [
        t.bindings[n.id] for n in t.nodes if not any(b == n.id for _, b in t.before)
    ]


def describe(s, photo, *, verdict=None, video=False, seed=None, index=None):
    eligible = inspect_eligible(s, photo)
    task = s.task
    return dict(
        **s.record(),
        allowed_first=eligible,
        inventory=task.record()["objects"],
        nodes=task.record()["nodes"],
        order=task.order,
        before=task.before,
        bindings=task.bindings,
        family=task.family,
        source_seed=seed,
        index=index,
        measure=photo,
        verdict=verdict,
        video=bool(video),
        stage="replay" if verdict is not None else "preview",
        seconds=10 * len(task.nodes),
        program=task.record(),
    )


def save_preview(s, dest, *, seed, index=0):
    from .probe import preview
    from PIL import Image

    path = Path(dest) / s.task.episode_id
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with TemporaryDirectory(dir=path.parent, prefix=".pending-") as tmp:
            stage = Path(tmp) / "item"
            stage.mkdir()
            native, image, photo = preview(s)
            Image.fromarray(native).save(stage / "start.jpg", quality=96)
            Image.fromarray(image).save(stage / "initial.png")
            write_program(s.task, stage / "program.json")
            (stage / "preview.json").write_text(canonical(photo))
            stage.rename(path)
    photo = json.loads((path / "preview.json").read_text())
    return describe(s, photo, seed=seed, index=index)


def execute_live(s, root):
    """Generate a single diagnostic rollout privately, retain failed tasks unchanged."""
    from .production import record, read_attempt
    from .probe import inspect

    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    folder = root / s.task.episode_id
    if not folder.exists():
        with TemporaryDirectory(dir=root, prefix=".pending-") as tmp:
            stage = Path(tmp) / "rollout"
            stage.mkdir()
            record(
                s.task,
                stage,
                inspect_image=lambda photo, masks: inspect(s, photo, masks),
            )
            read_attempt(s.task, stage, True)
            stage.rename(folder)
    return folder


def film(s, original, dest, video=None, *, seed, index=0):
    """Step the saved actions again and compare every physics/contact sample before export."""
    from .production import read_attempt
    from .inspection import reexecute
    from .dataset import fingerprint

    task = s.task
    original = Path(original)
    path = Path(dest) / task.episode_id
    path.parent.mkdir(parents=True, exist_ok=True)
    if video is None:
        video = bool(which("ffmpeg"))
    require(not video or which("ffmpeg"), "FFmpeg missing")
    read_attempt(task, original, True)
    meta = json.loads((original / "result.json").read_text())
    require(
        fingerprint(original / "inspection.json") == meta["files"]["inspection.json"],
        "Changed image evidence",
    )
    photo = json.loads((original / "inspection.json").read_text())
    require(photo["objects"] == meta["objects"], "Photometry mismatch")
    item = describe(
        s, photo, verdict=meta["score"], video=video, seed=seed, index=index
    )
    stamp = dict(
        task=item["task_digest"],
        physics=meta["physics"],
        score=digest(meta["score"]),
        images=digest(photo),
    )
    if (path / "verified.json").exists():
        prior = json.loads((path / "verified.json").read_text())
        require(
            prior["source"] == stamp,
            "Previously recorded media belong to another rollout",
        )
        require(
            all(fingerprint(path / k) == v for k, v in prior["files"].items()),
            "Changed playback files",
        )
        if not video or "replay.mp4" in prior["files"]:
            item["video"] = "replay.mp4" in prior["files"]
            return item
    with TemporaryDirectory(dir=path.parent, prefix=".pending-") as tmp:
        stage = Path(tmp) / "clip"
        stage.mkdir()
        with gzip.open(original / "states.json.gz", "rt", encoding="utf8") as f:
            states = json.load(f)
        reexecute(task, original, stage, meta["score"], states, video)
        write_program(task, stage / "program.json")
        copyfile(original / "initial.png", stage / "initial.png")
        copyfile(original / "inspection.json", stage / "preview.json")
        record = dict(
            source=stamp,
            actions=len(states) - 1,
            checked_states=len(states),
            files={f.name: fingerprint(f) for f in stage.iterdir()},
        )
        (stage / "verified.json").write_text(canonical(record))
        if not path.exists():
            stage.rename(path)
        else:
            require(
                json.loads((path / "preview.json").read_text()) == photo,
                "Preview and rollout differ",
            )
            for f in sorted(stage.iterdir(), key=lambda p: p.name == "verified.json"):
                f.replace(path / f.name)
    return item


def catalog(source, out, video=None, limit=None):
    """Re-encode once for the no-server edition. No paths into the host are embedded."""
    source, out = Path(source), Path(out)
    configuration = json.loads((source / "request.json").read_text())
    tasks = check(source)
    items = []
    for i, s in enumerate(tasks):
        if limit is not None and i >= limit:
            break
        run = source / "physics" / s.task.episode_id
        data = film(
            s,
            run,
            out / "assets",
            video,
            seed=configuration["request"]["seed"],
            index=i + configuration.get("start", 0),
        )
        items.append(data)
        print(
            i + 1, len(tasks), s.task.episode_id, data["verdict"]["strict"], flush=True
        )
    require(items, "No program media")
    result = dict(
        version=configuration["version"],
        request=configuration["request"],
        source=configuration["manifest_digest"],
        items=items,
    )
    (out / "catalog.json").write_text(canonical(result), encoding="utf8")
    return result
