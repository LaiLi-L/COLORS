"""Bounded, image-only resampling. Policy calls are deliberately unavailable here."""

from dataclasses import replace
from pathlib import Path
from random import Random
from collections import Counter
from math import dist, isclose, isfinite
import json
from .station import canonical, digest, seed_for, Item
from .contrast import Contrast
from .preflight import inspect_design, images
from .validation import read_manifest, BANDS
from .protocol import require
from .trials import freeze


def restore(record):
    fields = dict(record)
    fields.pop("language")
    fields.pop("steps")
    fields["objects"] = tuple(
        Item(o["name"], o["color"], o["shape"], tuple(o["rgb"]), tuple(o["xy"]))
        for o in fields["objects"]
    )
    fields["cell"] = tuple(fields["cell"])
    task = Contrast(**fields)
    require(
        canonical(record) == canonical(task.record()),
        "Non-canonical task or altered derived text",
    )
    return task


def issues(group, rows):
    reasons = set()
    require(len(rows) == len(group) == 3, "Incomplete family")
    for task, row in zip(group, rows):
        require(
            row["task_digest"] == digest(task.record())
            and all(
                row[k] == getattr(task, k)
                for k in ("episode_id", "level", "group", "family")
            )
            and tuple(row["cell"]) == task.cell,
            "Measurement bound to wrong question",
        )
        require(
            set(row["objects"]) == {o.name for o in task.objects},
            "Bad photometry identity",
        )
        require(
            isinstance(row["image_digest"], str)
            and len(row["image_digest"]) == 64
            and all(ch in "0123456789abcdef" for ch in row["image_digest"]),
            "Invalid image digest",
        )
        for m in row["objects"].values():
            if m["pixels"] < 32:
                reasons.add("few_pixels")
            if not 0.92 <= m["visible"] <= 1.0:
                reasons.add("occluded")
            if m["lab"] is None:
                reasons.add("invisible")
            else:
                require(
                    len(m["lab"]) == 3
                    and all(isfinite(x) for x in m["lab"])
                    and 0 <= m["lab"][0] <= 100,
                    "Invalid CIELAB measurement",
                )
        a, b = (row["objects"][n]["lab"] for n in (task.target, task.distractor))
        if a and b:
            gap = dist(a, b)
            dl = b[0] - a[0]
            require(
                isclose(gap, row["delta_e76"], abs_tol=1e-8)
                and isclose(dl, row["delta_l"], abs_tol=1e-8),
                "Inconsistent reported colour distance",
            )
            lo, hi = BANDS[task.level]
            if not lo <= gap < hi:
                reasons.add("out_of_band")
            if dl < 1.5:
                reasons.add("shade_ambiguous")
        reasons.update(row["issues"])
        others = sorted(
            (o for o in task.objects if o.shape != task.cell[1]),
            key=lambda o: sum(o.rgb),
        )
        a, b = [row["objects"][o.name]["lab"] for o in others]
        if not a or not b or b[0] - a[0] < 1.5:
            reasons.add("ambiguous_second_pair")
    vals = [r["delta_e76"] for r in rows]
    if None in vals or not vals[0] > vals[1] > vals[2]:
        reasons.add("non_monotonic")
    return sorted(reasons)


def replant(group, attempt):
    original = group[0]
    key = seed_for("jitter", original.layout_seed, attempt)
    seed = Random(key)
    family = original.family + f"-r{attempt}"
    coords = {
        o.name: (
            round(x + seed.uniform(-0.005, 0.005), 6),
            round(-0.116 + seed.uniform(-0.010, 0.010), 6),
        )
        for o, x in zip(
            sorted(original.objects, key=lambda o: o.xy), (-0.18, -0.06, 0.06, 0.18)
        )
    }
    return [
        replace(
            t,
            layout_seed=key,
            family=family,
            episode_id=f"{family}-{t.level}",
            objects=tuple(replace(o, xy=coords[o.name]) for o in t.objects),
        )
        for t in group
    ]


def certify(screen, dest):
    screen = Path(screen)
    header, records = read_manifest(screen)
    require(header["policy"] == "preflight", "Need an initial-frame screen")
    cfg = header["config"]
    groups, design = inspect_design(
        [restore(r) for r in records], cfg["fold"], cfg["layouts"]
    )
    receipt = json.loads((screen / "summary.json").read_text())
    require(receipt["families"] == len(groups), "Incomplete screening")
    candidates = screen / "replacements"
    candidates.mkdir(exist_ok=True)
    accepted = []
    audit = []
    photos = []
    for family, base in groups.items():
        for attempt in range(9):
            group = base if not attempt else replant(base, attempt)
            source = candidates if attempt else screen / "measurements"
            path = source / (group[0].family + ".json")
            if not path.exists():
                require(attempt > 0, "Missing initial evidence")
                rows = images(group, source)
                path.write_text(canonical(rows))
            rows = json.loads(path.read_text())
            rejected = issues(group, rows)
            audit.append(
                dict(
                    family=family,
                    attempt=attempt,
                    candidate=group[0].family,
                    reasons=rejected,
                )
            )
            if not rejected:
                photos += rows
                accepted += group
                break
        else:
            (screen / "unfilled.json").write_text(canonical(audit))
            raise RuntimeError(f"Exhausted preflight retries for {family}")
    _, recheck = inspect_design(accepted, cfg["fold"], cfg["layouts"])
    require(recheck == design, "Resampling changed balancing")
    root = freeze(dest, accepted, "frozen", cfg)
    summary = dict(
        accepted_families=len(groups),
        attempts=len(audit),
        rejected_families=sum(bool(r["reasons"]) for r in audit),
        reasons=dict(Counter(i for r in audit for i in r["reasons"])),
        design=design,
        manifest_digest=digest((root / "manifest.jsonl").read_text()),
    )
    for filename, content in [
        ("eligibility.jsonl", audit),
        ("measurements.jsonl", photos),
    ]:
        raw = "".join(canonical(d) + "\n" for d in content)
        out = root / filename
        if out.exists():
            require(out.read_text() == raw, "Frozen evidence changed")
        else:
            out.write_text(raw)
    certificate = root / "certificate.json"
    if not certificate.exists() or "observations_digest" in json.loads(
        certificate.read_text()
    ):
        summary["observations_digest"] = digest(photos)
    if certificate.exists():
        require(
            canonical(json.loads(certificate.read_text())) == canonical(summary),
            "Frozen certificate changed",
        )
    else:
        certificate.write_text(json.dumps(summary, indent=2))
    print(summary)
    return summary


def load_frozen(root):
    header, records = read_manifest(root)
    require(header["policy"] == "frozen", "Unscreened tasks")
    cfg = header["config"]
    cert = json.loads((Path(root) / "certificate.json").read_text())
    require(header["manifest_digest"] == cert["manifest_digest"], "Wrong certificate")
    tasks = [restore(r) for r in records]
    groups, design = inspect_design(tasks, cfg["fold"], cfg["layouts"])
    require(
        canonical(design) == canonical(cert["design"]), "Incorrect design certificate"
    )
    measured = [
        json.loads(s)
        for s in (Path(root) / "measurements.jsonl").read_text().splitlines()
    ]
    require(len(measured) == len(tasks), "Missing measured observations")
    if "observations_digest" in cert:
        require(
            digest(measured) == cert["observations_digest"], "Frozen photometry changed"
        )
    for i, group in enumerate(groups.values()):
        require(not issues(group, measured[3 * i : 3 * i + 3]), "Ineligible family")
    verify_attempts(root, cfg, cert, groups)
    return tasks


def verify_attempts(root, cfg, cert, groups):
    """Rebuild each proposed layout from its seed, including the retry history."""
    from .contrast import challenge

    initial, _ = inspect_design(list(challenge(**cfg)), cfg["fold"], cfg["layouts"])
    attempts = list(
        map(json.loads, (Path(root) / "eligibility.jsonl").read_text().splitlines())
    )
    require(
        len(attempts) == cert["attempts"]
        and len(groups) == cert["accepted_families"] == len(initial),
        "Screening counts changed",
    )
    require(
        sum(bool(r["reasons"]) for r in attempts) == cert["rejected_families"]
        and Counter(code for r in attempts for code in r["reasons"]) == cert["reasons"],
        "Screening reasons changed",
    )
    index = 0
    for (base, original), (accepted, tasks) in zip(initial.items(), groups.items()):
        for retry in range(9):
            require(index < len(attempts), "Missing screening row")
            r = attempts[index]
            index += 1
            expected = original if retry == 0 else replant(original, retry)
            require(
                r["family"] == base
                and r["attempt"] == retry
                and r["candidate"] == expected[0].family,
                "Unexpected layout retry",
            )
            if not r["reasons"]:
                require(
                    r["candidate"] == accepted and expected == tasks,
                    "Accepted task differs from fixed-seed design",
                )
                break
        else:
            raise ValueError("Missing accepted attempt")
    require(index == len(attempts), "Unmatched screening attempts")
