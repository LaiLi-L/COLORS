"""Turn any committed station rollout, successful or failed, into an audited local clip."""

from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import which
import subprocess
import json
from math import dist
import gzip
from .validation import read_manifest, row_for
from .station import (
    canonical,
    digest,
    HZ,
    BIN,
    INNER,
    RIM,
    MARKER,
    ANGLE,
    PAD,
    PAD_HALF,
)
from .protocol import require
from .eligibility import restore
from .judge import extents, EDGE
from .cubes import (
    BOX,
    PLATFORM,
    TABLE,
    TABLE_TOLERANCE,
    DESTINATIONS,
    CubeTask,
    STORAGE_ID as CUBES,
    cube_extents,
)


def geometry(task, frame):
    n = task.target
    x, y, z = frame["objects"][n]
    cube = isinstance(task, CubeTask)
    if cube and task.operation == "hold":
        return dict(
            goal="hold",
            color=task.target_color,
            position_mm=[v * 1000 for v in (x, y, z)],
            supports=[a for a, b in frame["supports"] if b == n],
        )
    if cube:
        hx, hy, hz = cube_extents(task.item(n), frame["quat"][n])
        rel, tray, platform = task.operation, BOX, PLATFORM
    else:
        hx, hy, hz = extents(task.item(n).shape, frame["quat"][n])
        rel, tray, platform = task.cell[2], BIN, PAD
    out = dict(
        goal=rel,
        position_mm=[v * 1000 for v in (x, y, z)],
        top_mm=(z + hz) * 1000,
        supports=[a for a, b in frame["supports"] if b == n],
        speed=frame["speed"][n],
    )
    if cube:
        out.update(
            color=task.target_color,
            side_mm=task.item(n).size * 1000,
            destination_mm=[v * 1000 for v in DESTINATIONS[rel]],
        )
    if rel == "place":
        out.update(
            radius_mm=1000 * dist((x, y), TABLE),
            allowed_radius_mm=[0, 1000 * TABLE_TOLERANCE],
        )
    if rel == "inside":
        out.update(
            top_limit_mm=(RIM - EDGE) * 1000,
            clearance_mm=[
                (INNER[0] - abs(x - tray[0]) - hx - EDGE) * 1000,
                (INNER[1] - abs(y - tray[1]) - hy - EDGE) * 1000,
            ],
        )
    if rel == "on":
        out.update(
            clearance_mm=[
                (PAD_HALF - abs(x - platform[0]) - hx - EDGE) * 1000,
                (PAD_HALF - abs(y - platform[1]) - hy - EDGE) * 1000,
            ]
        )
    if rel in ANGLE:
        out.update(radius_mm=1000 * dist((x, y), MARKER), allowed_radius_mm=[71, 112])
    return out


def reexecute(t, original, path, result, stored, video):
    from PIL import Image
    import numpy as np
    from .vision import resize

    keys = {0, len(stored) - 1, *[e["frame"] for e in result["events"]]}
    with t.make_env() as w, np.load(original / "trace.npz") as trace:
        proc = None
        if video:
            proc = subprocess.Popen(
                [
                    "ffmpeg",
                    "-loglevel",
                    "error",
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "rgb24",
                    "-s",
                    "480x320",
                    "-r",
                    str(HZ),
                    "-i",
                    "-",
                    "-c:v",
                    "libx264",
                    "-threads",
                    "1",
                    "-crf",
                    "15",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    str(path / "replay.mp4"),
                ],
                stdin=subprocess.PIPE,
            )
        try:
            q, v, a = trace["qpos"], trace["qvel"], trace["action"]
            for i, s in enumerate(stored):
                if i:
                    w.step(a[i - 1])
                np.testing.assert_allclose(q[i], w.d.qpos, atol=1e-9, rtol=0)
                np.testing.assert_allclose(v[i], w.d.qvel, atol=1e-9, rtol=0)
                require(
                    canonical(s) == canonical(w.state()),
                    "Replayed contact events changed",
                )
                if i in keys or video:
                    image = w.render()
                    if i in keys:
                        Image.fromarray(image).save(
                            path / ("start.jpg" if i == 0 else f"frame-{i}.jpg"),
                            quality=96,
                        )
                    if i in (0, len(stored) - 1):
                        with Image.open(
                            original / ("initial.png" if i == 0 else "final.png")
                        ) as im:
                            np.testing.assert_array_equal(resize(image), np.array(im))
                    if video:
                        proc.stdin.write(image.tobytes())
        finally:
            if proc:
                proc.stdin.close()
                require(proc.wait() == 0, "Video encoding failed")


def replay(root, episode_id, out, video=True):
    root = Path(root)
    header, rows = read_manifest(root)
    raw = next((r for r in rows if r["episode_id"] == episode_id), None)
    require(raw is not None, "No such episode in the manifest")
    original = root / episode_id
    if raw.get("suite") == CUBES:
        from .cube_trials import frozen
        from .production import read_attempt

        _, plan = frozen(root)
        t = next(t for _, _, t in plan if t.episode_id == episode_id)
        read_attempt(t, original, deep=True)
        result = json.loads((original / "result.json").read_text())["score"]
    else:
        require(raw.get("suite") == "contrast-0.1", "Unsupported replay suite")
        t = restore(raw)
        result = row_for(raw, original, header["policy"], deep=True)
    with gzip.open(original / "states.json.gz", "rt", encoding="utf8") as f:
        stored = json.load(f)
    if video:
        require(which("ffmpeg"), "ffmpeg is unavailable. Choose --no-video.")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    destination = out / t.episode_id
    require(not destination.exists(), "Use a new replay destination")
    with TemporaryDirectory(dir=out, prefix=".pending-") as tmp:
        path = Path(tmp) / "episode"
        path.mkdir()
        reexecute(t, original, path, result, stored, video)
        meta = dict(
            policy=header["policy"],
            task_digest=digest(raw),
            actions=len(stored) - 1,
            verdict=result,
            geometry=geometry(t, stored[-1]),
            checked_states=len(stored),
            language=t.language,
            steps=t.steps,
            checked_rgb=[0, len(stored) - 1],
        )
        (path / "verified.json").write_text(canonical(meta))
        path.rename(destination)
    return t, meta


def inspect(root, episode_id, out, video=True):
    from .viewer import write_viewer

    t, r = replay(root, episode_id, out, video)
    write_viewer(
        out,
        [t],
        description="由保存的动作和初态重新执行。已核对每一帧动力学状态、接触记录与首末图像。",
    )
    print(r["policy"], r["verdict"]["failure"], r["geometry"])
    return r
