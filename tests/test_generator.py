from dataclasses import replace
from pathlib import Path
import json
import pytest
from colors import sample
from colors.difficulty import CUBE_COLORS, coefficient, manipulated_objects, score
from colors.author import compose, load_program, write_program
from colors.generator import (
    Request,
    batch,
    check,
    domain,
    generate,
    freeze,
    ORDINAL,
    SEQUENCE,
    BOUNDARY_DEG,
)
from colors.program import local_sector
from colors.station import MARKER
from colors.recipes import read_yaml
from colors.cli import main

RECIPE = Path(__file__).parents[1] / "recipes/my_first_stack.yaml"


def test_all_ordinal_cells_instantiate():
    request = Request(seed=38)
    cells = domain(request)
    assert len(cells) == 475
    for point in cells:
        cell = point[0]
        prog = generate(request, 0, _domain=(point,))
        task = prog.task
        assert task.group == "diagnostic"
        assert [prog.axes[k] for k in ORDINAL] == list(cell)
        assert len(task.steps) == SEQUENCE[cell[-1]][0]
        assert 5 <= prog.total <= 25
        assert (len(task.before) == 0) == (cell[-1] in (1, 2))
        assert task.target == prog.target
        for name, goal, ref in task.steps:
            assert local_sector(task.item(name).xy, MARKER) != goal
        if cell[1] > 1:
            assert prog.source_margin_deg == pytest.approx(
                BOUNDARY_DEG[cell[1]], abs=0.002
            )
            a, b = task.item(prog.twin), task.item(prog.target)
            assert (a.color, a.shape, a.rgb) == (b.color, b.shape, b.rgb)
            assert task.node("base").selector.source_relation is not None
            with pytest.raises(ValueError, match="exactly two"):
                replace(task.node("base").selector, source_relation=None).resolve(
                    task.objects
                )


def test_constraints_and_reproducibility():
    req = Request(
        seed=381,
        color=(0.55, 0.735),
        shape="3..5",
        space=4,
        sequence="3..5",
        total=(17.4, 18),
        goal="inside",
        hue="blue",
    )
    group = batch(req, 55)
    assert batch(req, 55) == group
    assert group[0] == generate(req)
    assert len({s.task.family for s in group}) == 55
    for s in group:
        assert 17.4 <= s.total <= 18 and 0.55 <= s.axes["color"] <= 0.735
        assert s.task.steps[0][1] == "inside"
        assert s.task.item(s.task.target).color == "blue"
        assert s.axes["shape"] >= 3 and s.axes["space"] == 4
    assert sample(total=25).total == 25
    assert sample(total=5).total == 5
    assert all(s.total == 14.25 for s in batch(Request(total=14.25), 50))


def test_isolated_color_intervention():
    opts = dict(
        seed=917, shape=3, space=4, operation=2, sequence=3, hue="purple", goal="right"
    )
    a, b, c = [sample(**opts, color=v) for v in (0, 0.5, 1)]
    assert a.task.family == b.task.family == c.task.family
    assert a.mix > b.mix > c.mix
    assert a.task.language == b.task.language == c.task.language
    assert a.task.steps == b.task.steps == c.task.steps
    for x, y in zip(a.task.objects, c.task.objects):
        assert x == replace(y, rgb=x.rgb)
        assert (x.rgb != y.rgb) == (x.name == a.foil)


@pytest.mark.parametrize(
    "opts",
    [
        dict(color="nan"),
        dict(shape=3.0),
        dict(space="5..2"),
        dict(sequence=True),
        dict(seed=-2),
        dict(operation=0),
        dict(total=26),
        dict(total=5, operation=5),
        dict(operation=1, sequence=2),
        dict(operation=5, sequence=2),
        dict(operation=3, goal="right"),
        dict(hue="grey"),
        dict(color="0.7.."),
        dict(space=[1, 2, 3]),
        dict(goal="beneath"),
    ],
)
def test_reject_impossible_requests(opts):
    with pytest.raises(ValueError):
        sample(**opts)


def test_authoring_can_roundtrip_without_sim(tmp_path):
    t = load_program(RECIPE)
    assert t.order == ("base", "top", "store") and t.before == (("base", "top"),)
    assert t.node("top").goal.anchor == "base"
    path = write_program(t, tmp_path / "program.json")
    assert load_program(path) == t
    data = json.loads(path.read_text())
    data["target"] = "obj900"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Altered"):
        load_program(path)
    with pytest.raises(ValueError, match="already exists"):
        write_program(t, path)


def test_author_guards():
    for key, value in [
        ("order", "ALL"),
        ("unknown", True),
        ("seed", False),
        ("name", "../escape"),
        ("before", [["top", "base"]]),
    ]:
        with pytest.raises(ValueError):
            compose(dict(read_yaml(RECIPE), **{key: value}))
    for k, v in [
        ("mix", -1),
        ("shape", "pear"),
        ("xy", [0.0, 0.065]),
        ("xy", [float("inf"), 0.0]),
        ("xy", [0.218, 0.077]),
    ]:
        cfg = read_yaml(RECIPE)
        cfg["objects"][0][k] = v
        with pytest.raises(ValueError):
            compose(cfg)


def test_immutable_sample_and_cli(tmp_path):
    out = tmp_path / "batch"
    main(
        [
            "generate",
            "--out",
            str(out),
            "--shape",
            "3..4",
            "--count",
            "5",
            "--total",
            "16..19",
        ]
    )
    a = check(out)
    assert len(a) == 5
    main(["probe", str(out), "--check-only"])
    with pytest.raises(ValueError, match="Different"):
        freeze(Request(), 1, out)
    with (out / "manifest.jsonl").open("a") as f:
        f.write("{}\n")
    with pytest.raises(ValueError, match="manifest changed"):
        check(out)


def test_validation_grid_and_report():
    from colors.generator_validation import compile_grid, summarize, wilson

    assert compile_grid()["programs"] == 1425
    rows = [
        dict(
            axes=dict(color=c, shape=1, space=1, operation=3, sequence=1),
            episode_id=str(i),
            first_correct=True,
            strict=True,
            visual_ok=i > 0,
            eligible=i > 0,
            issues=[] if i else ["shade_ambiguous"],
        )
        for i, c in enumerate((0, 0.25, 0.5, 0.75, 1))
    ]
    data = summarize(rows)
    assert data["overall"]["eligible"] == 4 and data["rates"]["strict"] == 1
    assert [v["n"] for v in data["strata"]["color"].values()] == [1, 1, 1, 2]
    assert data["strata"]["shape"]["5"]["n"] == 0
    assert wilson(0, 5) == pytest.approx((0, 0.4344824648))
    assert wilson(5, 5) == pytest.approx((0.5655175352, 1))
    with pytest.raises(ValueError, match="counts"):
        wilson(1, 0)
    rows[0]["eligible"] = True
    with pytest.raises(ValueError, match="Conflicting"):
        summarize(rows)


def test_pinning_invariant_including_later_steps_and_replay(tmp_path):
    from colors.generator import GEOMETRY_VERSION, VERSION

    for n in range(48):
        a = sample(seed=n)
        fixed = dict(
            **a.axes, goal=a.task.steps[0][1], hue=a.task.item(a.target).color, seed=n
        )
        b = sample(**fixed)
        assert a == b
        other = sample(**{**fixed, "color": 0 if a.axes["color"] else 1})
        assert a.task.episode_id != other.task.episode_id
        assert (
            a.task.language == other.task.language and a.task.steps == other.task.steps
        )
        assert [o.name for o in a.task.objects if o != other.task.item(o.name)] == [
            a.foil
        ]
    opts = dict(seed=43, color=0.50, shape=2, space=4, operation=2, sequence=5)
    a = generate(Request(**opts), _version=GEOMETRY_VERSION)
    b = generate(
        Request(**opts, goal=a.task.steps[0][1], hue=a.task.item(a.target).color),
        _version=GEOMETRY_VERSION,
    )
    # Historical regression fixture. Preserve exact legacy decoding.
    assert (
        a.task.episode_id == b.task.episode_id == "q-38a39b996ab98e7d"
        and a.task.nodes != b.task.nodes
    )
    assert sample(**opts) == sample(
        **opts, goal=a.task.steps[0][1], hue=a.task.item(a.target).color
    )
    for version in (GEOMETRY_VERSION, VERSION):
        rows = freeze(Request(**opts), 1, tmp_path / version, version=version)
        assert rows == check(tmp_path / version)


def test_difficulty_coefficient():
    def level(c, s, p, o, q, n):
        return coefficient(
            color=c, shape=s, space=p, operation=o, sequence=q, objects=n
        )

    from colors.difficulty import named_color_choice

    assert CUBE_COLORS == 1.2
    assert [named_color_choice(n) for n in range(2, 6)] == [1.0, 1.2, 1.4, 1.5]
    with pytest.raises(ValueError):
        named_color_choice(1)
    assert level(0, 1, 1, 1, 1, 1) == 1.0
    assert level(1, 5, 5, 5, 5, 5) == 5.0
    assert level(0.75, 4, 1, 1, 1, 1) == 2.7
    assert level(0.25, 2, 2, 2, 2, 2) == 2.0
    assert level(1, 5, 1, 1, 1, 1) == 3.3
    assert level(0, 2, 2, 2, 2, 2) == 1.9
    assert manipulated_objects([("a", "on", "b"), ("a", "in", "tray")]) == 1
    assert manipulated_objects([("a", "on", "b"), ("b", "on", "pad")]) == 2
    item = sample(seed=43)
    assert item.object_count == len(set(item.task.bindings.values()))
    assert item.difficulty_coefficient == coefficient(
        **item.axes, objects=item.object_count
    )
    for invalid in (0, 6, 1.5, True):
        with pytest.raises(ValueError):
            level(0, 1, 1, 1, 1, invalid)
    for invalid in [True, float("nan"), -0.1, 1.1]:
        with pytest.raises(ValueError):
            score(color=invalid, shape=1, space=1, operation=1, sequence=1)
