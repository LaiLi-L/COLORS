"""Check a physical run against its frozen task list and saved motion evidence."""

import gzip
import json
from collections import Counter, defaultdict
from math import dist
from pathlib import Path
from statistics import median, mean
from .judge import grade
from .station import digest, canonical, VERSION, HORIZON, LEVELS, destination
from .protocol import require

BANDS = dict(far=(20.0, 40.0), mid=(10.5, 20.0), near=(3.0, 10.5))


def read_manifest(root):
    root = Path(root)
    raw = (root / "manifest.jsonl").read_text(encoding="utf8")
    header = json.loads((root / "resolved.json").read_text(encoding="utf8"))
    require(digest(raw) == header["manifest_digest"], "Manifest changed")
    tasks = list(map(json.loads, raw.splitlines()))
    ids = [t["episode_id"] for t in tasks]
    require(
        len(set(ids)) == len(ids) == header["n"] > 0, "Wrong or duplicate episode IDs"
    )
    require(
        all(
            i and all(c.isascii() and (c.isalnum() or c in "-_") for c in i)
            for i in ids
        ),
        "Invalid episode ID",
    )
    require(
        all(t["protocol"] == header["protocol"] == VERSION for t in tasks),
        "Unexpected protocol",
    )
    return header, tasks


def check_trace(task, path, meta, states, horizon=HORIZON):
    """Verify the logged world states and the independent numeric streams agree."""
    import numpy as np

    with np.load(path / "trace.npz", allow_pickle=False) as data:
        q, v, a, t = (data[k] for k in ("qpos", "qvel", "action", "time"))
    require(len(states) == len(a) + 1 == horizon + 1, "Wrong number of transitions")
    n = len(task["objects"])
    require(
        q.shape == (len(states), 9 + 7 * n)
        and v.shape == (len(states), 9 + 6 * n)
        and a.shape == (horizon, 7)
        and t.shape == (len(states),),
        "Wrong trace dimensions",
    )
    require(
        all(np.isfinite(x).all() for x in (q, v, a, t))
        and (not a.size or np.abs(a).max() <= 1),
        "Invalid numeric value",
    )
    require(
        digest([q[0].tolist(), v[0].tolist()]) == meta["initial_physics"],
        "Initial state changed",
    )
    require(
        digest([q.tolist(), v.tolist(), a.tolist()]) == meta["physics"],
        "Motion trace changed",
    )
    np.testing.assert_allclose(t, [s["t"] for s in states], atol=1e-10, rtol=0)
    np.testing.assert_allclose(
        q[:, 7] - q[:, 8], [s["width"] for s in states], atol=1e-10, rtol=0
    )
    for j, obj in enumerate(task["objects"]):
        name = obj["name"]
        xyz = q[:, 9 + 7 * j : 12 + 7 * j]
        pose = np.c_[xyz[:, 1], -xyz[:, 0], xyz[:, 2] - 0.8]
        require(dist(pose[0, :2], obj["xy"]) <= 0.001, "Wrong initial placement")
        np.testing.assert_allclose(
            pose, [s["objects"][name] for s in states], atol=1e-9, rtol=0
        )
        np.testing.assert_allclose(
            q[:, 12 + 7 * j : 16 + 7 * j],
            [s["quat"][name] for s in states],
            atol=1e-9,
            rtol=0,
        )
        vel = v[:, 9 + 6 * j : 15 + 6 * j].reshape(len(states), 2, 3)
        np.testing.assert_allclose(
            np.linalg.norm(vel, axis=2),
            [s["speed"][name] for s in states],
            atol=1e-9,
            rtol=0,
        )


def row_for(task, path, policy, deep=False):
    meta = json.loads((path / "result.json").read_text(encoding="utf8"))
    require(
        meta["task_digest"] == digest(task) and meta["policy"] == policy,
        "Mismatched task or policy",
    )
    with gzip.open(path / "states.json.gz", "rt", encoding="utf8") as f:
        states = json.load(f)
    require(len(states) == HORIZON + 1, "Truncated trial")
    if deep:
        if "files" in meta:
            from .dataset import fingerprint

            names = ("initial.png", "final.png", "trace.npz", "states.json.gz")
            require(
                meta["files"] == {name: fingerprint(path / name) for name in names},
                "Changed episode evidence",
            )
        check_trace(task, path, meta, states)
    score = grade(task, states)
    require(
        canonical(meta["score"]) == canonical(score),
        "Saved and recomputed scores disagree",
    )
    observed = meta["observed"]
    lo, hi = BANDS[task["level"]]
    proper = observed["delta_e76"] is not None and lo <= observed["delta_e76"] < hi
    issues = list(observed["issues"])
    if (
        not proper
        and task.get("variant", "original") == "original"
        and task.get("cue") != "hue"
    ):
        issues.append("out_of_band")
    name = task["target"]
    where = states[-1]["objects"][name]
    error = dist(where[:2], destination(task["cell"][2])[:2])
    disturbed = max(
        dist(states[0]["objects"][n], s["objects"][n])
        for n in states[0]["objects"]
        if n != name
        for s in states
    )
    return dict(
        **score,
        **{k: task[k] for k in ("cell", "family", "level", "scope")},
        physics=meta["physics"],
        policy_error=meta.get("policy_error"),
        predicted_slot=meta.get("predicted_slot"),
        initial_physics=meta["initial_physics"],
        seconds=meta["seconds"],
        delta_e76=observed["delta_e76"],
        delta_l=observed["delta_l"],
        issues=issues,
        destination_error_mm=1000 * error,
        max_other_movement_mm=1000 * disturbed,
        min_pixels=min(m["pixels"] for m in meta["objects"].values()),
        min_visible=min(m["visible"] for m in meta["objects"].values()),
    )


def counts(rows):
    rows = list(rows)
    n = len(rows)
    out = dict(n=n)
    for k in ("first_correct", "final", "process", "strict", "masked", "recovered"):
        out[k] = sum(r[k] for r in rows)
    out["no_selection"] = sum(r["first"] is None for r in rows)
    out["wrong_first"] = n - out["first_correct"] - out["no_selection"]
    out["final_given_first"] = dict(
        n=out["first_correct"],
        passed=sum(r["first_correct"] and r["final"] for r in rows),
    )
    out["failures"] = dict(Counter(r["failure"] for r in rows if r["failure"]))
    out["visual_diagnostics"] = sum(bool(r["issues"]) for r in rows)
    return out


def describe(values):
    values = [v for v in values if v is not None]
    if not values:
        return None
    return dict(min=min(values), median=median(values), max=max(values))


def summarize(rows, expected):
    by_cell = defaultdict(list)
    by_level = defaultdict(list)
    by_family = defaultdict(list)
    for r in rows:
        by_cell["/".join(r["cell"])].append(r)
        by_level[r["level"]].append(r)
        by_family[r["family"]].append(r)
    sweep_count = monotonic = same_physics = 0
    for group in by_family.values():
        require(
            len({r["initial_physics"] for r in group}) == 1,
            "Initial state mismatch in paired variants",
        )
        if len(group) != 3 or {r["level"] for r in group} != set(LEVELS):
            continue
        sweep_count += 1
        d = [
            r["delta_e76"]
            for r in sorted(group, key=lambda r: LEVELS.index(r["level"]))
        ]
        monotonic += int(None not in d and d[0] > d[1] > d[2])
        same_physics += int(len({r["physics"] for r in group}) == 1)
    return dict(
        planned=expected,
        missing=expected - len(rows),
        complete=len(rows) == expected,
        totals=counts(rows),
        cells=len(by_cell),
        cells_passed=sum(any(r["strict"] for r in v) for v in by_cell.values()),
        macro_strict_observed=mean(
            mean(r["strict"] for r in v) for v in by_cell.values()
        )
        if rows
        else None,
        conservative_strict=sum(r["strict"] for r in rows) / expected,
        diagnostics=dict(Counter(i for r in rows for i in r["issues"])),
        by_level={
            k: {**counts(g), "delta_e76": describe(r["delta_e76"] for r in g)}
            for k, g in by_level.items()
        },
        by_axis={
            name: {
                key: counts(r for r in rows if r["cell"][i] == key)
                for key in sorted({r["cell"][i] for r in rows})
            }
            for i, name in enumerate(("color", "shape", "relation"))
        },
        measurements={
            k: describe(r[k] for r in rows)
            for k in (
                "min_pixels",
                "min_visible",
                "delta_l",
                "destination_error_mm",
                "max_other_movement_mm",
                "seconds",
            )
        },
        sweeps=dict(
            complete=sweep_count, monotonic=monotonic, identical_motion=same_physics
        ),
    )


def audit_run(root, deep=False, partial=False):
    root = Path(root)
    header, tasks = read_manifest(root)
    rows = []
    for t in tasks:
        folder = root / t["episode_id"]
        if partial and not folder.exists():
            continue
        rows.append(row_for(t, folder, header["policy"], deep))
    result = summarize(rows, len(tasks))
    result.update(
        policy=header["policy"],
        protocol=header["protocol"],
        deep=deep,
        manifest_digest=header["manifest_digest"],
    )
    if not partial:
        raw = "".join(canonical(r) + "\n" for r in rows)
        result["results_digest"] = digest(raw)
        (root / "results.jsonl").write_text(raw, encoding="utf8")
        (root / "summary.json").write_text(
            json.dumps(result, indent=2, allow_nan=False), encoding="utf8"
        )
    return result
