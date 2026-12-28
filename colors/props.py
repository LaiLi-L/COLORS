"""Physical inventory and portable prop kits. Dimensions use tabletop XYZ in mm."""

import base64
from collections import Counter
import csv
from functools import lru_cache
import io
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from . import station
from .cubes import BOX, PLATFORM, SUITE as CUBES, CHINESE
from .protocol import require
from .sequence import PADS, PAD_HALF

RESOURCE = Path(__file__).parent / "resources" / "props.json"
FORMATS = ("stl", "step")
EDGES = range(32, 49)


def mm(meters):
    return round(1000 * meters)


def color8(rgb):
    return tuple(round(v * 255) for v in rgb)


def code(rgb):
    return "#" + bytes(rgb).hex().upper()


def model_specs():
    """X to observer right, Y away from observer, Z up. Origin at base center."""
    specs = {}

    def add(key, name, zh, size):
        specs[key] = dict(name=name, zh=zh, size_mm=list(size))

    for side in EDGES:
        add(f"cube-{side}", "cube", "方块", [side] * 3)
    for key, name, zh in (
        ("cuboid", "rectangular block", "长方体"),
        ("triangular_prism", "triangular prism", "三棱柱"),
        ("cylinder", "24-sided cylinder", "24 面圆柱"),
        ("sphere", "sphere", "球体"),
    ):
        add(key, name, zh, [mm(x * 2) for x in station.HALF[key]])
    tray = [mm((x + station.WALL) * 2) for x in station.INNER] + [mm(station.RIM)]
    add("tray", "Tray", "托盘", tray)
    add(
        "platform",
        "Platform",
        "平台",
        [mm(station.PAD_HALF * 2)] * 2 + [mm(station.PAD_TOP)],
    )
    add("marker", "Center block", "中心标记块", [46, 46, 12])
    add(
        "pad",
        "Sequence pad",
        "顺序任务垫块",
        [mm(PAD_HALF * 2)] * 2 + [mm(next(iter(PADS.values()))[2])],
    )
    return specs


def fixture_layout(suite):
    if suite in ("colors_length", "colors_order_language"):
        return [("pad", p[:2]) for p in PADS.values()]
    if suite == CUBES:
        return [("tray", BOX), ("platform", PLATFORM)]
    return [
        ("tray", station.BIN),
        ("platform", station.PAD),
        ("marker", station.MARKER),
    ]


def part_key(color, rgb, model):
    return f"{color}-{code(rgb)[1:].lower()}-{model}"


def inventory(suite):
    from .benchmark import load
    from .catalog import describe

    specs = model_specs()
    needed = Counter()
    for split in describe(suite).splits:
        for task in load(suite, split=split):
            counts = Counter()
            for o in task.objects:
                model = (
                    f"cube-{mm(getattr(o, 'size', 0.04))}"
                    if o.shape == "cube"
                    else o.shape
                )
                counts[o.color, color8(o.rgb), model] += 1
            needed |= counts
    parts, fixtures, markers = [], [], []
    variants = Counter((h, m) for h, _, m in needed)
    for (hue, rgb, model), qty in sorted(needed.items()):
        spec = specs[model]
        suffix = " " + code(rgb) if variants[hue, model] > 1 else ""
        parts.append(
            dict(
                id=part_key(hue, rgb, model),
                model=model,
                color=hue,
                rgb=list(rgb),
                name=hue.title() + " " + spec["name"] + suffix,
                zh=CHINESE[hue] + "色" + spec["zh"] + suffix,
                size_mm=spec["size_mm"],
                qty=qty,
            )
        )
    shades = dict(
        tray=(0.61, 0.63, 0.66),
        platform=(0.44, 0.46, 0.51),
        marker=(0.38, 0.41, 0.45),
        pad=(0.43, 0.47, 0.51),
    )
    layout = fixture_layout(suite)
    for key, qty in Counter(k for k, _ in layout).items():
        fixtures.append(
            dict(
                id=key,
                model=key,
                color="gray",
                rgb=list(color8(shades[key])),
                qty=qty,
                **specs[key],
            )
        )
    for i, (model, xy) in enumerate(layout):
        spec = specs[model]
        suffix = f" {i + 1}" if model == "pad" else ""
        markers.append(
            dict(
                kind="fixture",
                name=spec["name"] + suffix,
                zh=spec["zh"] + suffix,
                xy_mm=list(map(mm, xy)),
                size_mm=spec["size_mm"],
            )
        )
    return dict(parts=parts + fixtures, fixtures=fixtures, markers=markers)


@lru_cache(maxsize=1)
def assets():
    return json.loads(RESOURCE.read_text(encoding="utf8"))


def embedded(*, classic_only=False):
    from .catalog import list_suites
    from .station import canonical

    payload = assets()
    if classic_only:
        payload = dict(
            payload,
            suites={k: payload["suites"][k] for k in list_suites(series="classic")},
        )
    return canonical(payload).replace("<", r"\u003c")


def _csv(header, rows):
    buf = io.StringIO(newline="")
    out = csv.writer(buf)
    out.writerow(header.split(","))
    out.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def _classic_starts(rows):
    for split, group in rows.items():
        for index, row in enumerate(group):
            scenes = [("base", "", row["objects"])]
            scenes.extend(
                (k, "", v["objects"])
                for k, v in row["variants"].items()
                if "objects" in v
            )
            scenes.extend(
                ("demo", i, d["objects"]) for i, d in enumerate(row.get("demos", []))
            )
            for variant, demo, objects in scenes:
                yield split, index, variant, demo, objects


def _matched_starts():
    """Use the same identifiers and order as the downloadable Studio kit."""
    from .matched import partition, studio_scenes, train_groups
    from .workbench import _objects

    for i, task in enumerate(partition("val")):
        yield "val", i, "base", "", _objects(task)
    for scene in studio_scenes():
        for layout in ("tasks", "swaps"):
            for task in scene[layout]:
                yield task.group, task.episode_id, "base", "", _objects(task)
    for i, group in enumerate(train_groups()):
        for j, task in enumerate(group):
            yield "train", i, "demo", j, _objects(task)


def _layouts(starts, lookup):
    for split, index, variant, demo, objects in starts:
        for o in objects:
            model = f"cube-{o['size']}" if o["shape"] == "cube" else o["shape"]
            key = part_key(o["color"], o["rgb"], model)
            require(key in lookup, "Unlisted physical prop")
            yield (split, index, variant, demo, o["id"], key, *o["xy"])


def kit(suite, fmt, *, rows=None):
    """One model per distinct geometry, with fixed-finish inventory and centers."""
    require(fmt in FORMATS, "Choose stl or step")
    source = assets()
    require(suite in source["suites"], "Unknown prop suite")
    section = source["suites"][suite]
    parts = section["parts"]
    files = {}
    for model in sorted({p["model"] for p in parts}):
        files[f"models/{model}.{fmt}"] = base64.b64decode(
            source["models"][model][fmt], validate=True
        )
    files["parts.csv"] = _csv(
        "id,name,zh,color,qty,x_mm,y_mm,z_mm,model,file,rgb_hex",
        (
            (
                p["id"],
                p["name"],
                p["zh"],
                p["color"],
                p["qty"],
                *p["size_mm"],
                p["model"],
                f"models/{p['model']}.{fmt}",
                code(p["rgb"]),
            )
            for p in parts
        ),
    )
    files["markers.csv"] = _csv(
        "kind,name,zh,x_mm,y_mm,size_x_mm,size_y_mm,size_z_mm",
        (
            (p["kind"], p["name"], p["zh"], *p["xy_mm"], *p["size_mm"])
            for p in section["markers"]
        ),
    )
    placement = ""
    matched = suite == "colors_matched"
    if rows is not None or matched:
        starts = _matched_starts() if matched else _classic_starts(rows)
        files["layouts.csv"] = _csv(
            "split,task_id,variant,demo_id,object_id,part_id,x_mm,y_mm",
            _layouts(starts, {p["id"] for p in parts}),
        )
        placement = "layouts.csv maps each movable object to a part and a starting center. IDs start at 0.\n"
    if matched:
        placement += "ID and test rows use episode IDs. Train and validation rows use numeric task IDs.\n"
    guide = [
        "COLORS Benchmark / " + suite + " / " + fmt.upper(),
        "Dimensions in mm. Import STL at 1 unit = 1 mm. STEP stores solid geometry in mm.",
        "Use parts.csv for quantities and finishes. Identical geometry shares one model.",
        "Each quantity is the maximum needed at once for a fixed color, shade and shape.",
        "Simulator RGB values identify finishes. Calibrate the physical colors under your camera.",
        "The simulator assigns 55 g per movable object. Weigh each finished part separately.",
        "Place the origin at tabletop center. X points right, Y away from the observer, Z up.",
        "markers.csv lists fixed fixture centers. Orient parts as modeled, with the base at Z = 0.",
        placement.strip(),
    ]
    if "models/tray." + fmt in files:
        guide.append(
            "Tray opening 128 x 110 mm. Floor and walls 6 mm thick. Wall RGB #59636E."
        )
    guide.extend(
        [
            "",
            "长度单位为毫米。导入 STL 时按毫米解释，STEP 含实体和单位。",
            "按 parts.csv 中的颜色、明度与数量备料，同一模型可重复打印。桌面中心为原点，X 向右、Y 朝远方、Z 向上。",
            "固定设施中心见 markers.csv。模拟器可动物件质量为 55 克。打印后请实测质量、尺寸和表面摩擦。",
        ]
    )
    files["README.txt"] = ("\n".join(guide) + "\n").encode("utf8")
    stream = io.BytesIO()
    with ZipFile(stream, "w") as z:
        for path, data in files.items():
            info = ZipInfo(path, (2024, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    return stream.getvalue()
