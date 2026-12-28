"""Bounded and resumable training-side collection, with genuine measured evidence."""

import json
import gzip
from pathlib import Path
from time import perf_counter
from collections import Counter
from tempfile import TemporaryDirectory
from .atomic import build
from .protocol import require, label, AXES
from .station import canonical, digest
from .recipes import phase, plan, read_yaml
from .evaluate import horizon, score
from .validation import check_trace, BANDS
from .corpus import layout_key, distribution
from .contrast import Contrast

RETRIES = 3


def prepare(source, root, *, fold=None, seed=None, budget=None):
    """A saved plan is an exact import. Untrusted rows must also pass regeneration."""
    source, root = Path(source), Path(root)
    if source.is_dir():
        require(
            fold is None and seed is None and budget is None,
            "Cannot override a fixed plan",
        )
        cfg = json.loads((source / "resolved.json").read_text())
    else:
        cfg = read_yaml(source)
        if fold is not None:
            cfg["split"]["fold"] = fold
        if seed is not None:
            cfg["seed"] = seed
        if budget is not None:
            cfg["train"]["budget"]["total"] = budget
    rows, preview, _ = plan(cfg)
    require(not preview["shortages"], f"Unfilled plan {preview['shortages']}")
    raw = "".join(canonical(r) + "\n" for r in rows)
    if source.is_dir():
        require(
            raw == (source / "requests.jsonl").read_text(),
            "Imported manifest has been changed",
        )
    require(
        all(len(build(r).steps) * 200 == r["action_steps"] for r in rows),
        "Incorrect planned duration",
    )
    root.mkdir(parents=True, exist_ok=True)
    files = {
        "resolved.json": canonical(cfg),
        "requests.jsonl": raw,
        "preview.json": canonical(preview),
    }
    for filename, data in files.items():
        path = root / filename
        if path.exists():
            require(path.read_text() == data, "Recipe or training order changed")
        else:
            with path.open("x", encoding="utf8", newline="\n") as stream:
                stream.write(data)
    (root / "attempts").mkdir(exist_ok=True)
    return rows, preview


def evidence(task, photo):
    """Return exclusion labels independent of controller success."""
    issues = []
    if min(m["pixels"] for m in photo.values()) < 32:
        issues.append("few_pixels")
    if min(m["visible"] for m in photo.values()) < 0.92:
        issues.append("occluded")
    if any(not m["lab"] for m in photo.values()):
        return issues + ["invisible"]
    if isinstance(task, Contrast):
        from .vision import compare

        obs = compare(photo, task)
        issues.extend(obs["issues"])
        lo, hi = BANDS[task.level]
        if not lo <= obs["delta_e76"] < hi:
            issues.append("out_of_band")
        other = sorted(
            (o for o in task.objects if o.shape != task.cell[1]),
            key=lambda o: sum(o.rgb),
        )
        if photo[other[1].name]["lab"][0] - photo[other[0].name]["lab"][0] < 1.5:
            issues.append("ambiguous_second_pair")
    if task.scope == "color_only":
        from math import dist

        ref = photo[task.target]["lab"]
        if any(
            dist(m["lab"], ref) < 10.5 for n, m in photo.items() if n != task.target
        ):
            issues.append("near_hue")
    return sorted(set(issues))


def record(task, path, *, inspect_image=None):
    from .dataset import fingerprint
    import numpy as np
    from PIL import Image
    from .vision import masks, resize, stats

    start = perf_counter()
    q, v, states, controls = [], [], [], []
    with task.make_env() as w:

        def tick():
            q.append(w.d.qpos.copy())
            v.append(w.d.qvel.copy())
            states.append(w.state())

        tick()
        rgb = resize(w.render())
        Image.fromarray(rgb).save(path / "initial.png")
        geometry = masks(w, outlines=inspect_image is not None)
        observed = stats(rgb, geometry)
        if inspect_image is not None:
            inspection = inspect_image(observed, geometry)
            (path / "inspection.json").write_text(
                canonical(inspection), encoding="utf8"
            )
        for action in w.actions():
            controls.append(action)
            w.step(action)
            tick()
        Image.fromarray(resize(w.render())).save(path / "final.png")
    require(len(controls) == horizon(task), "Broken expert control stream")
    np.savez_compressed(
        path / "trace.npz",
        qpos=q,
        qvel=v,
        action=controls,
        time=[s["t"] for s in states],
    )
    with gzip.open(
        path / "states.json.gz", "wt", encoding="utf8", compresslevel=4
    ) as stream:
        json.dump(states, stream, separators=(",", ":"), allow_nan=False)
    meta = dict(
        task_digest=digest(task.record()),
        policy="scripted",
        initial_physics=digest([q[0].tolist(), v[0].tolist()]),
        physics=digest([np.asarray(x).tolist() for x in (q, v, controls)]),
        score=score(task, states),
        objects=observed,
        seconds=perf_counter() - start,
        files={
            n: fingerprint(path / n)
            for n in ("trace.npz", "initial.png", "final.png", "states.json.gz")
        },
    )
    if inspect_image is not None:
        meta["files"]["inspection.json"] = fingerprint(path / "inspection.json")
    (path / "result.json").write_text(canonical(meta))
    (path / "task.json").write_text(canonical(task.record()))


def follows_plan(task, lifted, placed):
    """A demonstration may choose any topological order, once per required object."""
    from .program import TaskProgram

    expected = [n for n, _, _ in task.steps]
    drop = {n for n, r, _ in task.steps if r != "hold"}
    if isinstance(task, TaskProgram):
        bound = task.bindings
        legal = Counter(lifted) == Counter(expected) and all(
            lifted.index(bound[a]) < lifted.index(bound[b]) for a, b in task.before
        )
        return legal, placed == [n for n in lifted if n in drop] and Counter(
            placed
        ) == Counter(drop)
    return lifted == expected, placed == [n for n in expected if n in drop]


def read_attempt(task, path, deep=True):
    from .dataset import fingerprint

    meta = json.loads((path / "result.json").read_text())
    require(
        meta["policy"] == "scripted"
        and meta["task_digest"] == digest(task.record())
        and (path / "task.json").read_text() == canonical(task.record()),
        "Mismatched demonstration",
    )
    if deep:
        for key in ("trace.npz", "states.json.gz", "initial.png", "final.png"):
            require(
                fingerprint(path / key) == meta["files"][key], "Changed physical record"
            )
        with gzip.open(path / "states.json.gz", "rt", encoding="utf8") as f:
            states = json.load(f)
        check_trace(task.record(), path, meta, states, horizon(task))
        require(
            canonical(score(task, states)) == canonical(meta["score"]),
            "Stale trajectory score",
        )
    result = meta["score"]
    rejected = evidence(task, meta["objects"])
    if not result["strict"]:
        rejected.append(result["failure"] or "not_strict")
    if not result["first_correct"]:
        rejected.append("first_choice")
    lifted = [e["object"] for e in result["events"] if e["event"] == "lift"]
    placed = [e["object"] for e in result["events"] if e["event"] == "stable_place"]
    lift_ok, place_ok = follows_plan(task, lifted, placed)
    if not lift_ok:
        rejected.append("off_plan_lift")
    if not place_ok:
        rejected.append("off_plan_place")
    return dict(
        episode_id=task.episode_id,
        accepted=not rejected,
        reasons=sorted(set(rejected)),
        seconds=meta["seconds"],
        steps=horizon(task),
        physics=meta["physics"],
        bytes=sum(p.stat().st_size for p in path.iterdir() if p.is_file()),
        observed_lifts=lifted,
        source_files=meta["files"],
    )


def collect(
    source,
    root,
    *,
    phase_name="all",
    limit=None,
    external=None,
    stop_file=None,
    **options,
):
    root = Path(root)
    require(phase_name in ("atomic", "mixed", "all"), "Invalid training phase")
    rows, preview = prepare(source, root, **options)
    new = 0
    for i, row in enumerate(rows):
        if phase_name != "all" and phase(row) != phase_name:
            continue
        if limit is not None and new >= limit:
            break
        for attempt in range(RETRIES + 1):
            if stop_file and Path(stop_file).is_file():
                print("Paused before sample", i + 1, flush=True)
                return
            task = build(row, attempt)
            path = root / "attempts" / task.episode_id
            if not path.exists():
                try:
                    with TemporaryDirectory(dir=root, prefix=".pending-") as tmp:
                        stage = Path(tmp) / "episode"
                        stage.mkdir()
                        record(task, stage)
                        check = read_attempt(task, stage, True)
                        stage.rename(path)
                except Exception as error:
                    with (root / "infrastructure.jsonl").open(
                        "a", encoding="utf8"
                    ) as stream:
                        print(
                            canonical(
                                dict(
                                    id=task.episode_id,
                                    error=str(error),
                                    kind=type(error).__name__,
                                )
                            ),
                            file=stream,
                        )
                    raise
                if attempt == 0:
                    new += 1
                print(
                    i + 1,
                    len(rows),
                    row["pool"],
                    task.episode_id,
                    check["reasons"],
                    flush=True,
                )
            else:
                check = read_attempt(task, path, False)
            if check["accepted"]:
                break
    return audit(root, external)


def exposure(accepted, fold, external=None):
    """Count physical exposure at consumption time and expand every subgoal."""
    books = {
        name: Counter() for name in ("visible", "instructed", "anchors", "executed")
    }
    mixed = []
    for entry in accepted:
        t = entry["task"]
        objects = {o["name"]: o for o in t["objects"]}
        books["visible"].update(o["color"] + "/" + o["shape"] for o in objects.values())
        for name, rel, anchor in t["steps"]:
            o = objects[name]
            key = (o["color"], o["shape"], rel)
            books["instructed"]["/".join(key)] += 1
            books["anchors"][anchor] += 1
            require(name in entry["observed_lifts"], "Instructed object never lifted")
            books["executed"]["/".join(key)] += 1
            if all(x in axis for x, axis in zip(key, AXES)):
                require(
                    (label(key) - fold) % 5 in (2, 3, 4),
                    "Held-out subgoal in demonstration",
                )
        if t["suite"] == "contrast-0.1":
            mixed.append(t)
    partitions = {"train": mixed}
    if external is not None:
        from .eligibility import load_frozen

        tasks = load_frozen(external)
        for g in ("id", "test"):
            partitions[g] = [t.record() for t in tasks if t.group == g]
        outside = partitions["id"] + partitions["test"]
        for kind, key in (
            ("layout", layout_key),
            ("family", lambda row: row["family"]),
            ("seed", lambda row: row["layout_seed"]),
        ):
            external_keys = {key(row) for row in outside}
            require(
                all(key(e["task"]) not in external_keys for e in accepted),
                f"Test {kind} in training",
            )
    facts = distribution(partitions, fold, full=False)
    witnesses = {k: len(v) for k, v in facts["witnesses"].items()}
    complete = tuple(witnesses[k] for k in ("01", "02", "12")) == (30, 60, 50)
    ids = {tuple(t["cell"]) for t in partitions.get("id", [])}
    cells = {tuple(t["cell"]) for t in mixed}
    return dict(
        exposure=books,
        witnesses=facts["witnesses"],
        witness_counts=witnesses,
        unique_train_triples=len(cells),
        all_binary_keys=complete,
        external_checked=external is not None,
        missing_id_cells=sorted(ids - cells),
        scope="P2"
        if complete and external is not None and ids <= cells
        else "partial_coverage"
        if cells
        else "atomic_transfer",
    )


def audit(root, external=None):
    root = Path(root)
    rows, preview = prepare(root, root)
    accepted, attempts, missing, exhausted = [], [], [], []
    for row in rows:
        chosen = None
        for retry in range(RETRIES + 1):
            t = build(row, retry)
            path = root / "attempts" / t.episode_id
            if not path.exists():
                break
            require(chosen is None, "Attempt after successful demonstration")
            info = read_attempt(t, path, True)
            attempts.append(
                dict(
                    request_id=row["request_id"],
                    pool=row["pool"],
                    attempt=retry,
                    **info,
                )
            )
            if info["accepted"]:
                chosen = dict(request=row, task=t.record(), **info)
                accepted.append(chosen)
        if not chosen:
            missing.append(row["request_id"])
            if path.exists():
                exhausted.append(row["request_id"])
    require(
        {p.name for p in (root / "attempts").iterdir() if p.is_dir()}
        == {r["episode_id"] for r in attempts},
        "Unknown or discontinuous attempt",
    )
    book = exposure(accepted, preview["fold"], external)
    summary = dict(
        fold=preview["fold"],
        planned=preview["planned_episodes"],
        plan_digest=preview["plan_digest"],
        multiset_digest=preview["multiset_digest"],
        schedule=preview["schedule"],
        planned_by_pool=preview["pool_counts"],
        accepted_by_pool=Counter(e["request"]["pool"] for e in accepted),
        attempts=len(attempts),
        accepted=len(accepted),
        complete=not missing,
        missing=missing,
        exhausted=exhausted,
        retained=len(accepted) / len(attempts) if attempts else None,
        rejection_counts=Counter(c for a in attempts for c in a["reasons"]),
        planned_action_steps=preview["planned_action_steps"],
        action_steps=sum(a["steps"] for a in accepted),
        state_samples=sum(a["steps"] + 1 for a in accepted),
        expert_seconds=sum(a["seconds"] for a in attempts),
        evidence_bytes=sum(a["bytes"] for a in attempts),
        **book,
    )
    for name, values in [("attempts", attempts), ("train", accepted)]:
        raw = "".join(canonical(v) + "\n" for v in values)
        (root / (name + ".jsonl")).write_text(raw)
        summary[name + "_digest"] = digest(raw)
    (root / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False))
    print(
        {
            k: summary[k]
            for k in (
                "planned",
                "attempts",
                "accepted",
                "rejection_counts",
                "scope",
                "action_steps",
            )
        },
        flush=True,
    )
    return summary


def schedule_view(source, recipe, out, external=None, *, fold=None):
    """Reorder accepted files or take an exact requested subset, never recapture a demo."""
    from os.path import relpath

    source, out = Path(source), Path(out)
    receipt = json.loads((source / "summary.json").read_text())
    require(
        receipt["complete"], "Finish incomplete production before deriving a schedule"
    )
    raw = (source / "train.jsonl").read_text()
    require(digest(raw) == receipt["train_digest"], "Source index changed")
    available = {
        r["request"]["request_id"]: r for r in map(json.loads, raw.splitlines())
    }
    cfg = read_yaml(recipe)
    if fold is not None:
        cfg["split"]["fold"] = fold
    requests, preview, _ = plan(cfg)
    require(
        not preview["shortages"] and preview["fold"] == receipt["fold"],
        "Schedule changes fold or has insufficient samples",
    )
    selected = []
    for row in requests:
        entry = available.get(row["request_id"])
        require(
            entry and canonical(entry["request"]) == canonical(row),
            "Missing a requested physical sample",
        )
        attempt = int(entry["episode_id"].rsplit("-r", 1)[1])
        task = build(row, attempt)
        checked = read_attempt(task, source / "attempts" / task.episode_id, True)
        require(
            checked["accepted"]
            and canonical(task.record()) == canonical(entry["task"])
            and all(entry[k] == v for k, v in checked.items()),
            "Training evidence differs from index",
        )
        selected.append(entry)

    def hashset(entries):
        return digest(
            sorted((e["episode_id"], e["physics"], e["source_files"]) for e in entries)
        )

    same = hashset(selected) == hashset(available.values())
    decision = exposure(selected, preview["fold"], external)
    summary = dict(
        **preview,
        **decision,
        accepted=len(selected),
        same_physical_multiset=same,
        physical_multiset_digest=hashset(selected),
        source_multiset_digest=hashset(available.values()),
        action_steps=sum(r["steps"] for r in selected),
        source=Path(relpath(source, out)).as_posix(),
        different_order=list(available)
        != [r["request"]["request_id"] for r in selected]
        if same
        else None,
    )
    out.mkdir(parents=True, exist_ok=True)
    rows = "".join(canonical(entry) + "\n" for entry in selected)
    summary["train_digest"] = digest(rows)
    for name, content in [
        ("train.jsonl", rows),
        ("resolved.json", canonical(cfg)),
        ("summary.json", json.dumps(summary, indent=2, allow_nan=False)),
    ]:
        path = out / name
        if path.exists():
            require(
                path.read_text() == content, "Refusing to replace another training view"
            )
        else:
            path.write_text(content)
    print(
        {
            k: summary[k]
            for k in (
                "name",
                "accepted",
                "scope",
                "same_physical_multiset",
                "different_order",
                "action_steps",
            )
        }
    )
    return summary
