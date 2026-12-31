"""Publish the reviewed, fixed-denominator results on the static project page."""

import argparse
import json
from pathlib import Path

from colors.assessment import evaluation_plan
from colors.catalog import describe
from colors.station import digest
from colors.leaderboard import PUBLISHED_EDITIONS, SCHEMA, denominators, load_card, validate_submission
from colors.protocol import require
from colors.training_protocol import PROTOCOLS, SOURCES, training_plan

ROOT = Path(__file__).resolve().parents[1]
VERIFIED = ROOT / "leaderboard" / "verified"
OUTPUT = ROOT / "docs" / "leaderboard-data.js"


def ranked(rows):
    """Competition ranks. Sorting tied rows by name affects display only."""
    tracks, issues, evidence = {}, set(), set()
    for row in rows:
        validate_submission(row, reviewed=True)
        key = row["suite"], row["edition"], row["protocol"]
        require(
            row["issue"] not in issues and row["results"] not in evidence,
            "Repeated issue or evaluation",
        )
        issues.add(row["issue"])
        evidence.add(row["results"])
        cohort = tracks.setdefault(key, {})
        require(row["policy"] not in cohort, "Policy already ranked in this track")
        cohort[row["policy"]] = row
    ordered = []
    for key, cohort in sorted(tracks.items()):
        last, rank = None, 0
        for i, row in enumerate(
            sorted(
                cohort.values(),
                key=lambda r: (
                    -r["primary"],
                    r["model"].casefold(),
                    r["team"].casefold(),
                    r["issue"],
                ),
            ),
            1,
        ):
            if row["primary"] != last:
                rank, last = i, row["primary"]
            ordered.append(dict(row, rank=rank))
    return ordered


def board_data(folder=VERIFIED):
    """Construct denominators from the evaluation registry, never from issue text."""
    folder = Path(folder)
    require(
        folder.is_dir() and folder.resolve() == folder.absolute(),
        "Missing verified result directory",
    )
    editions = PUBLISHED_EDITIONS
    entries = []
    for file in sorted(folder.glob("*.json")):
        row = load_card(file, reviewed=True)
        require(
            file.name == f"{row['issue']}.json", "Result filename must match its issue"
        )
        require(
            row["edition"] in editions,
            "Unreleased data edition in the public leaderboard",
        )
        entries.append(row)
    suites = []
    for name in SOURCES:
        counts = denominators(name)
        plans = {}
        for edition in editions:
            plans[edition] = {}
            for protocol in PROTOCOLS:
                p = training_plan(name, protocol, edition=edition)
                m = p.manifest()
                plans[edition][protocol] = dict(
                    checksum=p.checksum,
                    kept=m["kept"],
                    removed=m["available"] - m["kept"],
                    groups=m["kept_groups"],
                )
        suites.append(
            dict(
                name=name,
                title=describe(name).title,
                roster=digest([c.record() for c in evaluation_plan(name)]),
                primary=counts[0][1],
                control=counts[1][1],
                plans=plans,
            )
        )
    return dict(
        schema=SCHEMA,
        editions=editions,
        published=editions,
        suites=suites,
        results=ranked(entries),
    )


def javascript(data):
    return (
        "const COLORS_BOARD = "
        + json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
        + ";\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="compare the current asset without rewriting it",
    )
    args = parser.parse_args()
    payload = javascript(board_data())
    if args.check:
        require(OUTPUT.read_text("utf8") == payload, "Rebuild the reviewed result list")
    else:
        OUTPUT.write_text(payload, encoding="utf8", newline="\n")


if __name__ == "__main__":
    main()
