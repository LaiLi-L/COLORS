"""Re-measure a frozen test grid on another renderer, without changing its tasks."""

from collections import Counter
from pathlib import Path
from statistics import mean
from math import isfinite
from importlib.metadata import version
import platform
import json
from .eligibility import load_frozen, issues
from .preflight import images, inspect_design
from .validation import read_manifest
from .protocol import require
from .station import canonical, digest
from .trials import freeze


def profile(sample):
    with sample.make_env() as w:
        w.render()
        from OpenGL.GL import glGetString, GL_RENDERER, GL_VERSION

        renderer = glGetString(GL_RENDERER).decode()
        version_gl = glGetString(GL_VERSION).decode()
    return dict(
        system=platform.system(),
        cpu=platform.machine(),
        python=platform.python_version(),
        renderer=renderer,
        opengl=version_gl,
        versions={
            k: version(k)
            for k in ("mujoco", "robosuite", "numpy", "opencv-python", "scipy")
        },
    )


def immutable(path, data):
    if path.exists():
        require(path.read_text() == data, "Refusing to replace a renderer audit")
    else:
        with path.open("x", encoding="utf8", newline="\n") as f:
            f.write(data)


def remeasure(source, out, limit=None):
    """Rebinding is all or nothing. Ineligible groups stay in the diagnostic report."""
    source, out = Path(source), Path(out)
    require(source.resolve() != out.resolve(), "Use a new output directory")
    tasks = load_frozen(source)
    header, _ = read_manifest(source)
    cfg = header["config"]
    references = list(
        map(json.loads, (source / "measurements.jsonl").read_text().splitlines())
    )
    groups, _ = inspect_design(tasks, cfg["fold"], cfg["layouts"])
    out.mkdir(parents=True, exist_ok=True)
    candidate = out / "measurements"
    candidate.mkdir(exist_ok=True)
    stamp = dict(
        manifest=header["manifest_digest"],
        source_pixels=digest(references),
        host=profile(tasks[0]),
        protocol=header["protocol"],
    )
    immutable(out / "source.json", canonical(stamp))
    measured = []
    attempts = []
    new = 0
    for i, (family, group) in enumerate(groups.items()):
        file = candidate / (family + ".json")
        if not file.exists():
            if limit and new >= limit:
                break
            data = images(group, candidate)
            stage = file.with_suffix(".tmp")
            stage.write_text(canonical(data))
            stage.replace(file)
            new += 1
        rows = json.loads(file.read_text())
        reasons = issues(group, rows)
        attempts.append(dict(family=family, reasons=reasons))
        measured.extend(rows)
        if i % 10 == 0 or reasons:
            print(i + 1, len(groups), family, reasons, flush=True)
    require(len(measured) > 0, "Empty screen")
    errors = [
        abs(a["delta_e76"] - b["delta_e76"])
        for a, b in zip(references, measured)
        if b["delta_e76"] is not None and isfinite(b["delta_e76"])
    ]
    n = len(attempts)
    bad = [r for r in attempts if r["reasons"]]
    ready = n == len(groups) and not bad
    summary = dict(
        **stamp,
        observations_digest=digest(measured),
        families=n,
        expected=len(groups),
        complete=n == len(groups),
        eligible=n - len(bad),
        rejected=bad,
        rejection_counts=Counter(k for row in bad for k in row["reasons"]),
        pixel_identical=sum(
            a["image_digest"] == b["image_digest"] for a, b in zip(references, measured)
        ),
        images=len(measured),
        absolute_delta_e_change=dict(
            n=len(errors),
            mean=mean(errors) if errors else None,
            maximum=max(errors, default=None),
        ),
        certified=ready,
    )
    if ready:
        root = freeze(out / "certified", tasks, "frozen", cfg)
        immutable(
            root / "eligibility.jsonl", (source / "eligibility.jsonl").read_text()
        )
        immutable(
            root / "measurements.jsonl", "".join(canonical(r) + "\n" for r in measured)
        )
        certificate = json.loads((source / "certificate.json").read_text())
        certificate["renderer_audit"] = stamp
        certificate["observations_digest"] = digest(measured)
        immutable(root / "certificate.json", json.dumps(certificate, indent=2))
        require(load_frozen(root) == tasks, "Renderer transfer changed tasks")
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False))
    print(
        {
            k: summary[k]
            for k in (
                "images",
                "families",
                "eligible",
                "pixel_identical",
                "absolute_delta_e_change",
                "certified",
            )
        }
    )
    return summary
