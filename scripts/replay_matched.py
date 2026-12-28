"""Independently replay a prespecified sample of the assembled training set."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from time import perf_counter

from colors.matched import NAME, REPEATS, settled_scenes, train_groups, _attempts
from colors.playback import replay_demo
from colors.protocol import require
from colors.station import canonical, digest
from scripts.collect_matched import _init
from scripts.pack_matched import block_key


def panel():
    """Cover all instructions, demo indices, retries and every adjusted trajectory."""
    groups = train_groups()
    selected = {(i, (17 * i + 1) % REPEATS) for i in range(len(groups))}
    require(
        len(selected) == 120 and len({d for i, d in selected}) == REPEATS,
        "Incomplete replay panel",
    )
    settled = settled_scenes()
    selected.update(
        (i, j)
        for i, group in enumerate(groups)
        for j, task in enumerate(group)
        if task.family in settled
    )
    layouts = {block_key(groups[i][j]) for i, j in selected}
    missing = set(_attempts()) - layouts
    for tid, demos in enumerate(groups):
        for di, task in enumerate(demos):
            key = block_key(task)
            if key in missing:
                selected.add((tid, di))
                missing.remove(key)
    require(not missing, "Uncovered resampled scenes")
    return sorted(selected)


def replay(pair, *, root, pixels):
    tid, di = pair
    row = replay_demo(NAME, tid, di, root=root, pixels=pixels)
    n = (
        0
        if pixels == "none"
        else 6
        if pixels == "checkpoints"
        else 402
        if di == 0
        else 22
    )
    require(row["cameras"]["frames"] == n, "Wrong replay camera count")
    return row


def run(args):
    plan = panel()
    require(1 <= args.workers <= 4, "Expected one to four workers")
    if args.limit is not None:
        require(0 < args.limit <= len(plan), "Bad replay limit")
        plan = plan[: args.limit]
    first = perf_counter()
    args.report.parent.mkdir(parents=True, exist_ok=True)
    worker = partial(replay, root=args.root, pixels=args.pixels)
    rows = []
    with ProcessPoolExecutor(args.workers, initializer=_init) as pool:
        for r in pool.map(worker, plan):
            rows.append(r)
            if len(rows) % 5 == 0:
                print(
                    f"{perf_counter() - first:.1f}s {len(rows)}/{len(plan)}", flush=True
                )
    stats = dict(
        episodes=len(rows),
        instructions=len({r["task_id"] for r in rows}),
        demo_indices=len({r["demo_id"] for r in rows}),
        controls=sum(r["steps"] for r in rows),
        successful=sum(r["strict"] and r["first_correct"] for r in rows),
        state_matches=sum(r["simulator_match"] and r["proprio_match"] for r in rows),
        max_state_error=max(r["max_simulator_error"] for r in rows),
        frames=sum(r["cameras"]["frames"] for r in rows),
        identical=sum(r["cameras"]["identical"] for r in rows),
        mode=args.pixels,
        plan=digest(plan),
        complete=args.limit is None,
    )
    args.report.write_text(
        canonical(dict(summary=stats, replays=rows)) + "\n", encoding="utf8"
    )
    print(canonical(stats))
    require(
        stats["episodes"] == stats["successful"] == stats["state_matches"],
        "Physical replay divergence",
    )
    if args.exact_pixels:
        require(stats["frames"] == stats["identical"], "Camera replay divergence")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    p.add_argument(
        "--pixels", choices=("none", "checkpoints", "all"), default="checkpoints"
    )
    p.add_argument("--exact-pixels", action="store_true")
    p.add_argument("--limit", type=int)
    p.add_argument("--workers", type=int, default=1)
    run(p.parse_args())
