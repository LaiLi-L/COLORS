"""Build the public catalog and standalone Studio Web.

Run python -m scripts.build_site, then python -m scripts.test_home --capture-studio
to refresh the browser preview after changes to Studio Web.
"""

from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from colors import describe, list_suites, load, task_reference
from colors.cube_data import DATA_VERSION
from colors.cubes import SUITE
from colors.difficulty import suite_profile
from colors.fetch import MATCHED_TAG, REPO, TAG, fetch_demos
from colors.matched import NAME as MATCHED
from colors.station import canonical
from colors.props import assets, kit, FORMATS
from colors.workbench import document, library_json
from scripts.build_pages import STUDIO_RELEASE, STUDIO_WEB, validate_studio
from scripts.suite_cards import graphics


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
AIMS = {
    MATCHED: "同一初态下只改颜色、形状或目标位置，再固定指令、轮换物体位置。哪种变化让机器人失手？",
    SUITE: "同一张桌面，依次询问三种颜色。交换方块的位置后，机器人还能抓住指定的那一个吗？",
    "colors_pairs": "训练时分别见过这种颜色和这种形状。把它们组合成新物体，机器人能认出来吗？",
    "colors_core": "颜色、形状、空间关系两两见过，三者组合留出。逐级缩小目标与干扰物的明暗差异。",
    "colors_order_language": "最终摆放完全相同，只改变四个动作的顺序。另测先提到的物体与先操作的物体不同的指令。",
    "colors_length": "从一步和两步任务迁移到三步与四步，分别统计各长度的首抓、过程和严格成功率。",
    "colors_questions": "同一初态分别要求移动四个物体，检查机器人是否随指令改变选择。",
    "colors_compass": "固定物体和场景，只改变放置方向。检查十种空间目标。",
    "colors_twins": "选中较深的红色方块，移动后把圆柱叠到刚才选中的方块上。",
}

QUESTIONS = {
    MATCHED: "Change one cue at a time on the same table. Then keep the instruction and move the objects. Which change affects the outcome?",
    SUITE: "Keep the scene fixed and ask for each cube in turn. Then swap two colors and repeat the same instruction.",
    "colors_pairs": "The robot has seen the color and the shape separately. Can it select an object that combines them for the first time?",
    "colors_core": "Hold out a combination of color, shape and destination. Test it at three levels of visual contrast with a similar object nearby.",
    "colors_order_language": "Keep the final arrangement fixed and change the order of four actions. Does the robot follow the requested sequence?",
    "colors_length": "Train on one or two actions. Test whether the robot can complete instructions with three or four actions.",
    "colors_questions": "Give four different instructions for one scene. Check whether the robot reaches for the requested object each time.",
    "colors_compass": "Move the same object to ten different destinations. Only the spatial instruction changes.",
    "colors_twins": "Move the darker red cube, then stack a cylinder on the cube that just moved. Does the robot keep track of it?",
}


def export_catalog(path, catalog):
    js = "const PORTAL = " + canonical(catalog) + ";\n"
    path.write_text(js, encoding="utf8", newline="\n")


def training_files(spec):
    """Publish the same file boundaries and digests as the CLI, independent of local caches."""
    if not spec.demonstrations:
        return []
    with TemporaryDirectory() as empty:
        rows = fetch_demos(spec.name, None, root=empty, dry_run=True)["files"]
    n = spec.splits["train"]
    files = []
    for first, row in zip(range(0, n, spec.shard_size), rows, strict=True):
        stop = min(first + spec.shard_size, n)
        files.append(
            dict(
                file=row["file"],
                tag=MATCHED_TAG if spec.name == MATCHED else TAG,
                bytes=row["bytes"],
                sha256=row["sha256"],
                first=first,
                last=stop - 1,
                episodes=(stop - first) * spec.demos_per_task,
            )
        )
    if sum(f["episodes"] for f in files) != spec.demonstrations:
        raise ValueError(f"Unexpected training coverage for {spec.name}")
    return files


def prop_downloads(name, rows):
    files = {}
    for fmt in FORMATS:
        filename = f"downloads/props/{name}-{fmt}.zip"
        raw = kit(name, fmt, rows=rows)
        dest = DOCS / filename
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        files[fmt] = dict(file=filename, bytes=len(raw), sha256=sha256(raw).hexdigest())
    inventory = assets()["suites"][name]
    return dict(parts=inventory["parts"], markers=inventory["markers"], files=files)


def build():
    mark = DOCS.parent / "colors/mark.svg"
    if (
        not (DOCS / "mark.svg").is_file()
        or mark.read_bytes() != (DOCS / "mark.svg").read_bytes()
    ):
        copyfile(mark, DOCS / "mark.svg")
    bundle = document(web=True).encode("utf8")
    details = dict(sha256=sha256(bundle).hexdigest(), bytes=len(bundle))
    layout_rows = {s["name"]: s["sections"] for s in json.loads(library_json())}
    suites = []
    for name in sorted(
        list_suites(series="all"), key=lambda key: not describe(key).demonstrations
    ):
        spec = describe(name)
        cover = (
            "cubes/pick-ea0a6d635209339c/hold.jpg"
            if name == SUITE
            else f"suites/{name}.png"
        )
        if not (DOCS / cover).is_file():
            raise FileNotFoundError(cover)
        split = "test" if spec.demonstrations else "diagnostic"
        task = load(name, split=split)[0]
        preview = None
        if spec.demonstrations:
            tag, axes = graphics(name)
            preview = dict(
                difficulty=suite_profile(name),
                axes=axes,
                tag=tag,
                video=(None if name == SUITE else f"demos/{name}.mp4"),
            )
            for asset in ("axes", "tag", "video"):
                filename = preview[asset]
                if filename and not (DOCS / filename).is_file():
                    raise FileNotFoundError(filename)
        suites.append(
            dict(
                id=name,
                name=spec.title,
                preview=preview,
                image=cover,
                aim=AIMS[name],
                question=QUESTIONS[name],
                language=task.language,
                demo_language=load(name, split="train").get_demo_task(0, 0).language
                if spec.demonstrations
                else None,
                split=split,
                episode_id=task.episode_id,
                reference=task_reference(name, 0, split=split),
                demonstration=task_reference(name, 0, demo_id=0)
                if spec.demonstrations
                else None,
                splits=spec.splits,
                demonstrations=spec.demonstrations,
                files=training_files(spec),
                props=prop_downloads(name, layout_rows.get(name)),
                category=spec.category,
            )
        )
    tasks = load(SUITE)
    rows = [
        dict(
            id=i,
            slots=t.colors,
            target=t.target_color,
            language=t.language,
            demo_language=tasks.get_demo_task(i, 0).language,
            episode=t.episode_id,
            reference=task_reference(SUITE, i, split="test"),
            demonstration=task_reference(SUITE, i, demo_id=0),
        )
        for i, t in enumerate(tasks)
    ]
    catalog = dict(
        release=f"https://{REPO}",
        tag=MATCHED_TAG,
        studio=details,
        suites=suites,
        rows=rows,
        dataset=DATA_VERSION,
    )
    previews = DOCS / "cubes" / "inputs"
    previews.mkdir(exist_ok=True)
    for row in rows:
        output = previews / f"{row['id']:02}.png"
        if not output.is_file():
            raise FileNotFoundError(output)
    for entry in [*suites, *rows]:
        if demo := entry["demonstration"]:
            image = DOCS / "demos" / "inputs" / f"{demo['episode_id']}.png"
            if not image.is_file():
                raise FileNotFoundError(image)
    validate_studio((DOCS / STUDIO_RELEASE).read_bytes(), bundle, catalog)
    (DOCS / STUDIO_WEB).write_bytes(bundle)
    export_catalog(DOCS / "catalog.js", catalog)
    print(DOCS / "index.html", len(suites), "suites")


if __name__ == "__main__":
    build()
