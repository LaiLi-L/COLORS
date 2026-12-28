"""Keep compile coverage and scripted execution rates on separate denominators."""

import json
from math import sqrt
from pathlib import Path
from statistics import NormalDist
from collections import Counter
from .generator import (
    Request,
    ORDINAL,
    VERSION,
    GEOMETRY_VERSION,
    domain,
    generate,
    check,
)
from .program import local_sector, order_edges
from .protocol import require
from .station import MARKER, ANGLE, digest

METRICS = ("visual_ok", "first_correct", "strict", "eligible")
COLORS = ("[0,.25)", "[.25,.5)", "[.5,.75)", "[.75,1]")


def wilson(k, n):
    require(
        type(k) is int and type(n) is int and 0 <= k <= n and n > 0,
        "Bad binomial counts",
    )
    z = NormalDist().inv_cdf(0.975)
    p = k / n
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    a, b = p + z * z / (2 * n), 1 + z * z / n
    return [0 if k == 0 else (a - half) / b, 1 if k == n else (a + half) / b]


def compile_grid(seed=26831, version=VERSION):
    ids = set()
    rows = []
    points = (0.0, 0.5, 1.0)
    cells = domain(Request())
    require(len(cells) == 475, "Unexpected size of the feasible grid")
    for i, (cell, _, _) in enumerate(cells):
        shape, space, op, seq = cell
        variants = []
        for intensity in points:
            request = Request(seed=seed, color=intensity, **dict(zip(ORDINAL, cell)))
            sample = generate(request, i, _version=version)
            t = sample.task
            require(t.episode_id not in ids, "Colliding IDs")
            ids.add(t.episode_id)
            require(
                tuple(sample.axes[k] for k in ORDINAL) == cell
                and sample.axes["color"] == intensity
                and sample.total == 1 + sum(cell) + 4 * intensity,
                "Unexpected difficulty",
            )
            require(
                t.target == sample.target
                and t.node("base").selector.resolve(t.objects) == sample.target
                and t.target != sample.foil,
                "Broken role binding",
            )
            require(
                (sample.rival is not None) == (shape > 1)
                and (sample.twin is not None) == (space > 1),
                "Missing or extra distractor",
            )
            require(
                len(t.nodes) == (1, 2, 2, 3, 4)[seq - 1]
                and t.before == (order_edges(t.nodes) if seq != 2 else ()),
                "Unexpected order",
            )
            require(
                all(
                    local_sector(t.item(name).xy, MARKER) != goal
                    for name, goal, _ in t.steps
                ),
                "Already satisfied sector",
            )
            require(
                t.steps[0][1]
                in {
                    1: ("hold",),
                    2: tuple(ANGLE),
                    3: ("on",),
                    4: ("inside",),
                    5: tuple(ANGLE),
                }[op],
                "Unexpected first goal",
            )
            if op == 5:
                require(
                    t.steps[1] == (sample.foil, "on", sample.target),
                    "Missing tower dependency",
                )
            variants.append(sample)
            rows.append(sample.record())
        base = variants[0]
        for s in variants[1:]:
            require(
                (s.task.family, s.task.steps, s.task.language, s.task.before)
                == (
                    base.task.family,
                    base.task.steps,
                    base.task.language,
                    base.task.before,
                )
                and [o.name for o in s.task.objects if o != base.task.item(o.name)]
                == [s.foil]
                and s.task.item(s.foil).xy == base.task.item(base.foil).xy,
                "Color changed other variables",
            )
        require(
            variants[0].mix > variants[1].mix > variants[2].mix, "Nonmonotone material"
        )
    return dict(
        version=version,
        seed=seed,
        ordinal_cells=len(cells),
        colors=points,
        programs=len(rows),
        records_digest=digest(rows),
        scope="compiler only, no physical claims",
    )


def bin_label(row, axis):
    value = row["axes"][axis]
    return COLORS[min(int(value * 4), 3)] if axis == "color" else str(value)


def counts(rows):
    return dict(n=len(rows), **{key: sum(r[key] for r in rows) for key in METRICS})


def summarize(rows):
    require(rows, "Empty generator batch")
    for r in rows:
        require(all(type(r[key]) is bool for key in METRICS), "Invalid verdict")
        require(
            (
                not r["eligible"]
                or (r["visual_ok"] and r["first_correct"] and r["strict"])
            )
            and r["eligible"] == (not r["issues"]),
            "Conflicting verdict",
        )
    total = counts(rows)
    return dict(
        overall=total,
        rates={k: total[k] / len(rows) for k in METRICS},
        eligible_wilson95=wilson(total["eligible"], len(rows)),
        strata={
            a: {
                key: counts([r for r in rows if bin_label(r, a) == key])
                for key in (COLORS if a == "color" else "12345")
            }
            for a in ("color", *ORDINAL)
        },
        reasons=Counter(reason for row in rows for reason in row["issues"]),
        rejected=[
            dict(episode_id=r["episode_id"], axes=r["axes"], issues=r["issues"])
            for r in rows
            if not r["eligible"]
        ],
    )


def validate(folder):
    from .probe import execute

    folder = Path(folder)
    config = json.loads((folder / "request.json").read_text())
    require(
        config["version"] in (VERSION, GEOMETRY_VERSION),
        "Validation requires sampler 0.3 or later",
    )
    samples = check(folder)
    root = folder / "physics"
    require(
        root.is_dir()
        and {s.task.episode_id for s in samples}
        == {p.name for p in root.iterdir() if p.is_dir()},
        "Incomplete or unregistered episode",
    )
    proof = execute(folder, limit=0)
    require(
        proof["missing"] == 0 and proof["observed"] == len(samples),
        "Missing measurements",
    )
    raw = (root / "results.jsonl").read_text()
    require(digest(raw) == proof["results_digest"], "Unbound generator results")
    rows = [json.loads(s) for s in raw.splitlines()]
    result = dict(
        scope="scripted generator validation, no P2 ranking",
        request=config,
        results_digest=proof["results_digest"],
        actions=proof["steps"],
        unique_ordinal_cells=len({tuple(r["axes"][a] for a in ORDINAL) for r in rows}),
        **summarize(rows),
        compiler=compile_grid(config["request"]["seed"], config["version"]),
    )
    (folder / "validation.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8"
    )
    return result
