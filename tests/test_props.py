"""Check the printable library against task geometry and the published kits."""

from base64 import b64decode
from collections import Counter
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
from zipfile import ZipFile

import pytest

from colors import props
from colors.catalog import list_suites
from colors.workbench import library_json
from scripts.build_pages import DOCS, _json
from scripts.build_props import check_stl


def rows(z, name):
    return list(csv.DictReader(StringIO(z.read(name).decode("utf-8-sig"))))


def test_printable_geometry():
    library = props.assets()["models"]
    specs = props.model_specs()
    assert (
        set(library)
        == set(specs)
        == {
            *(f"cube-{i}" for i in range(32, 49)),
            "cylinder",
            "cuboid",
            "triangular_prism",
            "sphere",
            "tray",
            "platform",
            "marker",
            "pad",
        }
    )
    assert specs["tray"]["size_mm"] == [140, 122, 61]
    assert specs["platform"]["size_mm"] == [90, 90, 27]
    assert specs["pad"]["size_mm"] == [92, 92, 26]
    for name, part in library.items():
        assert specs[name].items() <= part.items()
        raw = b64decode(part["stl"], validate=True)
        check_stl(raw, name, specs[name]["size_mm"])
        step = b64decode(part["step"], validate=True).decode("ascii")
        assert step.startswith("ISO-10303-21;")
        assert step.strip().endswith("END-ISO-10303-21;")
        assert "SI_UNIT(.MILLI.,.METRE.)" in step
        assert step.count("MANIFOLD_SOLID_BREP(") == 1
        assert ("FILE_NAME('" + name + ".step',") in step
    with pytest.raises(ValueError):
        check_stl(b64decode(library["tray"]["stl"])[:-1], "tray", [140, 122, 61])


def test_print_counts_and_finishes_match_the_registry():
    all_kits = props.assets()["suites"]
    assert set(all_kits) == set(list_suites(series="all"))
    assert set(json.loads(props.embedded(classic_only=True))["suites"]) == set(
        list_suites()
    )
    for name, qty in {
        "CUBES-COLORS": 8,
        "colors_core": 123,
        "colors_pairs": 33,
        "colors_length": 8,
        "colors_order_language": 8,
        "colors_questions": 33,
        "colors_compass": 7,
        "colors_twins": 6,
        "colors_matched": 27,
    }.items():
        suite = all_kits[name]
        assert suite == props.inventory(name)
        assert sum(p["qty"] for p in suite["parts"]) == qty
        assert len({p["id"] for p in suite["parts"]}) == len(suite["parts"])
    twins = all_kits["colors_twins"]
    assert len({tuple(p["rgb"]) for p in twins["parts"] if p["color"] == "red"}) == 2
    with pytest.raises(ValueError):
        props.kit("colors_core", "../step")
    with pytest.raises(ValueError):
        props.kit("unknown", "stl")


def test_site_kits_match_scenes_and_embedded_models():
    catalog = _json("catalog.js", "PORTAL")
    library = {s["name"]: s["sections"] for s in json.loads(library_json())}
    assert {s["id"] for s in catalog["suites"]} == set(library) | {"colors_matched"}
    for suite in catalog["suites"]:
        name = suite["id"]
        for fmt in props.FORMATS:
            entry = suite["props"]["files"][fmt]
            raw = (DOCS / entry["file"]).read_bytes()
            assert len(raw) == entry["bytes"]
            assert sha256(raw).hexdigest() == entry["sha256"]
            with (
                ZipFile(BytesIO(raw)) as z,
                ZipFile(
                    BytesIO(props.kit(name, fmt, rows=library.get(name)))
                ) as expected,
            ):
                assert z.testzip() is None
                assert z.namelist() == expected.namelist()
                assert all(z.read(k) == expected.read(k) for k in z.namelist())
                parts = rows(z, "parts.csv")
                counts = Counter({p["id"]: int(p["qty"]) for p in parts})
                assert set(z.namelist()) == {
                    "parts.csv",
                    "markers.csv",
                    "layouts.csv",
                    "README.txt",
                    *(p["file"] for p in parts),
                }
                starts = {}
                for r in rows(z, "layouts.csv"):
                    key = tuple(
                        r[f] for f in ("split", "task_id", "variant", "demo_id")
                    )
                    starts.setdefault(key, Counter())[r["part_id"]] += 1
                if name == "colors_matched":
                    assert Counter(k[0] for k in starts) == {
                        "train": 6000,
                        "val": 120,
                        "id": 1440,
                        "test": 1440,
                    }
                else:
                    assert len(starts) >= sum(
                        len(tasks) for tasks in library[name].values()
                    )
                assert all(scene <= counts for scene in starts.values())
                for p in parts:
                    assert p["file"] == f"models/{p['model']}.{fmt}"
                    assert z.read(p["file"]) == b64decode(
                        props.assets()["models"][p["model"]][fmt]
                    )
