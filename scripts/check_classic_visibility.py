"""Measure actual stored desk images at every shared training reset."""

import argparse
from collections import Counter
import gc
from hashlib import sha256
from itertools import combinations
from math import dist, isfinite
from pathlib import Path
from time import sleep

import h5py
import numpy as np

from colors.archive import file_hash
from colors.classic_data import _receipt, groups
from colors.demo_reader import IMAGE, VIEWS
from colors.protocol import require
from colors.station import digest
from colors.training_design import COPIES, CORE, PAIRS
from colors.validation import BANDS
from scripts.audit_classic_archive import audit
from scripts.scene_workers import available_memory, memory_reserve


def assess(name, objects, photo):
    """Compare both same-shape pairs, or all pairs when every hue is unique."""
    require(
        set(photo) == {o.name for o in objects} and len(photo) == len(objects),
        "Segmentation belongs to another scene",
    )
    issues = set()
    for row in photo.values():
        if row["pixels"] < 32:
            issues.add("few_pixels")
        if not 0.92 <= row["visible"] <= 1:
            issues.add("occluded")
        lab = row["lab"]
        require(
            lab and len(lab) == 3 and all(map(isfinite, lab)) and 0 <= lab[0] <= 100,
            "Missing or invalid object color",
        )
    gaps, signed = [], []
    for a, b in combinations(objects, 2):
        if name in (PAIRS, CORE) and a.shape != b.shape:
            continue
        x, y = photo[a.name]["lab"], photo[b.name]["lab"]
        gaps.append(dist(x, y))
        if name == CORE:
            require(a.color == b.color and a.rgb != b.rgb, "Expected two shades")
            signed.append((y[0] - x[0]) * (1 if sum(a.rgb) < sum(b.rgb) else -1))
            if signed[-1] < 1.5:
                issues.add("shade_ambiguous")
            lo, hi = BANDS["mid"]
            if not lo <= gaps[-1] < hi:
                issues.add("out_of_band")
        else:
            require(a.color != b.color, "Expected two hues")
            if gaps[-1] < 10.5:
                issues.add("near_hue")
    if name in (PAIRS, CORE):
        require(len(gaps) == 2, "Missing same-shape comparison")
    return dict(
        pixels=min(r["pixels"] for r in photo.values()),
        visible=min(r["visible"] for r in photo.values()),
        distances=gaps,
        signed_lightness=signed,
        issues=sorted(issues),
    )


def observe(task, state, image):
    from colors.matched_camera import restore
    from colors.vision import masks, resize, stats

    require(image.shape == IMAGE and image.dtype == np.uint8, "Invalid image")
    with task.make_env() as world:
        reset = np.r_[world.d.time, world.d.qpos, world.d.qvel]
        require(np.array_equal(reset, state), "Stored reset or object pose changed")
        restore(world, state)
        fresh = resize(world.render())
        photo = stats(image, masks(world))
    difference = np.abs(image.astype(np.int16) - fresh)
    return dict(
        state=sha256(state).hexdigest(),
        desk=sha256(image).hexdigest(),
        photo=photo,
        diff_channels=int(np.count_nonzero(difference)),
        peak=int(difference.max()),
    )


def measure(args, name, number):
    path, manifest = _receipt(args.root, name, number)
    require(file_hash(path) == manifest["sha256"], "Shard integrity failure")
    index = 0
    rows = []
    with h5py.File(path, "r") as h:
        for scene, attempt in zip(
            groups(name, number), manifest["attempts"], strict=True
        ):
            while (
                available_memory() < 2.1 + memory_reserve()
                and not (args.out / "pause").exists()
            ):
                sleep(15)
            if (args.out / "pause").exists():
                return None
            prompt = scene.prompts(attempt)[0]
            first = h[f"data/demo_{index}"]
            require(first.attrs["task_digest"] == digest(prompt.record()), "Wrong task")
            result = observe(prompt, first["states"][0], first["cameras"][VIEWS[0]][0])
            rows.append(
                dict(
                    scene=scene.key,
                    **result,
                    **assess(name, prompt.objects, result["photo"]),
                )
            )
            index += len(scene.refs)
            gc.collect()
    require(index == manifest["episodes"], "Incomplete reset audit")
    return dict(
        receipt=digest(manifest),
        sha256=manifest["sha256"],
        episodes=index,
        rows=rows,
        issues=dict(Counter(k for row in rows for k in row["issues"])),
    )


def validate(name, number, evidence, manifest, initial):
    require(
        evidence["receipt"] == digest(manifest)
        and evidence["sha256"] == manifest["sha256"]
        and evidence["episodes"] == manifest["episodes"],
        "Visibility evidence refers to another shard",
    )
    issues = Counter()
    for scene, attempt, row, stored in zip(
        groups(name, number),
        manifest["attempts"],
        evidence["rows"],
        initial,
        strict=True,
    ):
        task = scene.prompts(attempt)[0]
        check = assess(name, task.objects, row["photo"])
        require(
            row["scene"] == scene.key
            and all(row[k] == stored[k] for k in ("scene", "desk", "state"))
            and all(row[k] == v for k, v in check.items())
            and 0 <= row["diff_channels"] <= np.prod(IMAGE)
            and 0 <= row["peak"] <= 255
            and (row["peak"] == 0) == (row["diff_channels"] == 0),
            "Stored reset and visibility record disagree",
        )
        issues.update(row["issues"])
    require(dict(issues) == evidence["issues"], "Incorrect visibility totals")
    return evidence["rows"]


def detail(result):
    rows = result["rows"]
    return (
        f"resets={len(rows)} pixels={min(r['pixels'] for r in rows)} "
        f"visible={min(r['visible'] for r in rows):.4f} "
        f"peak={max(r['peak'] for r in rows)} issues={result['issues']}"
    )


if __name__ == "__main__":
    from scripts.collect_matched import _init

    _init()
    import cv2

    cv2.setNumThreads(1)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--suite", choices=tuple(COPIES))
    p.add_argument("--number", type=int)
    p.add_argument("--follow", action="store_true")
    audit(p.parse_args(), measure, detail)
