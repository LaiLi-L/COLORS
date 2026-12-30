"""Verify the hashes and headers of complete 1.2 training collections offline."""

import argparse
from pathlib import Path

import colors
from colors.matched import NAME as MATCHED
from colors.matched_tray import VERSION as TRAY_VERSION
from colors.training_design import COPIES


def check(train, *, on_file=None):
    """Check one file at a time, including shards with multiple instructions."""
    if train.name == MATCHED and not train.revised_tray:
        raise ValueError(
            f"Expected {TRAY_VERSION} under --root. For an existing Contrasts "
            "download, pass its folder as --original-root and the update as --root."
        )
    files = {}
    for ref in train.refs():
        path, group = train.location(*ref)
        if path not in files:
            files[path] = (ref, set())
        groups = files[path][1]
        if group in groups:
            raise ValueError(f"Duplicate demonstration in {path.name}: {group}")
        groups.add(group)
    if not files or sum(len(groups) for _, groups in files.values()) != train.demonstrations:
        raise ValueError("Incomplete training file mapping")
    total = 0
    for i, (path, (ref, _)) in enumerate(files.items(), 1):
        if on_file:
            on_file(i, len(files), path)
        try:
            # open_demo checks SHA-256 for the full shard before opening the reader.
            with train.open_demo(*ref, verify=True):
                total += path.stat().st_size
        except (KeyError, ValueError, OSError) as exc:
            raise ValueError(f"Could not verify {path.name}: {exc}") from exc
    return dict(files=len(files), episodes=train.demonstrations, bytes=total)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--original-root", type=Path, help="Original Contrasts folder")
    parser.add_argument("--suite", choices=(*COPIES, MATCHED), help="Default: all six")
    args = parser.parse_args()
    if args.original_root and args.suite not in (MATCHED, None):
        parser.error("--original-root only applies to colors_matched")

    def progress(i, n, path):
        if i == 1 or i == n or i % 10 == 0:
            print(f"  [{i}/{n}] {path.name}", flush=True)

    for name in [args.suite] if args.suite else (*COPIES, MATCHED):
        try:
            train = colors.load_training(
                name,
                root=args.root,
                original_root=args.original_root if name == MATCHED else None,
            )
            result = check(train, on_file=progress)
        except (ValueError, KeyError, OSError) as exc:
            parser.exit(1, f"{name}: {exc}\n")
        label = train.version + (f" + {TRAY_VERSION}" if name == MATCHED else "")
        print(
            f"{name} ({label})  {result['files']} files verified, "
            f"{result['episodes']:,} episodes, {result['bytes']:,} bytes",
            flush=True,
        )


if __name__ == "__main__":
    main()
