"""Count complete scene, HDF5, action replay and camera receipts for a local collection."""

import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np

from colors.archive import file_hash
from colors.catalog import describe
from colors.classic_data import (
    ClassicTraining,
    _receipt,
    groups,
    shard_count,
    shard_name,
)
from colors.protocol import require
from colors.station import digest
from colors.training_design import COPIES, CUBES, VERSION, SINGLE_TARGET, scenes
from scripts.check_classic_cameras import (
    panel,
    representative,
    validate as validate_cameras,
)
from scripts.classic_sampling import DESIGN, base_sample, plan_digest, retry_case
from scripts.check_classic_fixtures import validate as validate_fixtures
from scripts.check_classic_visibility import validate as validate_visibility
from scripts.check_classic_windows import validate as validate_windows
from scripts.pack_classic import accept_record
from scripts.replay_classic import validate as validate_replay


def read(path):
    return json.loads(path.read_bytes())


def quantiles(values):
    if not values:
        return None
    return dict(
        zip(
            ("min", "p50", "p95", "max"),
            map(float, np.percentile(values, [0, 50, 95, 100])),
            strict=True,
        )
    )


def summary(root, name, *, full=False, sampled=False):
    certify = full or sampled
    ds = ClassicTraining(name, root / "packed")
    counts = Counter()
    layout_tries = Counter()
    slow = Counter()
    prefixes = Counter()
    closures = Counter()
    axes = Counter()
    xys = []
    drift = []
    group_hashes = []
    initial = []
    replays = []
    camera_rows = []
    fixture_rows = []
    visual_rows = []
    visual_issues = Counter()
    response = []
    window_rows = []
    differences = []
    seen_ids = set()
    panel_refs = set(panel(name))
    camera_required = set(representative(name)) if sampled else panel_refs
    replay_tasks = Counter()
    for number in range(shard_count(name)):
        block = groups(name, number)
        manifest = None
        filename = shard_name(name, number)
        if (ds.root / name / filename).with_suffix(".json").exists():
            path, manifest = _receipt(ds.root, name, number)
            if certify:
                require(manifest["sha256"] == file_hash(path), "HDF5 changed")
            counts.update(
                shards=1,
                packed=manifest["episodes"],
                views=manifest["views"],
                packed_steps=manifest["steps"],
                bytes=manifest["bytes"],
            )
            group_hashes.append(manifest["sha256"])
        sources = []
        for scene in block:
            file = root / "physics" / name / (scene.key + ".json")
            if not file.is_file():
                require(manifest is None, "Missing source")
                continue
            rec = read(file)
            sources.append(accept_record(rec, scene))
            layout_tries[rec["attempt"]] += 1
            slow["conservative" if rec["slow"] else "variable"] += 1
            axes[scene.axis] += 1
            counts.update(resets=1, accepted=len(scene.refs))
            for row in rec["rows"]:
                require(
                    row["strict"]
                    and row["first"]
                    and all(x["passed"] for x in row["stages"])
                    and row["episode"] not in seen_ids,
                    "Unaccepted or repeated episode",
                )
                seen_ids.add(row["episode"])
                counts.update(
                    steps=row["n"], active=row["active"], grasps=len(row["stages"])
                )
                if name in SINGLE_TARGET:
                    counts.update(
                        collection_contact_demos=1,
                        collection_contact_steps=row["contacts"]["steps"],
                    )
                prefixes[row["active"]] += 1
                for stage in row["stages"]:
                    closures[stage["close"] % 200] += 1
                    drift.append(stage["drift_mm"])
                    xys.append(stage["xy_mm"])
            if manifest is None:
                continue
            base = base_sample(scene)
            retry = retry_case(scene, manifest)
            expanded = (root / "replay" / "expanded" / name / f"{number:03d}").is_file()
            must = full or base or retry or expanded
            require(
                bool(rec["rejected"]) == retry
                and rec["attempt"] == manifest["attempts"][block.index(scene)]
                and rec["slow"] == manifest["slow"][block.index(scene)],
                "Retry metadata changed",
            )
            size = len(scene.refs)
            counts.update(
                replay_base=size * base,
                replay_retries=size * retry,
                replay_expanded=size * expanded,
                replay_required=size * must,
            )
            evidence = root / "replay" / name / (scene.key + ".json")
            if evidence.is_file():
                replay = read(evidence)
                episodes, steps = validate_replay(replay, scene, manifest)
                replay_tasks.update(tid for tid, _ in scene.refs)
                counts.update(
                    replayed=episodes,
                    replay_steps=steps,
                    replay_base_done=episodes * base,
                    replay_retries_done=episodes * retry,
                    replay_required_done=episodes * must,
                )
                replays.extend(replay["rows"])
                if name in SINGLE_TARGET:
                    for original, repeated in zip(
                        rec["rows"], replay["rows"], strict=True
                    ):
                        require(
                            original["contacts"] == repeated["contacts"],
                            "Collection and independent substep observations disagree",
                        )
                        counts.update(
                            contact_demos=1,
                            contact_steps=original["contacts"]["steps"],
                            contact_violations=original["contacts"]["touching"],
                        )
            for tid, did in panel_refs.intersection(scene.refs):
                check = root / "panel" / name / f"{tid:03d}-{did:03d}.json"
                if check.exists():
                    rec = read(check)
                    validate_cameras(rec, ds, tid, did, manifest, False)
                    stats = rec["replay"]["cameras"]
                    changes = stats.get("differences", [])
                    differences.extend(changes)
                    counts.update(
                        camera_demos=1,
                        camera_required_done=int((tid, did) in camera_required),
                        images=stats["frames"],
                        identical_images=stats["identical"],
                        changed_channels=sum(v["channels"] for v in changes),
                        repeat_matches=sum(v["reproduced"] > 0 for v in changes),
                        varying_renders=sum(v["changed"] > 0 for v in changes),
                        absolute_delta=sum(v["total"] for v in changes),
                        gap_matches=rec.get("gaps", {}).get("identical", 0),
                        gaps=rec.get("gaps", {}).get("frames", 0),
                    )
                    camera_rows.append((tid, did, digest(rec)))
        if manifest is None:
            continue
        require(digest(sources) == manifest["source"], "Incorrect scene list")
        fixture_log = (root / "fixtures" / name / filename).with_suffix(".json")
        if fixture_log.is_file():
            scan = read(fixture_log)
            validate_fixtures(scan, manifest)
            fixture_rows.append(scan)
            counts.update(
                fixture_demos=scan["episodes"],
                fixture_samples=scan["samples"],
                fixture_episodes_with_contact=len(scan["affected"]),
            )
        log = (root / "audit" / name / filename).with_suffix(".json")
        if log.is_file():
            a = read(log)
            require(
                a["receipt"] == digest(manifest)
                and a["sha256"] == manifest["sha256"]
                and a["episodes"] == manifest["episodes"]
                and len(a["initial"]) == len(block)
                and [s["scene"] for s in a["initial"]] == [s.key for s in block],
                "Stale archive evidence",
            )
            counts.update(
                checked=a["episodes"],
                dense=a["dense"],
                pairs=a["pairs"],
                destination_pairs=a["destinations"],
                shared_prefix_pairs=a["prefixes"],
            )
            initial.extend(a["initial"])
            windows = (root / "windows" / name / filename).with_suffix(".json")
            if windows.is_file():
                w = read(windows)
                validate_windows(
                    w,
                    manifest,
                    active=a["active"],
                    grasps=sum(a["closes"].values()),
                    hold=name == CUBES,
                )
                response.append(w["min_gripper_motion_mm"])
                window_rows.append(digest(w))
                counts.update(
                    window_episodes=w["episodes"],
                    window_controls=w["active"],
                    windows=w["windows"],
                    valid_labels=w["valid_labels"],
                    masked_labels=w["masked_labels"],
                    closes=w["closes"],
                    releases=w["releases"],
                    saturated=w["saturated"],
                    under_mm_raw=w["under_mm_raw"],
                    intervals_raw=w["intervals_raw"],
                    under_mm_active=w["under_mm_active"],
                    intervals_active=w["intervals_active"],
                )
            visual = (root / "visibility" / name / filename).with_suffix(".json")
            if visual.is_file():
                rows = validate_visibility(
                    name, number, read(visual), manifest, a["initial"]
                )
                visual_rows.extend(rows)
                visual_issues.update(k for row in rows for k in row["issues"])
                counts.update(
                    inspected_resets=len(rows),
                    visible_objects=sum(len(row["photo"]) for row in rows),
                    flagged_resets=sum(bool(row["issues"]) for row in rows),
                    identical_starts=sum(row["peak"] == 0 for row in rows),
                )
    if certify:
        require(
            counts["accepted"]
            == counts["packed"]
            == counts["checked"]
            == counts["fixture_demos"]
            == counts["window_episodes"]
            == ds.demonstrations
            and counts["window_controls"] == counts["active"]
            and counts["closes"] == counts["grasps"]
            and counts["shards"] == shard_count(name)
            and counts["resets"] == counts["inspected_resets"] == len(scenes(name))
            and counts["steps"] == counts["packed_steps"]
            and counts["replay_required_done"] == counts["replay_required"]
            and counts["replay_retries_done"] == counts["replay_retries"]
            and counts["replay_base_done"] == counts["replay_base"]
            and counts["replay_base"] * 10 == counts["accepted"]
            and len(replay_tasks) == ds.n_tasks
            and (
                not full
                or (
                    counts["replay_steps"] == counts["steps"]
                    and counts["replayed"] == counts["accepted"]
                )
            )
            and counts["camera_required_done"] == len(camera_required)
            and counts["gaps"] == 6,
            "Incomplete certification",
        )
        require(
            len({(r["desk"], r["wrist"]) for r in initial}) == len(initial),
            "Duplicate paired camera reset",
        )
    stats = {
        key: counts[key]
        for key in (
            "accepted",
            "steps",
            "active",
            "grasps",
            "resets",
            "packed",
            "packed_steps",
            "shards",
            "bytes",
            "views",
            "checked",
            "dense",
            "pairs",
            "destination_pairs",
            "shared_prefix_pairs",
            "replayed",
            "replay_steps",
            "replay_base",
            "replay_base_done",
            "replay_retries",
            "replay_retries_done",
            "replay_expanded",
            "replay_required",
            "replay_required_done",
            "collection_contact_demos",
            "collection_contact_steps",
            "camera_required_done",
            "camera_demos",
            "images",
            "identical_images",
            "changed_channels",
            "absolute_delta",
            "varying_renders",
            "repeat_matches",
            "gaps",
            "gap_matches",
            "inspected_resets",
            "visible_objects",
            "flagged_resets",
            "identical_starts",
            "contact_demos",
            "contact_steps",
            "contact_violations",
            "fixture_demos",
            "fixture_samples",
            "fixture_episodes_with_contact",
            "window_episodes",
            "window_controls",
            "windows",
            "valid_labels",
            "masked_labels",
            "closes",
            "releases",
            "saturated",
            "under_mm_raw",
            "intervals_raw",
            "under_mm_active",
            "intervals_active",
        )
    }
    return dict(
        suite=name,
        title=describe(name).title,
        tasks=ds.n_tasks,
        per_task=ds.demos_per_task,
        scheduled=ds.demonstrations,
        camera_target=len(camera_required),
        replayed_per_task=dict(sorted(replay_tasks.items())),
        peak_rgb_delta=max((v["maximum"] for v in differences), default=0),
        peak_differing_channels=max((v["channels"] for v in differences), default=0),
        peak_repeat_delta=max((v["spread"] for v in differences), default=0),
        progress=stats,
        scene_axis=dict(axes),
        accepted_attempt=dict(sorted(layout_tries.items())),
        motion=dict(slow),
        active_steps=dict(sorted(prefixes.items())),
        close_tick=dict(sorted(closures.items())),
        closure_xy_mm=quantiles(xys),
        drift_mm=quantiles(drift),
        unique_resets={
            k: len({r[k] for r in initial}) for k in ("desk", "wrist", "state")
        },
        replay_max_error=max(
            (max(x["max_simulator_error"], x["max_proprio_error"]) for x in replays),
            default=None,
        ),
        peak_arena=max((x["peak_arena"] for x in replays), default=None),
        warnings=sum(x["simulator_warnings"] for x in replays),
        files_digest=digest(group_hashes),
        fixture_digest=digest(fixture_rows),
        fixture_peak_pose_error_m=max(
            (r["max_error_m"] for r in fixture_rows), default=None
        ),
        replay_digest=digest(replays),
        camera_digest=digest(sorted(camera_rows)),
        min_gripper_motion_mm=min(response, default=None),
        windows_digest=digest(window_rows),
        visibility=dict(
            pixels=quantiles([r["pixels"] for r in visual_rows]),
            visible_fraction=quantiles([r["visible"] for r in visual_rows]),
            delta_e76=quantiles([v for r in visual_rows for v in r["distances"]]),
            signed_lightness=quantiles(
                [v for r in visual_rows for v in r["signed_lightness"]]
            ),
            peak_rgb_delta=max((r["peak"] for r in visual_rows), default=0),
            issues=dict(visual_issues),
            digest=digest(visual_rows),
        ),
    )


def report(root, *, full=False, sampled=False):
    require(not (full and sampled), "Choose one replay coverage level")
    rows = [summary(root, n, full=full, sampled=sampled) for n in COPIES]
    total = Counter()
    for row in rows:
        total.update(row["progress"])
    totals = {key: total[key] for key in rows[0]["progress"]}
    if full or sampled:
        require(
            totals["accepted"] == 14520
            and totals["steps"] == 5064000
            and totals["shards"] == 208
            and totals["dense"] == 448
            and totals["views"] == 1106680
            and (
                sampled
                or (totals["images"] == 239872 and totals["camera_demos"] == 896)
            )
            and totals["replay_base_done"] == 1452
            and totals["camera_required_done"] == sum(s["camera_target"] for s in rows)
            and totals["gaps"] == 30
            and totals["inspected_resets"] == 4300
            and totals["visible_objects"] == 16200
            and totals["collection_contact_demos"] == 8760
            and totals["collection_contact_steps"] == 43800000
            and totals["contact_demos"]
            == sum(
                r["progress"]["replayed"] for r in rows if r["suite"] in SINGLE_TARGET
            )
            and totals["contact_steps"] == 5000 * totals["contact_demos"]
            and totals["contact_violations"] == 0
            and totals["fixture_demos"] == 14520
            and totals["fixture_samples"] == 5078520
            and totals["fixture_episodes_with_contact"] == 0
            and totals["closes"] == 25320
            and totals["releases"] == 22320,
            "Unexpected campaign totals",
        )
    return dict(
        version=VERSION,
        coverage_complete=full,
        sampled_complete=sampled,
        replay_design=DESIGN,
        replay_plan_digest=plan_digest(),
        visibility_passed=(totals["flagged_resets"] == 0)
        if totals["inspected_resets"]
        else None,
        first_render_identical=totals["images"] == totals["identical_images"]
        if totals["images"]
        else None,
        peak_rgb_delta=max(row["peak_rgb_delta"] for row in rows),
        scheduled=sum(s["scheduled"] for s in rows),
        progress=totals,
        suites=rows,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--report", type=Path)
    p.add_argument(
        "--full",
        action="store_true",
        help="Check file hashes and require complete evidence",
    )
    p.add_argument(
        "--sampled",
        action="store_true",
        help="Certify a full archive with stratified replay and a representative camera panel",
    )
    args = p.parse_args()
    result = report(args.root, full=args.full, sampled=args.sampled)
    print(
        "Suite                             planned accepted packed checked replayed  images"
    )
    for s in result["suites"]:
        r = s["progress"]
        print(
            f"{s['title']:34} {s['scheduled']:6} {r['accepted']:8} {r['packed']:6} {r['checked']:7} {r['replayed']:8} {r['images']:7}"
        )
    print(json.dumps(result["progress"]))
    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=args.report.parent) as tmp:
            dest = Path(tmp) / args.report.name
            dest.write_text(
                json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8"
            )
            dest.replace(args.report)


if __name__ == "__main__":
    main()
