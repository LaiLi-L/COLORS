"""Build the five suite headings, difficulty graphics and linked demo cards."""

from pathlib import Path

from colors import describe
from colors.cubes import SUITE as CUBES
from colors.difficulty import suite_profile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "demos"
DESCRIPTIONS = {
    "colors_pairs": (
        "颜色与形状",
        "在同色异形、同形异色的干扰物中选出指定组合。",
    ),
    "colors_core": (
        "颜色、形状与方位",
        "根据深浅和形状选物，再移到指定位置。测试覆盖远、中、近三档明暗干扰。",
    ),
    "colors_order_language": (
        "动作顺序",
        "四个物体的落点固定，改变操作顺序，逐步核对执行过程。",
    ),
    "colors_length": (
        "序列长度",
        "从一至两步训练迁移到三至四步测试。视频展示两步训练示教。",
    ),
}
ENGLISH = {
    "colors_pairs": (
        "Color and shape",
        "Select an object by two attributes. One distractor shares its color and another shares its shape.",
    ),
    "colors_core": (
        "Color, shape and space",
        "Choose an object by shade and shape, then place it at the requested destination. The test varies the contrast between the target and a distractor across three levels.",
    ),
    "colors_order_language": (
        "Action order",
        "Move four objects to fixed destinations in the requested order. Different instructions lead to the same final arrangement.",
    ),
    "colors_length": (
        "Sequence length",
        "Train on one or two actions and evaluate on sequences of three or four. This demonstration shows a two-step training task.",
    ),
}
PALETTE = ["#177449", "#58701b", "#945609", "#a63325", "#510d19"]
LABELS = ["Color", "Shape", "Space", "Op.", "Seq.", "Count"]


def graphics(name):
    if name == CUBES:
        return "easy.svg", "cube-axes.svg"
    return f"demos/{name}-tag.svg", f"demos/{name}-axes.svg"


def heading(name):
    profile = suite_profile(name)
    levels = profile["axes"]
    label = profile["label"]
    # The short badge spans two 46 px axis tiles and their 6 px gutter.
    width = 132 if label == "moderate" else 98
    tag = f"{profile['value']} {label}"
    color = {
        "easy": "#167345",
        "moderate": PALETTE[1],
        "hard": PALETTE[2],
        "extra": PALETTE[4],
    }[label]
    tag_file, axes_file = graphics(name)
    badge = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="30" viewBox="0 0 {width} 30" role="img" aria-label="{tag}">
  <rect width="{width}" height="30" rx="5" fill="{color}"/>
  <text x="{width // 2}" y="20" fill="#fff" text-anchor="middle" font-family="Arial, Helvetica, sans-serif" font-weight="600" font-size="16">{tag}</text>
</svg>
'''
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 306 48" width="306" height="48" font-family="Arial, Helvetica, sans-serif" text-anchor="middle" fill="#fff">'
    ]
    for i, (axis, v) in enumerate(zip(LABELS, levels, strict=True)):
        fill = PALETTE[int(float(v) + 0.5) - 1]
        svg.append(
            f'<g transform="translate({i * 52} 0)"><rect fill="{fill}" width="46" height="46" y="1" rx="5"/><text x="23" y="16" font-size="11">{axis}</text><text x="23" y="36" font-size="17" font-weight="700">{v}</text></g>'
        )
    axes = "\n".join(svg + ["</svg>", ""])
    alt = ", ".join(f"{k} {v}" for k, v in zip(LABELS, levels, strict=True))
    title = describe(name).title
    # Place the float after the name so narrow readers wrap the graphic as one unit.
    markdown = (
        f'## {title} <img align="middle" src="docs/{tag_file}" width="{width}" height="30" alt="{tag}"> '
        f'<a href="protocols/generator-0.3.md#套件级评分"><img align="right" '
        f'src="docs/{axes_file}" width="306" height="48" alt="{alt}"></a><br clear="right">'
    )
    return markdown, {tag_file: badge, axes_file: axes}


def card(name, *, english=False):
    headline, files = heading(name)
    for filename, source in files.items():
        (ROOT / "docs" / filename).write_text(source, encoding="utf8", newline="\n")
    n = suite_profile(name)["count"]
    print(name, n, describe(name).title)
    if name == CUBES:
        return headline
    subtitle, desc = DESCRIPTIONS[name]
    base = "docs/demos/" + name
    if english:
        subtitle, desc = ENGLISH[name]
        return f"""{headline}

**{subtitle}**　`{name}`　·　{n} held-out episodes

{desc}

[![{subtitle} demonstration from the table and wrist cameras]({base}.jpg)]({base}.mp4)

[▶ Watch demonstration]({base}.mp4)　·　[Difficulty](protocols/generator-0.3.md#套件级评分)"""
    return f"""{headline}

**{subtitle}**　`{name}`　·　{n} 个测试回合

{desc}

[![{subtitle}双相机示教]({base}.jpg)]({base}.mp4)

[▶ 播放示教]({base}.mp4)　·　[六轴评分](protocols/generator-0.3.md#套件级评分)"""


def update_readme(p, *, english):
    text = p.read_text(encoding="utf8")
    for section, names in (("cubes-heading", (CUBES,)), ("suite-cards", DESCRIPTIONS)):
        start, end = f"<!-- {section} -->", f"<!-- /{section} -->"
        if text.count(start) != 1 or text.count(end) != 1:
            raise ValueError(f"Missing or duplicate README markers for {section}")
        i = text.index(start) + len(start)
        text = (
            text[:i]
            + "\n\n"
            + "\n\n".join(card(name, english=english) for name in names)
            + "\n\n"
            + text[text.index(end, i) :]
        )
    p.write_text(text, encoding="utf8", newline="\n")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    update_readme(ROOT / "README.md", english=True)
    update_readme(ROOT / "README.zh-CN.md", english=False)
