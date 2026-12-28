"""Diagnostic selectors receive perfect instance masks and an oracle motion controller.

Only selection is under test. The language-blind rules never see which object is
the target. They cannot be ranked alongside RGB-only, end-to-end policies.
"""

from collections import Counter
from math import hypot
from pathlib import Path
import json
from .validation import read_manifest
from .station import canonical

RULES = ("leftmost", "brightest", "chroma", "repeat-dark", "first-id", "center")


def select(rule, objects, observed):
    names = sorted(o["name"] for o in objects)
    xs = {o["name"]: o["xy"][0] for o in objects}
    shape = {o["name"]: o["shape"] for o in objects}
    labs = {k: observed[k]["lab"] for k in names}
    if any(lab is None for lab in labs.values()):
        return None
    if rule == "first-id":
        return names[0]
    if rule == "leftmost":
        return min(names, key=xs.get)
    if rule == "center":
        return min(names, key=lambda n: abs(xs[n]))
    if rule == "brightest":
        return max(names, key=lambda n: labs[n][0])
    if rule == "chroma":
        return max(names, key=lambda n: hypot(*labs[n][1:]))
    if rule == "repeat-dark":
        counts = Counter(shape.values())
        chosen = min(shape.values(), key=lambda x: (-counts[x], x))
        return min((n for n in names if shape[n] == chosen), key=lambda n: labs[n][0])
    raise ValueError(f"Unknown selector {rule}")


def diagnostic(root, partial=False):
    root = Path(root)
    _, tasks = read_manifest(root)
    rows = []
    for task in tasks:
        path = root / task["episode_id"] / "result.json"
        if not path.exists() and partial:
            continue
        obs = json.loads(path.read_text(encoding="utf8"))["objects"]
        choices = {k: select(k, task["objects"], obs) for k in RULES}
        rows.append(
            dict(
                episode_id=task["episode_id"],
                family=task["family"],
                choices=choices,
                truth=task["target"],
                cell=task["cell"],
            )
        )
    out = dict(
        n=len(rows),
        planned=len(tasks),
        correct={k: sum(r["choices"][k] == r["truth"] for r in rows) for k in RULES},
    )
    if not partial:
        (root / "selector_results.jsonl").write_text(
            "".join(canonical(r) + "\n" for r in rows), encoding="utf8"
        )
        (root / "selectors.json").write_text(json.dumps(out, indent=2), encoding="utf8")
    return out
