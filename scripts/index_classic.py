"""Bind the finished training plan, verified HDF5 files and the offline reader."""

import argparse
import json
from pathlib import Path

from colors.archive import file_hash
from scripts.classic_sampling import DESIGN, plan_digest
from colors.classic_data import INDEX, _receipt, public_receipt, shard_count
from colors.protocol import require
from colors.station import canonical, digest
from colors.training_design import COPIES, VERSION, planned_tasks, read_plan


def suite_files(root, name, plan, summary):
    files = []
    for number in range(shard_count(name)):
        path, row = _receipt(root, name, number)
        require(
            file_hash(path) == row["sha256"], f"Shard changed since audit: {path.name}"
        )
        files.append(public_receipt(row))
    require(
        summary["suite"] == name
        and summary["replay_max_error"] == 0
        and summary["warnings"] == 0
        and summary["files_digest"] == digest([r["sha256"] for r in files])
        and plan["suites"][name]["attempts"]
        == [a for r in files for a in r["attempts"]]
        and sum(r["episodes"] for r in files)
        == summary["scheduled"]
        == sum(1 for _ in planned_tasks(plan, name)),
        f"Different training plan, files or replay evidence for {name}",
    )
    return files


def coverage(report):
    """Require complete mandatory checks without equating sampling with full replay."""
    if bool(report.get("coverage_complete")) == bool(report.get("sampled_complete")):
        return False
    p = report["progress"]
    if report["coverage_complete"]:
        return (
            p["replayed"] == p["accepted"] == 14520
            and p["replay_steps"] == p["steps"] == 5064000
        )
    return (
        report["replay_design"] == DESIGN
        and report["replay_plan_digest"] == plan_digest()
        and p["accepted"]
        == p["packed"]
        == p["checked"]
        == p["window_episodes"]
        == p["fixture_demos"]
        == 14520
        and p["fixture_episodes_with_contact"] == p["contact_violations"] == 0
        and p["replay_base"] == p["replay_base_done"] == 1452
        and p["replay_retries"] == p["replay_retries_done"]
        and p["replayed"] >= p["replay_required"] == p["replay_required_done"] >= 1452
        and p["camera_required_done"]
        == sum(s["camera_target"] for s in report["suites"])
        and all(len(s["replayed_per_task"]) == s["tasks"] for s in report["suites"])
    )


def index(root, plan, report):
    require(
        report["version"] == VERSION
        and coverage(report)
        and report["visibility_passed"] is True
        and report["progress"]["gap_matches"] == report["progress"]["gaps"]
        and report["peak_rgb_delta"] <= 1
        and all(s["visibility"]["peak_rgb_delta"] <= 1 for s in report["suites"]),
        "Complete physical, visual and window checks before indexing",
    )
    files = []
    for name, summary in zip(COPIES, report["suites"], strict=True):
        files.extend(suite_files(root, name, plan, summary))
    return dict(
        dataset=VERSION,
        plan=plan["checksum"],
        files=files,
        digest=digest(files),
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "plan", "report", "out"):
        p.add_argument("--" + key, required=True, type=Path)
    args = p.parse_args()
    data = index(args.root, read_plan(args.plan), json.loads(args.report.read_bytes()))
    args.out.mkdir(parents=True, exist_ok=True)
    dest = args.out / INDEX
    text = canonical(data) + "\n"
    if dest.exists():
        require(
            dest.read_text("utf8") == text,
            "An index for different files already exists",
        )
    else:
        with dest.open("x", encoding="utf8", newline="\n") as f:
            f.write(text)
    print(
        f"{len(data['files'])} files, {sum(r['episodes'] for r in data['files'])} demonstrations, {data['digest']}"
    )


if __name__ == "__main__":
    main()
