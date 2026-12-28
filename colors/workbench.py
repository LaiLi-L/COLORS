"""Offline suite browser, custom cube editor and bounded on-demand simulation."""

import base64
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from .benchmark import load
from .catalog import describe, list_suites
from .cubes import SUITE as CUBES
from .difficulty import suite_profile
from .evaluate import score, horizon
from .protocol import require
from .station import canonical, digest, HZ
from .task_config import VERSION, variants, load_task


def _objects(task):
    return [
        dict(
            id=o.name,
            color=o.color,
            shape=o.shape,
            rgb=[round(v * 255) for v in o.rgb],
            xy=[round(v * 1000, 3) for v in o.xy],
            size=round(getattr(o, "size", 0.04) * 1000),
        )
        for o in sorted(task.objects, key=lambda obj: obj.xy)
    ]


def _entry(name, split, i, t):
    options = variants(name, split, t)
    primary = t.target_color if name == CUBES else "main"
    row = dict(
        task_id=i,
        objects=_objects(t),
        steps=len(t.steps),
        family=t.family,
        level=getattr(t, "level", None),
        variant=primary,
        variants={
            key: dict(
                episode_id=v.episode_id,
                language=v.language,
                **(dict(objects=_objects(v), family=v.family) if key == "swap" else {}),
            )
            for key, v in options.items()
        },
    )
    if name == CUBES:
        row["draft"] = dict(
            version=VERSION,
            kind="cubes",
            colors=list(t.colors),
            target=t.target_color,
            seed=t.seed,
            positions_mm=[[round(1000 * x), round(1000 * y)] for x, y in t.positions],
            sizes_mm=[round(1000 * s) for s in t.sizes],
            jitter_mm=round(t.jitter * 1000),
        )
    if split == "train":
        from .demonstrations import demonstration_tasks

        row["demos"] = [
            dict(
                episode_id=d.episode_id,
                language=d.language,
                objects=_objects(d),
                **(dict(seed=d.seed, target=d.target_color) if name == CUBES else {}),
            )
            for d in demonstration_tasks(name, i)
        ]
    return row


@lru_cache(maxsize=1)
def library_json():
    library = []
    for name in list_suites():
        spec = describe(name)
        sections = {}
        for split in spec.splits:
            sections[split] = [
                _entry(name, split, i, t) for i, t in enumerate(load(name, split=split))
            ]
        difficulty = suite_profile(name) if spec.category == "benchmark" else None
        library.append(dict(spec.record(), sections=sections, difficulty=difficulty))
    return canonical(library).replace("<", r"\u003c")


def mark_uri():
    """Embed the same transparent vector in offline exports and local views."""
    svg = Path(__file__).with_name("mark.svg").read_text(encoding="utf8")
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode("ascii")


def document(token=None, *, physics=False, recordings=False):
    where = Path(__file__).parent

    def asset(suffix):
        return (where / ("workbench." + suffix)).read_text(encoding="utf8")

    settings = canonical(
        dict(token=token, version=VERSION, physics=physics, recordings=recordings)
    ).replace("<", r"\u003c")
    return (
        asset("html")
        .replace("__MARK__", mark_uri())
        .replace("__CSS__", asset("css"))
        .replace("__JS__", asset("js"))
        .replace("__SETTINGS__", settings)
        .replace("__CATALOG__", library_json())
    )


def export(path):
    path = Path(path)
    require(
        path.suffix.lower() == ".html", "Choose an HTML file for the offline Studio"
    )
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("x", encoding="utf8", newline="\n") as f:
        f.write(document())
    return path.resolve()


def _encode(frame):
    from PIL import Image

    buf = BytesIO()
    Image.fromarray(frame).save(buf, format="JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def recorded(config):
    """Load the verified pre-action cameras of a local training shard. Never fetch."""
    require(
        isinstance(config, dict) and config.get("kind") == "demonstration",
        "Select a training demonstration",
    )
    task = load_task(config)
    name = config["suite"]
    tid, di = config["task_id"], config["demo_id"]
    n = horizon(task)
    frames, wrist, gripper = [], [], []
    try:
        suite = load(name, split="train")
        with suite.open_demo(tid, di) as episode:
            require(
                episode.language == task.language and len(episode) == n,
                "Unexpected training demonstration",
            )
            # The release stores images in 50-frame blocks. Decode one block at a time.
            for chunk in episode.windows(50, wrist=True):
                gripper.extend(chunk["actions"][::5, 6].tolist())
                for key, dest in (("rgb", frames), ("wrist_rgb", wrist)):
                    dest.extend(_encode(a) for a in chunk["obs"][key][::5])
                    if "terminal" in chunk:
                        dest.append(_encode(chunk["terminal"][key]))
    except FileNotFoundError as exc:
        raise ValueError(
            f"未找到示教。请在本机运行 colors-bench fetch --suite {name} --task-id {tid}"
        ) from exc
    except ModuleNotFoundError as exc:
        raise ValueError("请安装 colors-bench 的 data 或 sim 依赖后重试。") from exc

    return dict(
        episode_id=task.episode_id,
        language=task.language,
        task_digest=digest(task.record()),
        objects=_objects(task),
        frames=frames,
        wrist=wrist,
        gripper=gripper,
        fps=HZ // 5,
        control_hz=HZ,
        actions=n,
        verdict=None,
    )


def simulate(config, play):
    """Return a 4 Hz view of the exact 20 Hz rollout, with no media cache on disk."""
    task = load_task(config)
    n = horizon(task)
    frames = []
    views = []
    with task.make_env() as world:
        frames.append(world.state())
        views.append(_encode(world.render()))
        if play:
            for i, a in enumerate(world.actions(), 1):
                require(i <= n, "Scripted control exceeded the task horizon")
                world.step(a)
                frames.append(world.state())
                if i % 5 == 0 or i == n:
                    views.append(_encode(world.render()))
            require(len(frames) == n + 1, "Incomplete scripted trajectory")
    verdict = score(task, frames) if play else None
    return dict(
        episode_id=task.episode_id,
        language=task.language,
        task_digest=digest(task.record()),
        objects=_objects(task),
        frames=views,
        fps=HZ // 5,
        control_hz=HZ,
        actions=len(frames) - 1,
        verdict=verdict,
    )
