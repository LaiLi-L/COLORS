"""P3 with separate physical execution for each policy, layout and sentence."""

from collections import defaultdict
from dataclasses import replace
import gzip
import json
from pathlib import Path
from statistics import mean

from .archive import file_hash
from .coding import lock
from .corpus import layout_key
from .order_trials import record_order
from .protocol import require, order_split
from .sequence import clause, language, grade_sequence, orders, partner, parity, ROLES
from .station import digest, canonical, HORIZON
from .trials import freeze
from .validation import check_trace, read_manifest

VERSION = "order-language-0.1"
POLICIES = ("syntax", "mention")
TEMPLATES = ("direct", "reversed-mention")
LAYOUTS = 3


def parse(sentence, policy="syntax"):
    """Only the complete English string reaches either order-selection rule."""
    require(
        policy in POLICIES and isinstance(sentence, str),
        "Unknown order policy or sentence",
    )
    chunks = {role: clause(role) for role in ROLES}
    require(
        all(sentence.count(c) == 1 for c in chunks.values()),
        "Missing or repeated clause",
    )
    mentioned = "".join(sorted(ROLES, key=lambda r: sentence.index(chunks[r])))
    if language(mentioned, "direct") == sentence:
        return mentioned
    actual = partner(mentioned)
    require(
        language(actual, "reversed-mention") == sentence,
        "Unsupported instruction grammar",
    )
    return actual if policy == "syntax" else mentioned


def suite(fold=0, split="eval", template="direct"):
    """Matched evaluation families are reused across both parity labels."""
    require(
        type(fold) is int
        and fold in (0, 1)
        and split in ("train", "val", "eval", "id", "test")
        and template in TEMPLATES,
        "Invalid P3 configuration",
    )
    if split in ("train", "val"):
        require(
            template == "direct",
            "Only direct training and validation instructions are registered",
        )
        return tuple(orders(fold=fold, scope=f"p3-language-f{fold}", partition=split))
    return tuple(
        t
        for i in range(LAYOUTS)
        for t in orders(fold=fold, scope="p3-language", template=template, layout=i)
        if split == "eval" or t.split == split
    )


def plan():
    groups = order_split()
    datasets = {}
    for f in range(2):
        for split in ("train", "val"):
            ts = suite(f, split)
            require(
                len(ts) == 12 and {t.order for t in ts} == set(groups[f]),
                "Wrong P3 partition",
            )
            datasets[f"fold{f}-{split}"] = ("syntax", ts)
    for template in TEMPLATES:
        ts = suite(template=template)
        opposite = {t.episode_id: t for t in suite(fold=1, template=template)}
        require(
            all(
                replace(t, split="test" if t.split == "id" else "id")
                == opposite[t.episode_id]
                for t in ts
            ),
            "Different scenes across parity rotations",
        )
        for pol in POLICIES:
            datasets[f"{pol}-{template}"] = (pol, ts)
    owners, layouts = {}, {}
    for name, (_, ts) in datasets.items():
        label = name if name.startswith("fold") else "eval"
        for t in ts:
            key = layout_key(t.record())
            require(
                parse(t.language) == t.order
                and owners.setdefault(key, t.family) == t.family
                and layouts.setdefault(t.family, (label, key, t.objects, t.bindings))
                == (label, key, t.objects, t.bindings),
                "Order layout, split or role mismatch",
            )
    require(len(layouts) == len(owners) == 4 + LAYOUTS, "Order partition overlap")
    return datasets


def freeze_study(root):
    study = plan()
    report = {}
    for group, (pol, ts) in study.items():
        folder = root / group
        config = dict(
            suite=VERSION,
            seed=43,
            layouts=LAYOUTS if not group.startswith("fold") else 1,
            group=group,
            movement="privileged-panda",
            order_input="raw_instruction",
        )
        freeze(folder, ts, pol, config)
        h, _ = read_manifest(folder)
        report[group] = dict(manifest=h["manifest_digest"], n=len(ts), policy=pol)
    lock(root / "plan.json", canonical(dict(protocol=VERSION, groups=report)) + "\n")
    return study


def execute(root, *, limit=None, stop_file=None):
    root = Path(root)
    study = freeze_study(root)
    require(limit is None or type(limit) is int and limit > 0, "Invalid episode limit")
    completed = 0
    for name, (pol, ts) in study.items():
        folder = root / name
        for i, t in enumerate(ts):
            if (stop_file and Path(stop_file).is_file()) or (
                limit and completed >= limit
            ):
                print("Paused", completed, flush=True)
                return None
            order = parse(t.language, pol)
            path = folder / t.episode_id
            if path.exists():
                meta = json.loads((path / "result.json").read_text())
                require(
                    meta["task_digest"] == digest(t.record())
                    and meta["executed_order"] == order,
                    "Stale order checkpoint",
                )
                continue
            meta = record_order(folder, t, order)
            completed += 1
            print(
                name,
                i + 1,
                len(ts),
                t.order,
                order,
                meta["score"]["done"],
                meta["score"]["strict"],
                flush=True,
            )
    return analyze(root, stop_file=stop_file)


def checked(folder, t, pol):
    path = folder / t.episode_id
    meta = json.loads((path / "result.json").read_text())
    expected = {"initial.png", "states.json.gz", "trace.npz"} | {
        f"after-{i}.png" for i in range(1, 5)
    }
    require(
        meta["task_digest"] == digest(t.record())
        and meta["executed_order"] == parse(t.language, pol)
        and set(meta["files"]) == expected
        and all(file_hash(path / k) == v for k, v in meta["files"].items()),
        "Changed P3 episode",
    )
    with gzip.open(path / "states.json.gz", "rt", encoding="utf8") as stream:
        frames = json.load(stream)
    check_trace(t.record(), path, meta, frames, 4 * HORIZON)
    verdict = grade_sequence(t.record(), frames)
    require(canonical(verdict) == canonical(meta["score"]), "P3 stored score changed")
    return dict(
        **verdict,
        order=t.order,
        selected=meta["executed_order"],
        template=t.template,
        family=t.family,
        language=t.language,
        split=t.split,
        policy=pol,
        trace=meta["physics"],
        reset=meta["initial_physics"],
        first_image=meta["files"]["initial.png"],
        end_image=meta["files"]["after-4.png"],
        receipt=file_hash(path / "result.json"),
    )


def totals(rows):
    require(rows, "Empty P3 group")
    count = {
        k: sum(r[k] for r in rows)
        for k in ("first_correct", "final", "process", "strict", "masked")
    }
    return dict(
        n=len(rows),
        **count,
        masked_given_final=count["masked"] / count["final"] if count["final"] else None,
        mean_prefix=mean(r["prefix"] for r in rows),
        mean_valid=mean(r["valid_fraction"] for r in rows),
        commanded_order_completed=sum(r["selected"] == r["done"] for r in rows),
    )


def summarize(rows):
    expected = plan()
    groups = defaultdict(dict)
    resets = {}
    for r in rows:
        name = r["group"]
        k = (r["family"], r["order"])
        ident = (r["reset"], r["first_image"])
        require(
            name in expected
            and k not in groups[name]
            and resets.setdefault(k[0], ident) == ident,
            "Duplicate trial or reset mismatch",
        )
        groups[name][k] = r
    for name, (pol, ts) in expected.items():
        require(
            set(groups[name]) == {(t.family, t.order) for t in ts},
            "Missing P3 episodes",
        )
        for t in ts:
            r = groups[name][t.family, t.order]
            require(
                r["episode_id"] == t.episode_id
                and r["language"] == t.language
                and r["policy"] == pol
                and r["template"] == t.template
                and r["split"] == t.split
                and r["selected"] == parse(t.language, pol)
                and all(
                    type(r[z]) is bool
                    for z in ("first_correct", "strict", "final", "process", "masked")
                )
                and r["strict"] == (r["process"] and r["final"])
                and r["masked"] == (r["final"] and not r["process"]),
                "Mismatched P3 label or outcome",
            )
    require(
        len({v[0] for v in resets.values()})
        == len({v[1] for v in resets.values()})
        == 4 + LAYOUTS,
        "Shared start across independent P3 layouts",
    )
    results = {}
    for name, group in groups.items():
        report = totals(list(group.values()))
        if not name.startswith("fold"):
            pairs = [
                (r, group[fam, partner(order)])
                for (fam, order), r in group.items()
                if not parity(order)
            ]
            report.update(
                adjacent_pairs=len(pairs),
                paired_strict=sum(a["strict"] and b["strict"] for a, b in pairs),
                by_parity={
                    str(i): totals(
                        [r for r in group.values() if parity(r["order"]) == i]
                    )
                    for i in (0, 1)
                },
            )
        results[name] = report
    paired = {}
    for pol in POLICIES:
        a, b = [groups[f"{pol}-{t}"] for t in TEMPLATES]
        paired[pol] = dict(
            n=len(a),
            both_strict=sum(a[k]["strict"] and b[k]["strict"] for k in a),
            both_final=sum(a[k]["final"] and b[k]["final"] for k in a),
            same_motion=sum(a[k]["trace"] == b[k]["trace"] for k in a),
            same_terminal_pixels=sum(a[k]["end_image"] == b[k]["end_image"] for k in a),
            same_completion_order=sum(a[k]["done"] == b[k]["done"] for k in a),
        )
    return dict(
        protocol=VERSION,
        physical_runs=len(rows),
        actions=len(rows) * 4 * HORIZON,
        evaluation_layouts=LAYOUTS,
        demonstrations=48,
        evaluations=len(rows) - 48,
        groups=results,
        paraphrase_pairs=paired,
        scope="Separate resets for each sentence and rule. Prescribed English grammar, privileged motor control. No model training. Same physical evaluations shared between parity rotations.",
    )


def analyze(root, *, stop_file=None):
    root = Path(root)
    rows = []
    registration = json.loads((root / "plan.json").read_text(encoding="utf8"))
    expected = plan()
    require(
        registration["protocol"] == VERSION
        and set(registration["groups"]) == set(expected),
        "Changed P3 study registration",
    )
    for name, (pol, ts) in expected.items():
        folder = root / name
        h, manifest = read_manifest(folder)
        require(
            h["policy"] == pol
            and h["config"]
            == dict(
                suite=VERSION,
                seed=43,
                group=name,
                layouts=1 if name.startswith("fold") else LAYOUTS,
                movement="privileged-panda",
                order_input="raw_instruction",
            )
            and registration["groups"][name]
            == dict(manifest=h["manifest_digest"], n=len(ts), policy=pol)
            and canonical(manifest) == canonical([t.record() for t in ts]),
            "Unregistered P3 run",
        )
        for t in ts:
            if stop_file and Path(stop_file).is_file():
                return None
            rows.append(dict(group=name, **checked(folder, t, pol)))
    summary = summarize(rows)
    raw = "".join(canonical(r) + "\n" for r in rows)
    summary["results_digest"] = digest(raw)
    lock(root / "results.jsonl", raw)
    lock(root / "summary.json", json.dumps(summary, indent=2, allow_nan=False) + "\n")
    print(summary["paraphrase_pairs"], flush=True)
    return summary
