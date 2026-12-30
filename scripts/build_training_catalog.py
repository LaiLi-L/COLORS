"""Build the website download inventory from the same records as the CLI."""

import argparse
import json
from pathlib import Path

from colors import describe, training_files
from colors.classic_data import locate
from colors.matched import NAME
from colors.protocol import require
from colors.training_protocol import SOURCES
from colors.training_paths import suite_stem

OUTPUT = Path(__file__).resolve().parents[1] / "docs" / "training-data.js"


def inventory():
    result = {}
    seen = set()
    for name in SOURCES:
        files = training_files(name)
        tasks = describe(name).splits["train"]
        first = [
            i if name == NAME else locate(name, i, 0)[0] for i in range(tasks)
        ]
        count = sum(f["episodes"] for f in files)
        require(
            count % tasks == 0 and all(0 <= k < len(files) for k in first),
            "Inconsistent training counts or missing first demonstrations",
        )
        for f in files:
            require(f["file"] not in seen, "Repeated demonstration asset")
            seen.add(f["file"])
        result[name] = dict(
            stem=suite_stem(name), demonstrations=count, files=files, firstShard=first
        )
    require(
        len(seen) == 328
        and sum(row["demonstrations"] for row in result.values()) == 20520
        and sum(f["bytes"] for row in result.values() for f in row["files"])
        == 49_346_190_823,
        "Incomplete data edition 1.2",
    )
    return result


def javascript():
    payload = json.dumps(inventory(), sort_keys=True, separators=(",", ":"))
    return "const TRAINING = " + payload + ";\n"


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    if args.check:
        require(OUTPUT.read_text("utf8") == javascript(), "Rebuild the training catalog")
    else:
        OUTPUT.write_text(javascript(), "utf8", newline="\n")
