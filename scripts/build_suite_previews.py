"""Export synchronized training cameras, without resimulation or frame skipping."""

import argparse
from pathlib import Path
import subprocess
import tempfile

import colors
from colors.cubes import SUITE


def export_inputs(name, root, dest):
    """Use the exact observation before the first action of demonstration zero."""
    from PIL import Image

    suite = colors.load(name, split="train")
    dest.mkdir(exist_ok=True)
    for tid in range(len(suite) if name == SUITE else 1):
        task = suite.get_demo_task(tid, 0)
        with suite.open_demo(tid, 0, root=root) as episode:
            if episode.language != task.language:
                raise ValueError(f"Wrong demonstration for {name}, task {tid}")
            rgb = episode.read(0, 1)["obs"]["rgb"][0]
            Image.fromarray(rgb).save(dest / f"{task.episode_id}.png", optimize=True)
    print(name, "training inputs exported", flush=True)


def render(name, root, dest, *, task_id=0, demo_id=0, stem=None, observe=None):
    import numpy as np
    from PIL import Image

    suite = colors.load(name, split="train")
    task = suite.get_demo_task(task_id, demo_id)
    stem = stem or name
    with suite.open_demo(task_id, demo_id, root=root) as episode:
        if episode.language != task.language:
            raise ValueError("Recording and task disagree")
        with tempfile.TemporaryDirectory(dir=dest) as temp:
            video = Path(temp) / "video.mp4"
            proc = None
            n = 0
            try:
                for chunk in episode.windows(50, wrist=True):
                    if observe is not None:
                        observe(chunk)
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
            video.replace(dest / (stem + ".mp4"))
            (Path(temp) / "cover.jpg").replace(dest / (stem + ".jpg"))
            print(stem, w, h, n, task.language, flush=True)
            return n


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--inputs-only", action="store_true")
    args = parser.parse_args()
    out = Path(__file__).resolve().parents[1] / "docs" / "demos"
    out.mkdir(exist_ok=True)
    for suite_name in colors.list_suites(category="benchmark"):
        export_inputs(suite_name, args.root, out / "inputs")
        if not args.inputs_only and suite_name != SUITE:
            render(suite_name, args.root, out)
