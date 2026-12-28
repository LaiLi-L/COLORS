"""Build the pinned range checksums for resumable release downloads."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from colors.fetch import BLOCK_BYTES, INDEX, MATCHED_INDEX, RESOURCES
from colors.protocol import require


def block_hashes(path, row, size=BLOCK_BYTES):
    require(path.stat().st_size == row["bytes"], f"Wrong size for {path.name}")
    checksum = sha256()
    blocks = []
    with path.open("rb") as f:
        for block in iter(lambda: f.read(size), b""):
            checksum.update(block)
            blocks.append(sha256(block).hexdigest())
    require(checksum.hexdigest() == row["sha256"], f"Bad digest for {path.name}")
    return blocks


def build(data, *, matched=False):
    result = {}
    for name in (MATCHED_INDEX,) if matched else ("index.json", INDEX):
        source = (data / name).read_text(encoding="utf8")
        require(
            source == (RESOURCES / name).read_text(encoding="utf8"), f"Different {name}"
        )
        for row in json.loads(source)["files"]:
            file = row["file"]
            require(Path(file).name == file and file not in result, "Invalid filename")
            result[file] = block_hashes(data / file, row)
    return dict(block_bytes=BLOCK_BYTES, files=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument(
        "--matched",
        action="store_true",
        help="Index the Primitives-Contrasts data release",
    )
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    content = (
        json.dumps(build(args.data, matched=args.matched), indent=2, sort_keys=True)
        + "\n"
    )
    target = RESOURCES / ("matched-ranges.json" if args.matched else "ranges.json")
    if args.check:
        require(target.read_text(encoding="utf8") == content, "Stale download index")
    else:
        target.write_text(content, encoding="utf8", newline="\n")
    print("Checked" if args.check else "Wrote", target.name)
