"""Export synchronized training cameras, without resimulation or frame skipping."""

import argparse
from pathlib import Path
import subprocess
import tempfile

import colors


def render(name, root, dest):
    import numpy as np
    from PIL import Image

    suite = colors.load(name, split="train")
    task = suite.get_demo_task(0, 0)
    with suite.open_demo(0, 0, root=root) as episode:
        if episode.language != task.language:
            raise ValueError("Recording and task disagree")
        with tempfile.TemporaryDirectory(dir=dest) as temp:
            video = Path(temp) / "video.mp4"
            proc = None
            n = 0
            try:
                for chunk in episode.windows(50, wrist=True):
                    for obs in [
                        chunk["obs"],
                        *([chunk["terminal"]] if "terminal" in chunk else []),
                    ]:
                        rgb = np.concatenate([obs["rgb"], obs["wrist_rgb"]], axis=-2)
                        if rgb.ndim == 3:
                            rgb = rgb[None]
                        if proc is None:
                            _, h, w, _ = rgb.shape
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
                                    f"{w}x{h}",
                                    "-r",
                                    "20",
                                    "-i",
                                    "pipe:0",
                                    "-an",
                                    "-c:v",
                                    "libx264",
                                    "-threads",
                                    "2",
                                    "-crf",
                                    "19",
                                    "-pix_fmt",
                                    "yuv420p",
                                    "-movflags",
                                    "+faststart",
                                    str(video),
                                ],
                                stdin=subprocess.PIPE,
                            )
                        if n <= 110 < n + len(rgb):
                            Image.fromarray(rgb[110 - n]).save(
                                Path(temp) / "cover.jpg", quality=93
                            )
                        proc.stdin.write(rgb.tobytes())
                        n += len(rgb)
            finally:
                if proc is not None:
                    proc.stdin.close()
                    proc.wait()
            if not proc or proc.returncode or n != len(episode) + 1:
                raise ValueError(f"Failed export for {name}: {n} frames")
            video.replace(dest / (name + ".mp4"))
            (Path(temp) / "cover.jpg").replace(dest / (name + ".jpg"))
            print(name, w, h, n, task.language, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    out = Path(__file__).resolve().parents[1] / "docs" / "demos"
    out.mkdir(exist_ok=True)
    for suite_name in colors.list_suites(category="benchmark"):
        if suite_name != "CUBES-COLORS":
            render(suite_name, args.root, out)
