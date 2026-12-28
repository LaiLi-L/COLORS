"""Export two training trajectories from one reset, changing just the color word."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess

import numpy as np

from colors.matched import train_groups
from colors.matched_camera import MatchedWorld, restore
from colors.matched_data import STRIDE, VIEWS
from colors.openpi import WRIST
from colors.protocol import require
from colors.station import HZ, HORIZON
from colors.vision import resize
from scripts.pack_matched import _source


def record(physics, cameras, out, font):
    tasks = [train_groups()[i][26] for i in (4, 44)]
    a, b = tasks
    require(
        a.objects == b.objects
        and a.cell[1:] == b.cell[1:]
        and a.cell[0] != b.cell[0]
        and a.language.replace("red", "blue") == b.language,
        "Expected a color intervention",
    )
    rows = [_source(t, physics, cameras) for t in tasks]
    require(
        np.array_equal(rows[0][0]["states"][0], rows[1][0]["states"][0]),
        "Reset differs",
    )
    out = out.resolve()
    out.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=out) as temp, MatchedWorld(a) as w:
        folder = Path(temp)
        # Keep labels outside the sensor frames. Only the paper figure carries text.
        (folder / "label.ttf").write_bytes(font.read_bytes())
        vf = ["pad=960:704:0:64:color=0xf6f7f9"]
        for x, task, color in zip(
            (0, 480), tasks, ("0xd64941", "0x2a5ccd"), strict=True
        ):
            vf.append(f"drawbox=x={x + 18}:y=25:w=14:h=14:color={color}:t=fill")
            vf.append(
                f"drawtext=fontfile=label.ttf:text='{task.language}':"
                f"fontsize=20:fontcolor=0x191b20:x={x + 44}:y=(64-text_h)/2"
            )
        vf.append("drawbox=x=479:y=0:w=2:h=704:color=0xe1e3e6:t=fill")
        cmd = [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "rawvideo",
            "-s",
            "960x640",
            "-r",
            str(HZ),
            "-pix_fmt",
            "rgb24",
            "-i",
            "pipe:0",
            "-an",
            "-vf",
            ",".join(vf),
            "-threads",
            "2",
            "-c:v",
            "libx264",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "clip.mp4",
        ]
        with subprocess.Popen(cmd, cwd=folder, stdin=subprocess.PIPE) as p:
            for i in range(HORIZON + 1):
                columns = []
                for arrays, views in rows:
                    restore(w, arrays["states"][i])
                    images = [w.render(camera) for camera in ("desk", WRIST)]
                    if i % STRIDE == 0:
                        require(
                            all(
                                np.array_equal(resize(image), views[k][i // STRIDE])
                                for k, image in zip(VIEWS, images, strict=True)
                            ),
                            "Video differs from the recorded camera",
                        )
                    columns.append(np.concatenate(images, axis=0))
                if i == 0:
                    require(np.array_equal(*columns), "Initial view drift")
                p.stdin.write(np.concatenate(columns, axis=1).tobytes())
        require(p.returncode == 0, "Encoder failed")
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-i",
                "clip.mp4",
                "-vf",
                "select=eq(n\\,91)",
                "-frames:v",
                "1",
                "-q:v",
                "2",
                "cover.jpg",
            ],
            cwd=folder,
            check=True,
        )
        (folder / "clip.mp4").replace(out / "colors_matched.mp4")
        (folder / "cover.jpg").replace(out / "colors_matched.jpg")
        print("Paired training comparison", a.episode_id, b.episode_id, HORIZON + 1)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("physics", "cameras", "out", "font"):
        p.add_argument("--" + name, type=Path, required=True)
    args = p.parse_args()
    record(**vars(args))
