"""Build the offline project page and Studio from the registered tasks."""

from hashlib import sha256
from pathlib import Path
from shutil import copyfile

from colors import describe, list_suites, load, task_reference
from colors.workbench import document
from colors.cube_data import DATA_VERSION
from colors.cubes import SUITE
from colors.difficulty import suite_profile
from colors.station import canonical
from scripts.suite_cards import graphics


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
AIMS = {
    SUITE: "同一张桌面，依次询问三种颜色。交换方块的位置后，机器人还能抓住指定的那一个吗？",
    "colors_pairs": "训练时分别见过这种颜色和这种形状。把它们组合成新物体，机器人能认出来吗？",
    "colors_core": "颜色、形状、空间关系两两见过，三者组合留出。逐级缩小目标与干扰物的明暗差异。",
    "colors_order_language": "最终摆放完全相同，只改变四个动作的顺序。另测先提到的物体与先操作的物体不同的指令。",
    "colors_length": "从一步和两步任务迁移到三步与四步，分别统计各长度的首抓、过程和严格成功率。",
    "colors_questions": "同一初态分别要求移动四个物体，检查机器人是否随指令改变选择。",
    "colors_compass": "固定物体和场景，只改变放置方向。检查十种空间目标。",
    "colors_twins": "选中较深的红色方块，移动后把圆柱叠到刚才选中的方块上。",
}


def export_catalog(path, catalog):
    js = "const PORTAL = " + canonical(catalog) + ";\n"
    path.write_text(js, encoding="utf8", newline="\n")


def build():
    copyfile(DOCS.parent / "colors/mark.svg", DOCS / "mark.svg")
    bundle = DOCS / "downloads" / "COLORS-Studio-0.3.0.html"
    bundle.write_text(document(), encoding="utf8", newline="\n")
    details = dict(
        sha256=sha256(bundle.read_bytes()).hexdigest(), bytes=bundle.stat().st_size
    )
    suites = []
    for name in list_suites():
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
                video=None if name == SUITE else f"demos/{name}.mp4",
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
                language=task.language,
                split=split,
                episode_id=task.episode_id,
                reference=task_reference(name, 0, split=split),
                demonstration=task_reference(name, 0, demo_id=0)
                if spec.demonstrations
                else None,
                splits=spec.splits,
                demonstrations=spec.demonstrations,
                category=spec.category,
            )
        )
    tasks = load(SUITE)
    rows = [
        dict(
            id=i,
            slots=t.colors,
            target=t.target_color,
            episode=t.episode_id,
            reference=task_reference(SUITE, i, split="test"),
            demonstration=task_reference(SUITE, i, demo_id=0),
        )
        for i, t in enumerate(tasks)
    ]
    catalog = dict(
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
    export_catalog(DOCS / "catalog.js", catalog)
    print(DOCS / "index.html", len(suites), "suites")


if __name__ == "__main__":
    build()
