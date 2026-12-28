"""Pre-policy checks for a fixed challenge, using independent public image measurements."""

from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path
import json
from .station import LEVELS, canonical, digest
from .contrast import challenge, check_query
from .protocol import label, require
from .validation import BANDS
from .trials import freeze


def inspect_design(tasks, fold, layouts):
    families = defaultdict(list)
    roles = defaultdict(list)
    ids = set()
    for task in tasks:
        require(task.episode_id not in ids, "Repeated episode")
        ids.add(task.episode_id)
        require(check_query(task) == task.target, "Binding mismatch")
        require(
            (label(task.cell) - fold) % 5 == {"test": 0, "id": 2}[task.group],
            "Invalid fold",
        )
        require(
            task.target != task.distractor
            and task.item(task.distractor).shape == task.cell[1],
            "Wrong foil",
        )
        require(
            sorted(Counter(o.shape for o in task.objects).values()) == [2, 2],
            "Shape shortcut",
        )
        families[task.family].append(task)
        roles[task.group].append(task)
    require(set(roles) == {"test", "id"}, "Expected both groups")
    unique_geometry = set()
    for group in families.values():
        base = group[0]
        require(Counter(t.level for t in group) == Counter(LEVELS), "Incomplete sweep")
        key = tuple(sorted(o.xy for o in base.objects))
        require(key not in unique_geometry, "Duplicate layout under another ID")
        unique_geometry.add(key)
        for task in group[1:]:
            diff = [(a, b) for a, b in zip(base.objects, task.objects) if a != b]
            require(
                len(diff) == 1
                and diff[0][0].name == base.distractor
                and replace(diff[0][0], rgb=diff[0][1].rgb) == diff[0][1],
                "More than one intervention",
            )
            require(
                replace(
                    task,
                    objects=base.objects,
                    episode_id=base.episode_id,
                    level=base.level,
                )
                == base,
                "Program or nuisance variables changed",
            )
    summary = {}
    for name, group in roles.items():
        cells = Counter(t.cell for t in group)
        require(
            len(cells) == 60 and set(cells.values()) == {3 * layouts}, "Bad cell counts"
        )
        slot = Counter(
            sorted(o.xy for o in t.objects).index(t.item(t.target).xy) for t in group
        )
        index = Counter(t.target for t in group)
        require(
            len(slot) == len(index) == 4
            and len(set(slot.values()) | set(index.values())) == 1,
            "Imbalanced nuisance",
        )
        summary[name] = dict(
            n=len(group),
            cells=len(cells),
            slots=dict(slot),
            ids=dict(index),
            marginals=[dict(Counter(t.cell[i] for t in group)) for i in range(3)],
        )
    require(
        summary["test"]["marginals"] == summary["id"]["marginals"], "Marginals unequal"
    )
    return families, summary


def images(group, folder):
    from PIL import Image
    from .vision import resize, masks, stats, compare

    base = group[0]
    rows = []
    with base.make_env() as w:
        geometry = masks(w)
        for task in sorted(group, key=lambda t: LEVELS.index(t.level)):
            w.m.geom(task.distractor + "_vis").rgba[:3] = task.item(task.distractor).rgb
            image = resize(w.render())
            values = stats(image, geometry)
            measured = compare(values, task)
            lo, hi = BANDS[task.level]
            d = measured["delta_e76"]
            if d is None or not lo <= d < hi:
                measured["issues"].append("out_of_band")
            other = [o.name for o in task.objects if o.shape != task.cell[1]]
            if (
                any(values[k]["lab"] is None for k in other)
                or abs(values[other[0]]["lab"][0] - values[other[1]]["lab"][0]) < 1.5
            ):
                measured["issues"].append("ambiguous_second_pair")
            Image.fromarray(image).save(folder / (task.episode_id + ".png"))
            rows.append(
                dict(
                    episode_id=task.episode_id,
                    task_digest=digest(task.record()),
                    family=task.family,
                    group=task.group,
                    cell=task.cell,
                    level=task.level,
                    objects=values,
                    image_digest=digest(image.tolist()),
                    **measured,
                )
            )
    return rows


def preflight(root, fold=0, layouts=3, seed=43, scope="challenge", *, stop_file=None):
    tasks = list(challenge(fold=fold, layouts=layouts, seed=seed, scope=scope))
    families, design = inspect_design(tasks, fold, layouts)
    root = freeze(
        root,
        tasks,
        "preflight",
        dict(fold=fold, layouts=layouts, seed=seed, scope=scope),
    )
    folder = root / "measurements"
    folder.mkdir(exist_ok=True)
    all_rows = []
    for i, (family, group) in enumerate(families.items()):
        if stop_file and Path(stop_file).is_file():
            print("Paused before screening family", i + 1, flush=True)
            return
        path = folder / (family + ".json")
        if not path.exists():
            data = images(group, folder)
            stage = path.with_suffix(".tmp")
            stage.write_text(canonical(data), encoding="utf8")
            stage.replace(path)
        data = json.loads(path.read_text(encoding="utf8"))
        require(
            [d["task_digest"] for d in data] == [digest(t.record()) for t in group],
            "Bad measurement binding",
        )
        all_rows.extend(data)
        if (i + 1) % 30 == 0:
            print(i + 1, len(families), flush=True)
    bad = Counter(x for d in all_rows for x in d["issues"])
    count = 0
    for i in range(0, len(all_rows), 3):
        vals = [d["delta_e76"] for d in all_rows[i : i + 3]]
        count += int(None not in vals and vals[0] > vals[1] > vals[2])
    report = dict(
        design=design,
        families=len(families),
        monotonic=count,
        issues=dict(bad),
        diagnostics=sum(bool(r["issues"]) for r in all_rows),
        passed=not bad and count == len(families),
    )
    (root / "summary.json").write_text(json.dumps(report, indent=2))
    (root / "measurements.jsonl").write_text(
        "".join(canonical(x) + "\n" for x in all_rows)
    )
    print(report)
    return report
