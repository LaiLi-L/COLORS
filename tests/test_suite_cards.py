from pathlib import Path
import pytest
from colors import describe, list_suites
from colors.cubes import STORAGE_ID
from colors.difficulty import summarize, display, suite_profile
from scripts.suite_cards import DESCRIPTIONS, heading


def test_suite_names_and_fixed_interfaces():
    titles = {
        "CUBES-COLORS": "Cubes-Colors",
        "colors_pairs": "Primitives-Color&Shape",
        "colors_core": "Primitives-Color&Shape&Space",
        "colors_order_language": "Primitives-Order",
        "colors_length": "Primitives-Length",
    }
    root = Path(__file__).resolve().parents[1]
    readme = (root / "README.md").read_text(encoding="utf8")
    localized = (root / "README.zh-CN.md").read_text(encoding="utf8")
    guide = (root / "docs/benchmark-roadmap.md").read_text(encoding="utf8")
    assert tuple(titles) == list_suites(category="benchmark")
    for key, title in titles.items():
        assert describe(key).name == key and describe(key).title == title
        headline, graphics = heading(key)
        assert headline in readme and headline in localized
        for path, content in graphics.items():
            assert (root / "docs" / path).read_text(encoding="utf8") == content
        for doc in (readme, localized, guide):
            assert f"{title}<br>`{key}`" in doc
    assert suite_profile("CUBES-COLORS") == dict(
        count=60, axes=["1.6"] + ["1.0"] * 5, value="1.2", label="easy"
    )
    for alias in ("cubes-colors", STORAGE_ID):
        assert suite_profile(alias) == suite_profile("CUBES-COLORS")
    for key in list_suites(category="diagnostic"):
        with pytest.raises(ValueError, match="No registered difficulty"):
            suite_profile(key)


@pytest.mark.parametrize(
    "name, n, value",
    tuple(
        zip(DESCRIPTIONS, [60, 540, 36, 48], ["2.4", "2.8", "3.2", "3.0"], strict=True)
    ),
)
def test_card(name, n, value):
    count, levels, score = summarize(name)
    assert count == n and all(1 <= v <= 5 for v in levels)
    assert len(levels) == 6 and display(score) == value
    root = Path(__file__).resolve().parents[1]
    base = root / "docs" / "demos"
    assert value in (base / (name + "-tag.svg")).read_text(encoding="utf8")
    assert (base / (name + "-axes.svg")).read_text(encoding="utf8").count("<rect") == 6
    assert (base / (name + ".mp4")).stat().st_size > 10000
    assert name + ".mp4" in (root / "README.md").read_text(encoding="utf8")
