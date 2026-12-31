"""Studio library, matched comparison viewer and editable cube scenes."""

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
        # Equal-looking rounded coordinates alone do not establish a match.
        scene=digest(t.record()["objects"]),
        level=getattr(t, "level", None),
        variant=primary,
        variants={
            key: dict(
                episode_id=v.episode_id,
                language=v.language,
                plan=v.steps,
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
                plan=d.steps,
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


@lru_cache(maxsize=2)
def comparisons_json(*, classic_only=False):
    """Store each physical start once, then bind its eight registered prompts.

    The plans here only annotate the human-facing schematic. Simulation and
    exports accept the short registered references, never these annotations.
    """
    from .sequence import PADS
    from .station import RELATIONS, destination

    goals = {r: destination(r) for r in RELATIONS}
    goals.update({"pad" + k: pos for k, pos in PADS.items()})
    markers = {
        k: [round(1000 * x, 3), round(1000 * y, 3)] for k, (x, y, _) in goals.items()
    }
    if classic_only:
        # Classic pairs come from the task library. No newer roster is read.
        return canonical(dict(scenes=[], goals=markers))

    from .matched import (
        BITS,
        CELLS,
        NAME,
        REPEATS,
        TITLE,
        partition,
        studio_scenes,
        task_reference,
    )

    def layout(tasks):
        require(
            all(t.objects == tasks[0].objects for t in tasks),
            "A comparison contains different starts",
        )
        return dict(
            objects=_objects(tasks[0]),
            prompts=[
                dict(
                    ref=task_reference(t),
                    split=t.group,
                    language=t.language,
                    cell=t.cell,
                    plan=t.steps,
                )
                for t in tasks
            ],
        )

    entries = []
    for scene in studio_scenes():
        a, b = scene["tasks"], scene["swaps"]
        require(
            len(a) == len(b) == 8
            and all(x.language == y.language for x, y in zip(a, b, strict=True)),
            "Unpaired comparison",
        )
        entries.append(
            dict(
                family=scene["family"],
                regime=scene["regime"],
                layouts=[layout(a), layout(b)],
            )
        )
    # Studio indexes the same evaluation layouts by split in Task library
    # and by intervention in Compare. Keep the Python task IDs in both views.
    for split in ("id", "test"):
        ordered = [
            prompt["ref"]["episode_id"]
            for entry in entries
            for item in entry["layouts"]
            for prompt in item["prompts"]
            if prompt["split"] == split
        ]
        require(
            ordered == [t.episode_id for t in partition(split)],
            "Comparison order differs from the task registry",
        )
    catalog = dict(
        name=NAME,
        title=TITLE,
        difficulty=suite_profile(NAME),
        training=[len(CELLS), REPEATS],
        bits=BITS,
        scenes=entries,
        validation=[
            dict(
                episode_id=t.episode_id,
                objects=_objects(t),
                language=t.language,
                cell=t.cell,
                plan=t.steps,
            )
            for t in partition("val")
        ],
        goals=markers,
    )
    return canonical(catalog).replace("<", r"\u003c")


@lru_cache(maxsize=1)
def training_json():
    """Shared scene coordinates and prompt references, without images or actions.

    A layout occurs once for its four or eight prompts. An object descriptor
    is shared between layouts. Every demo ID is local to its training task,
    so the viewer follows the recorded pair instead of guessing the same ID.
    """
    from .matched import NAME, REPEATS, train_groups

    groups = train_groups()
    prompts = []
    scenes = {}
    styles = []
    index = {}

    def layout(task):
        slots = []
        for item in _objects(task):
            x, y = item.pop("xy")
            key = canonical(item)
            if key not in index:
                index[key] = len(styles)
                styles.append(item)
            slots.append([index[key], x, y])
        return dict(family=task.family, slots=slots, demos=[])

    starts = {}
    for tid, group in enumerate(groups):
        prompts.append(dict(language=group[0].language, cell=group[0].cell))
        for did, task in enumerate(group):
            require(
                task.language == group[0].language
                and task.cell == group[0].cell
                and task.episode_id.startswith(task.family)
                and task.objects == starts.setdefault(task.family, task.objects),
                "Inconsistent training task or scene",
            )
            if task.family not in scenes:
                scenes[task.family] = layout(task)
            suffix = task.episode_id.removeprefix(task.family)
            scenes[task.family]["demos"].append([tid, did, suffix])
    require(
        all(len(scene["demos"]) in (4, 8) for scene in scenes.values()),
        "Missing co-located training prompts",
    )
    catalog = dict(
        name=NAME,
        repeats=REPEATS,
        prompts=prompts,
        styles=styles,
        scenes=list(scenes.values()),
    )
    return canonical(catalog).replace("<", r"\u003c")


def mark_uri():
    """Embed the same transparent vector in offline exports and local views."""
    svg = Path(__file__).with_name("mark.svg").read_text(encoding="utf8")
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode("ascii")


def document(
    token=None, *, physics=False, recordings=False, classic_only=False, web=False
):
    """Render standalone Studio, optionally restricted to the classic registry."""
    from .props import embedded
    from .scene_editor import browser_rules

    where = Path(__file__).parent

    def asset(suffix):
        return (where / ("workbench." + suffix)).read_text(encoding="utf8")

    settings = canonical(
        dict(token=token, version=VERSION, physics=physics, recordings=recordings)
    ).replace("<", r"\u003c")
    font = (where / "fonts" / "geist-latin.woff2").read_bytes()
    license_text = (where / "fonts" / "OFL.txt").read_text(encoding="utf8")
    css = asset("css")
    extension = ""
    if not classic_only:
        css += (where / "workbench_series.css").read_text(encoding="utf8")
        extension = (where / "workbench_series.js").read_text(encoding="utf8")
    return (
        asset("html")
        .replace(
            "__TITLE__", "COLORS Studio Web" if web or classic_only else "COLORS Studio"
        )
        .replace("__MARK__", mark_uri())
        .replace("__CSS__", css)
        .replace(
            "__PAIRS__", (where / "workbench_compare.js").read_text(encoding="utf8")
        )
        .replace("__SCENE__", (where / "workbench_scene.js").read_text(encoding="utf8"))
        .replace("__JS__", asset("js").replace("__SERIES__", extension))
        .replace("__TASKS__", (where / "workbench_tasks.js").read_text(encoding="utf8"))
        .replace(
            "__PROP_JS__",
            (where / "workbench_sheet.js").read_text(encoding="utf8")
            + "\n"
            + (where / "workbench_props.js").read_text(encoding="utf8"),
        )
        .replace("__PROPS__", embedded(classic_only=classic_only))
        .replace("__SCENE_RULES__", canonical(browser_rules()).replace("<", r"\u003c"))
        .replace(
            "__SCENE_EDITOR__",
            (where / "workbench_editor.js").read_text(encoding="utf8"),
        )
        .replace("__SETTINGS__", settings)
        .replace("__CATALOG__", library_json())
        .replace("__COMPARISONS__", comparisons_json(classic_only=classic_only))
        .replace("__TRAINING__", "null" if classic_only else training_json())
        .replace("__FONT__", base64.b64encode(font).decode("ascii"))
        .replace("__OFL__", license_text.replace("<", "&lt;"))
    )


def export(path, *, classic_only=False):
    path = Path(path)
    require(
        path.suffix.lower() == ".html", "Choose an HTML file for the offline Studio"
    )
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("x", encoding="utf8", newline="\n") as f:
        f.write(document(classic_only=classic_only))
    return path.resolve()


def _encode(frame):
    from PIL import Image

    buf = BytesIO()
    Image.fromarray(frame).save(buf, format="JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


class MissingRecording(ValueError):
    """The local demonstration file or its verification index is missing."""


def _transport(commands, openings, stride):
    """Control i follows state i. The terminal state has no outgoing command."""
    from math import isfinite

    n = len(commands)
    require(
        len(openings) == n + 1
        and all(isfinite(mm) for mm in openings)
        and all(isfinite(v) and -1 <= v <= 1 for v in commands)
        and stride > 0
        and n % stride == 0,
        "Incomplete control or gripper state clock",
    )
    changes = []
    last_direction = None
    for i, value in enumerate(commands):
        if not value:
            continue
        closing = value > 0
        if last_direction is not None and closing != last_direction:
            changes.append(i)
        last_direction = closing
    return dict(
        frame_steps=list(range(0, n + 1, stride)),
        # Retain the original per-image field for older Studio clients.
        gripper=commands[::stride],
        gripper_commands=commands,
        opening_mm=openings,
        command_steps=changes,
    )


def _read_controls(sample, commands, openings):
    # Match World.state(): the Panda's two finger coordinates have opposite signs.
    commands.extend(sample["actions"][:, 6].tolist())
    q = sample["obs"]["proprio"]
    openings.extend(((q[:, 7] - q[:, 8]) * 1000).tolist())
    if "terminal" in sample:
        end = sample["terminal"]["proprio"]
        openings.append(float(end[7] - end[8]) * 1000)


def recorded(config):
    """Load the verified pre-action cameras of a local training shard. Never fetch."""
    from .matched import NAME

    require(
        isinstance(config, dict) and config.get("kind") == "demonstration",
        "Select a training demonstration",
    )
    task = load_task(config)
    name = config["suite"]
    tid, di = config["task_id"], config["demo_id"]
    n = horizon(task)
    frames, wrist, commands, openings = [], [], [], []
    streams = (("rgb", frames), ("wrist_rgb", wrist))
    try:
        if name == NAME:
            from .training import load_training

            suite = load_training(name)
        else:
            suite = load(name, split="train")
        with suite.open_demo(tid, di) as episode:
            require(
                episode.language == task.language and len(episode) == n,
                "Unexpected training demonstration",
            )
            dense = name != NAME or episode.dense
            stride = 5 if dense else HZ
            fps = HZ // stride
            if not dense:
                # Read the actual camera ticks, including the terminal frame.
                # Dense reads would resimulate the intermediate camera views.
                sample = episode.decisions(wrist=True)
                require(
                    sample["actions"].shape == (n // HZ, HZ, 7)
                    and list(sample["time"]) == list(range(n // HZ)),
                    "Unexpected training decision clock",
                )
                # trajectory() reads every robot state without synthesizing RGB.
                _read_controls(episode.trajectory(), commands, openings)
                for key, dest in streams:
                    dest.extend(_encode(a) for a in sample["obs"][key])
                    dest.append(_encode(sample["terminal"][key]))
            else:
                # Preview every fifth real image. Keep decoding bounded.
                for chunk in episode.windows(50, wrist=True):
                    _read_controls(chunk, commands, openings)
                    for key, dest in streams:
                        dest.extend(_encode(a) for a in chunk["obs"][key][::stride])
                        if "terminal" in chunk:
                            dest.append(_encode(chunk["terminal"][key]))
    except FileNotFoundError as exc:
        if name == NAME:
            raise MissingRecording(
                f"Run colors-bench fetch --suite Primitives-Contrasts --task-id {tid} "
                "or set COLORS_TRAINING_DATA to your training data root."
            ) from exc
        raise MissingRecording(
            f"Run colors-bench fetch --suite {name} --task-id {tid} in the Studio working directory."
        ) from exc
    except ModuleNotFoundError as exc:
        raise ValueError("请安装 colors-bench 的 data 或 sim 依赖后重试。") from exc

    require(
        len(frames) == len(wrist) == n // stride + 1 and len(commands) == n,
        "Incomplete camera recording",
    )
    return dict(
        episode_id=task.episode_id,
        language=task.language,
        task_digest=digest(task.record()),
        objects=_objects(task),
        frames=frames,
        wrist=wrist,
        source="recording",
        **_transport(commands, openings, stride),
        camera_hz=HZ if dense else 1,
        fps=fps,
        control_hz=HZ,
        actions=n,
        verdict=None,
    )


def simulate(config, play):
    """Run the expert at 20 Hz and keep the preview in memory."""
    from .matched import MatchedTask
    from .openpi import WRIST

    task = load_task(config)
    stride = 1 if isinstance(task, MatchedTask) else 5
    n = horizon(task)
    frames = []
    views, wrist, commands = [], [], []
    with task.make_env() as world:
        frames.append(world.state())
        views.append(_encode(world.render()))
        wrist.append(_encode(world.render(WRIST)))
        if play:
            for i, a in enumerate(world.actions(), 1):
                require(i <= n, "Scripted control exceeded the task horizon")
                commands.append(float(a[6]))
                world.step(a)
                frames.append(world.state())
                if i % stride == 0 or i == n:
                    views.append(_encode(world.render()))
                    wrist.append(_encode(world.render(WRIST)))
            require(len(frames) == n + 1, "Incomplete scripted trajectory")
    verdict = score(task, frames) if play else None
    return dict(
        episode_id=task.episode_id,
        language=task.language,
        task_digest=digest(task.record()),
        objects=_objects(task),
        frames=views,
        wrist=wrist,
        source="simulation",
        **_transport(commands, [f["width"] * 1000 for f in frames], stride),
        fps=HZ // stride,
        control_hz=HZ,
        actions=len(frames) - 1,
        verdict=verdict,
    )
