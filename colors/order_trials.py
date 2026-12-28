"""Execute the 24 physical orderings once each. Counterfactuals re-use those traces explicitly."""

from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import gzip
import json
from .trials import freeze
from .station import canonical, digest, HORIZON
from .sequence import orders, grade_sequence, partner, parity
from .validation import read_manifest, check_trace
from .protocol import require
from .evaluate import horizon


def record_order(root, t, order=None):
    """Dispatch a specified action order, always score the original instruction."""
    import numpy as np
    from PIL import Image
    from .vision import resize
    from .archive import file_hash

    path = root / t.episode_id
    require(not path.exists(), "Order trial already exists")
    with TemporaryDirectory(dir=root, prefix=".pending-") as tmp:
        stage = Path(tmp) / "episode"
        stage.mkdir()
        frames, q, v, actions = [], [], [], []
        with t.make_env() as w:

            def capture():
                frames.append(w.state())
                q.append(w.d.qpos.copy())
                v.append(w.d.qvel.copy())

            capture()
            Image.fromarray(resize(w.render())).save(stage / "initial.png")
            for a in w.actions(order=order):
                actions.append(a)
                w.step(a)
                capture()
                if len(actions) % HORIZON == 0:
                    Image.fromarray(resize(w.render())).save(
                        stage / f"after-{len(actions) // HORIZON}.png"
                    )
        require(len(actions) == horizon(t), "Invalid horizon")
        meta = dict(
            task_digest=digest(t.record()),
            initial_physics=digest([q[0].tolist(), v[0].tolist()]),
            physics=digest([np.asarray(x).tolist() for x in (q, v, actions)]),
            score=grade_sequence(t.record(), frames),
        )
        np.savez_compressed(
            stage / "trace.npz",
            qpos=q,
            qvel=v,
            action=actions,
            time=[s["t"] for s in frames],
        )
        with gzip.open(
            stage / "states.json.gz", "wt", encoding="utf8", compresslevel=4
        ) as f:
            json.dump(frames, f, separators=(",", ":"), allow_nan=False)
        meta["executed_order"] = order or t.order
        meta["files"] = {p.name: file_hash(p) for p in stage.iterdir() if p.is_file()}
        (stage / "result.json").write_text(canonical(meta))
        stage.rename(path)
    return meta


def collect_orders(folder):
    tasks = list(orders())
    root = freeze(
        folder, tasks, "scripted", dict(suite="sequence-0.1", fold=0, layout=0, seed=43)
    )
    for i, t in enumerate(tasks):
        path = root / t.episode_id
        if path.exists():
            require(
                json.loads((path / "result.json").read_text())["task_digest"]
                == digest(t.record()),
                "Mismatched recorded task",
            )
            continue
        meta = record_order(root, t)
        print(
            i + 1, t.order, meta["score"]["done"], meta["score"]["strict"], flush=True
        )
    return score_orders(root, deep=True)


def aggregate(rows):
    by_order = {r["order"]: r for r in rows}
    require(len(by_order) == 24, "Incomplete order set")
    paired = [
        by_order[p]["strict"] and by_order[partner(p)]["strict"]
        for p in by_order
        if not parity(p)
    ]
    final = sum(r["final"] for r in rows)
    missed = sum(r["masked"] for r in rows)
    return dict(
        n=len(rows),
        pairs=len(paired),
        pairs_passed=sum(paired),
        masked_given_final=missed / final if final else None,
        **{
            k: sum(r[k] for r in rows)
            for k in ("first_correct", "final", "process", "strict", "masked")
        },
    )


def score_orders(root, deep=False):
    root = Path(root)
    _, records = read_manifest(root)
    tasks = list(orders())
    require(
        canonical(records) == canonical([t.record() for t in tasks]),
        "Wrong P3 manifest",
    )
    traces = {}
    initial = set()
    pictures = set()
    for t in tasks:
        path = root / t.episode_id
        with gzip.open(path / "states.json.gz", "rt", encoding="utf8") as f:
            frames = json.load(f)
        meta = json.loads((path / "result.json").read_text())
        require(meta["task_digest"] == digest(t.record()), "Wrong source task")
        require(len(frames) == horizon(t) + 1, "Wrong duration")
        if deep:
            check_trace(t.record(), path, meta, frames, horizon(t))
        initial.add(meta["initial_physics"])
        pictures.add((path / "initial.png").read_bytes())
        require(
            canonical(meta["score"]) == canonical(grade_sequence(t.record(), frames)),
            "Score mismatch",
        )
        traces[t.order] = frames
    require(len(initial) == len(pictures) == 1, "Different initial states")
    groups = defaultdict(list)
    for t in tasks:
        for name, source, template in [
            ("scripted", t.order, "direct"),
            ("fixed_ABCD", "ABCD", "direct"),
            ("adjacent_swap", partner(t.order), "direct"),
            ("mention_order", partner(t.order), "reversed-mention"),
            ("permissive", "ABCD", "all"),
            ("partial", "ABCD", "partial"),
        ]:
            program = replace(t, template=template)
            result = grade_sequence(program.record(), traces[source])
            groups[name].append(
                dict(order=t.order, source=source, language=program.language, **result)
            )
    summary = {k: aggregate(rows) for k, rows in groups.items()}
    summary["provenance"] = dict(
        physical_runs=len(traces),
        initial_families=1,
        deep=deep,
        description="All controls are offline re-scores of the same physical trajectories.",
    )
    (root / "summary.json").write_text(json.dumps(summary, indent=2))
    (root / "contrasts.jsonl").write_text(
        "".join(
            canonical({"condition": k, **r}) + "\n"
            for k, rows in groups.items()
            for r in rows
        )
    )
    return summary
