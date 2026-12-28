"""Paired public views and private measurements for local generated batches."""

from collections import Counter
import json
from math import dist
from pathlib import Path
from tempfile import TemporaryDirectory
from .generator import check
from .protocol import require
from .station import HALF, canonical, digest


def pixels(mask):
    import numpy as np

    yy, xx = np.where(mask)
    if not len(xx):
        return None, set()
    cx, cy = float(xx.mean()), float(yy.mean())
    return (cx, cy), set(zip((xx - round(cx)).tolist(), (yy - round(cy)).tolist()))


def inspect(sample, observed, masks):
    from .production import evidence

    points, contours = {}, {}
    for name, item in masks.items():
        points[name], contours[name] = pixels(item["outline"])
    base = sample.target
    foil = sample.foil
    rival = sample.rival
    compare = sample.twin
    issues = evidence(sample.task, observed)
    report = dict(
        task_digest=digest(sample.task.record()),
        target=base,
        foil=foil,
        observer="desk, RGB uint8 224x224 letterbox, CIELAB D65",
        delta_e76=None,
        delta_l=None,
        objects=observed,
        centroids_px=points,
        outline_pixels={k: len(v) for k, v in contours.items()},
        boundary_deg=sample.source_margin_deg,
        source_separation_px=None,
        shape_rival=rival,
        shape_rival_aspect=None,
        aligned_visible_iou=None,
    )
    a, b = observed[base]["lab"], observed[foil]["lab"]
    if a is not None and b is not None:
        report["delta_e76"] = dist(a, b)
        report["delta_l"] = b[0] - a[0]
        if report["delta_e76"] < 3:
            issues.append("below_floor")
        if report["delta_l"] < 1.5:
            issues.append("shade_ambiguous")
    if compare and points[base] and points[compare]:
        report["source_separation_px"] = dist(points[base], points[compare])
    if rival and contours[base] and contours[rival]:
        a, b = contours[base], contours[rival]
        report["aligned_visible_iou"] = len(a & b) / len(a | b)
        x, y, _ = HALF[sample.task.item(rival).shape]
        report["shape_rival_aspect"] = max(x, y) / min(x, y)
    return dict(**report, issues=sorted(set(issues)))


def preview(sample):
    """Obtain reference RGB and segmentation diagnostics without running a controller."""
    from .vision import masks, stats, resize

    with sample.task.make_env() as w:
        image = w.render()
        policy = resize(image)
        geometry = masks(w, outlines=True)
        observed = stats(policy, geometry)
        return image, policy, inspect(sample, observed, geometry)


def execute(folder, limit=None):
    from .production import record, read_attempt
    from .dataset import fingerprint

    folder = Path(folder)
    samples = check(folder)
    root = folder / "physics"
    root.mkdir(exist_ok=True)
    rows = []
    new = 0
    for i, s in enumerate(samples):
        task = s.task
        path = root / task.episode_id
        if not path.exists():
            if limit is not None and new >= limit:
                continue
            with TemporaryDirectory(dir=root, prefix=".pending-") as tmp:
                stage = Path(tmp) / "rollout"
                stage.mkdir()
                record(
                    task,
                    stage,
                    inspect_image=lambda measured, m: inspect(s, measured, m),
                )
                read_attempt(task, stage, True)
                stage.rename(path)
            new += 1
        result = read_attempt(task, path, True)
        metadata = json.loads((path / "result.json").read_text())
        photo = json.loads((path / "inspection.json").read_text())
        require(
            photo["task_digest"] == digest(task.record())
            and photo["objects"] == metadata["objects"]
            and fingerprint(path / "inspection.json")
            == metadata["files"]["inspection.json"],
            "Generated measurements changed",
        )
        verdict = metadata["score"]
        row = dict(
            **s.record(),
            strict=verdict["strict"],
            first_correct=verdict["first_correct"],
            visual_ok=not photo["issues"],
            eligible=not photo["issues"] and result["accepted"],
            steps=result["steps"],
            delta_e76=photo["delta_e76"],
            delta_l=photo["delta_l"],
            issues=sorted(set(result["reasons"] + photo["issues"])),
            physics=metadata["physics"],
            files=metadata["files"],
        )
        rows.append(row)
        print(
            i + 1,
            len(samples),
            task.episode_id,
            round(s.total, 2),
            row["issues"],
            flush=True,
        )
    raw = "".join(canonical(r) + "\n" for r in rows)
    summary = dict(
        scope="generated diagnostic tasks, no ranking",
        planned=len(samples),
        observed=len(rows),
        missing=len(samples) - len(rows),
        results_digest=digest(raw),
        steps=sum(r["steps"] for r in rows),
        **{
            key: sum(r[key] for r in rows)
            for key in ("first_correct", "strict", "visual_ok", "eligible")
        },
        issues=Counter(reason for r in rows for reason in r["issues"]),
    )
    (root / "results.jsonl").write_text(raw, encoding="utf8")
    (root / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    print(summary)
    return summary
