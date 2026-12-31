"""Selective downloads from the pinned release, with no simulator or HDF5 imports."""

from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass
from hashlib import sha256
from functools import partial
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import json
import os
import re
from pathlib import Path
from shutil import copyfile, copyfileobj, disk_usage, which
import subprocess
from tempfile import TemporaryDirectory
from threading import Lock

from .catalog import describe
from .cube_data import read_index, release_root
from .cubes import SUITE as CUBES
from .demonstrations import (
    INDEX,
    VERSION,
    MATCHED_INDEX,
    MATCHED_VERSION,
    shard_name,
    shard_metadata,
    shard_tasks,
)
from .protocol import require

REPO = "github.com/LaiLi-L/COLORS"
TAG = "v0.3.0"
TRAINING_TAG = "v1.2.0"
BLOCK_BYTES = 8 << 20
API = f"/repos/{REPO.removeprefix('github.com/')}/releases/assets/"
RESOURCES = Path(__file__).parent / "resources"


def _digest(path):
    checksum = sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4 << 20), b""):
            checksum.update(block)
    return checksum.hexdigest()


def _selection(spec, task_id):
    n = spec.splits["train"]
    if task_id is None:
        return range(0, n, spec.shard_size)
    require(
        type(task_id) is int and 0 <= task_id < n,
        f"Expected a training task ID from 0 to {n - 1}",
    )
    return (task_id - task_id % spec.shard_size,)


def _plan(spec, selected):
    cubes = spec.name == CUBES
    matched = spec.name == "colors_matched"
    index = RESOURCES / ("index.json" if cubes else MATCHED_INDEX if matched else INDEX)
    if not index.is_file():
        raise FileNotFoundError(
            f"Missing packaged {index.name}. Reinstall the COLORS wheel."
        )
    manifest = (
        read_index(RESOURCES) if cubes else json.loads(index.read_text(encoding="utf8"))
    )
    if not cubes:
        require(
            manifest["dataset"] == (MATCHED_VERSION if matched else VERSION),
            "Wrong training data version",
        )
    result = []
    for first in selected:
        if cubes:
            row = manifest["files"][first]
        else:
            filename = shard_name(spec.name, first // spec.shard_size)
            match = [r for r in manifest["files"] if r["file"] == filename]
            require(len(match) == 1, "Missing or duplicate training file in package")
            row = match[0]
            meta = shard_metadata(spec.name, shard_tasks(spec.name, first), first)
            require(
                row["first_task"] == first
                and row["suite"] == spec.name
                and row["manifest_digest"] == meta["manifest_digest"]
                and row["episodes"] == meta["num_demos"]
                and row["steps"] == meta["total"],
                "Training task does not match the packaged file",
            )
        result.append({k: row[k] for k in ("file", "bytes", "sha256")})
    return index, result


def _check(path, row):
    require(
        not path.is_symlink()
        and path.is_file()
        and path.stat().st_size == row["bytes"]
        and _digest(path) == row["sha256"],
        f"Wrong size or SHA-256 for {row['file']}. Existing files are never overwritten.",
    )


def _release(tag=TAG):
    """Use the public HTTPS endpoint by default. GitHub CLI is an opt-in transport."""
    require(tag in (TAG, TRAINING_TAG), "Unknown data release")
    mode = os.getenv("COLORS_DOWNLOAD", "https")
    if mode == "https":
        return tag
    require(mode == "gh", "Set COLORS_DOWNLOAD to https or gh.")
    gh = which("gh")
    if not gh:
        raise FileNotFoundError(
            "Install GitHub CLI and run 'gh auth login', or pass --source with a local release folder."
        )
    try:
        proc = subprocess.run(
            [gh, "release", "view", tag, "--repo", REPO, "--json", "assets"],
            capture_output=True,
            timeout=45,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise ValueError(
            "GitHub release lookup timed out. Check your connection and retry."
        ) from None
    require(
        proc.returncode == 0,
        f"Cannot read {REPO} {tag}. Check gh auth status or use --source.",
    )
    assets = json.loads(proc.stdout)["assets"]
    result = {a["name"]: a for a in assets}
    require(len(result) == len(assets), "Duplicate release assets")
    return gh, result


class _AssetRedirect(HTTPRedirectHandler):
    """Keep release requests on GitHub's HTTPS download hosts."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        require(
            url.scheme == "https"
            and url.netloc
            in {
                "github.com",
                "release-assets.githubusercontent.com",
                "objects.githubusercontent.com",
                "github-releases.githubusercontent.com",
            },
            "Unexpected release download host.",
        )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _https_range(url, total, begin, end, out):
    request = Request(
        url,
        headers={
            "Range": f"bytes={begin}-{end - 1}",
            "Accept-Encoding": "identity",
            "User-Agent": "colors-bench",
        },
    )
    try:
        with build_opener(_AssetRedirect()).open(request, timeout=90) as response:
            expected = f"bytes {begin}-{end - 1}/{total}"
            require(
                (
                    response.status == 206
                    and response.headers.get("Content-Range") == expected
                )
                or (response.status == 200 and begin == 0 and end == total),
                "GitHub did not return the requested byte range. Try --source with a local file.",
            )
            remaining = end - begin
            while remaining:
                chunk = response.read(min(remaining, 256 << 10))
                if not chunk:
                    return False
                out.write(chunk)
                remaining -= len(chunk)
            return not response.read(1)
    except HTTPError as error:
        error.close()
        if error.code in (401, 403, 404):
            raise ValueError(
                f"Cannot download the release file (HTTP {error.code}). Check the release or use --source."
            ) from None
        return False
    except (HTTPException, URLError, ConnectionError):
        return False


def _gh_range(args, begin, end, out):
    result = subprocess.run(
        [*args, "-H", f"Range: bytes={begin}-{end - 1}"],
        stdout=out,
        stderr=subprocess.PIPE,
        timeout=90,
        check=False,
    )
    return result.returncode == 0


def _transfer(target, row, release):
    if isinstance(release, str):
        if release == TRAINING_TAG:
            from .training_paths import suite_ids

            match = re.fullmatch(r"([A-Za-z-]+)_[0-9]{3}[.]hdf5", target.name)
            valid_name = match is not None and match[1] in suite_ids()
        else:
            valid_name = re.fullmatch(r"[a-z0-9_]+[.]hdf5", target.name)
        require(
            release in (TAG, TRAINING_TAG)
            and target.name == row["file"]
            and valid_name,
            "Invalid demonstration filename",
        )
        url = f"https://{REPO}/releases/download/{release}/{target.name}"
        return partial(_https_range, url, row["bytes"])

    gh, assets = release
    asset = assets.get(target.name)
    url = asset.get("apiUrl", "") if asset else ""
    require(
        re.fullmatch("https://api[.]github[.]com" + re.escape(API) + r"[0-9]+", url)
        and asset.get("size") == row["bytes"]
        and asset.get("digest") in (None, "", "sha256:" + row["sha256"]),
        f"Missing or different release asset {target.name}. Check gh version or use --source.",
    )
    endpoint = url.removeprefix("https://api.github.com/")
    args = [
        gh,
        "api",
        endpoint,
        "--hostname",
        "github.com",
        "-H",
        "Accept: application/octet-stream",
    ]
    return partial(_gh_range, args)


@dataclass(frozen=True)
class _Block:
    path: Path
    offset: int
    size: int
    digest: str

    def cached(self):
        if not self.path.exists() and not self.path.is_symlink():
            return False
        require(
            not self.path.is_symlink()
            and self.path.is_file()
            and self.path.stat().st_size == self.size
            and _digest(self.path) == self.digest,
            f"Invalid download cache {self.path}. Check the file or choose a new --root.",
        )
        return True


def _blocks(root, row, pins):
    hashes = pins["files"].get(row["file"], [])
    offsets = range(0, row["bytes"], BLOCK_BYTES)
    require(
        pins["block_bytes"] == BLOCK_BYTES
        and len(hashes) == len(offsets)
        and all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes),
        f"Missing or inconsistent range checksums for {row['file']}",
    )
    return [
        _Block(
            root / f".colors-{row['sha256']}-{i}.part",
            offset,
            min(BLOCK_BYTES, row["bytes"] - offset),
            hashes[i],
        )
        for i, offset in enumerate(offsets)
    ]


def _range(transfer, block, stage, report):
    """Recover short timeouts within a range. Retain only complete, pinned blocks."""
    path = stage / block.path.name
    begin = block.offset
    end = begin + block.size
    with path.open("xb", buffering=0) as out:
        while begin < end:
            for attempt in range(3):
                if attempt:
                    report(retry=attempt)
                try:
                    if (
                        transfer(begin, end, out)
                        and out.seek(0, os.SEEK_END) == block.size
                    ):
                        begin = end
                        break
                except (subprocess.TimeoutExpired, TimeoutError):
                    received = block.offset + out.seek(0, os.SEEK_END)
                    if begin + (256 << 10) <= received <= end:
                        begin = received
                        break
                out.seek(begin - block.offset)
                out.truncate()
            else:
                raise ValueError(
                    f"Download interrupted at byte {begin}. Retry to resume or use --source."
                )
    require(
        _digest(path) == block.digest,
        f"Range SHA-256 mismatch at byte {block.offset}. Retry to resume.",
    )
    _install(path, block.path)
    report(block.size)


def _download(target, row, release, progress, blocks, workers):
    """Two bounded requests per file. Publish verified blocks even when another fails."""
    missing = [b for b in blocks if not b.cached()]
    if missing:
        require(release is not None, "Cache changed during download. Retry to resume.")
        transfer = _transfer(target, row, release)
        lock = Lock()
        received = row["bytes"] - sum(b.size for b in missing)

        def report(count=0, retry=0):
            nonlocal received
            with lock:
                received += count
                if progress:
                    progress(target.name, received, row["bytes"], retry)

        report()
        with ThreadPoolExecutor(max_workers=workers) as pool:
            pending = set()
            missing.reverse()
            while missing or pending:
                while missing and len(pending) < workers:
                    pending.add(
                        pool.submit(
                            _range, transfer, missing.pop(), target.parent, report
                        )
                    )
                done, pending = wait(pending, return_when=FIRST_COMPLETED)
                for future in done:
                    future.result()

    with target.open("xb") as out:
        for block in blocks:
            with block.path.open("rb") as part:
                copyfileobj(part, out)


def _install(source, target):
    """Publish a complete file without replacing a concurrent writer."""
    if os.name == "nt":
        source.rename(target)
    else:
        os.link(source, target)
        source.unlink()


def fetch_demos(
    name, task_id, *, demo_id=None, root=None, source=None, dry_run=False,
    progress=None, workers=2,
):
    """Fetch the 1.2 shard containing a demonstration, or all shards for task_id=None.

    A task can span many files. By default select only its first demonstration.
    The returned file record includes the resolved shard number and SHA-256.
    """
    from .training_fetch import demonstration_shard, fetch_training

    number = demonstration_shard(name, task_id, demo_id)
    return fetch_training(
        name, number, root=root, source=source, dry_run=dry_run,
        progress=progress, workers=workers,
    )


def _fetch_registered(
    name, task_id, *, root=None, source=None, dry_run=False, progress=None, workers=2
):
    """Resolve the original task registry for local samplers and archive imports."""
    require(
        type(workers) is int and workers in (1, 2), "Use one or two download workers"
    )
    spec = describe(name)
    require(spec.demonstrations > 0, "Diagnostic suites have no training data")
    matched = spec.name == "colors_matched"
    if matched:
        require(source is not None or dry_run, "Use fetch_training for Contrasts downloads")
        if root is None:
            root = os.getenv("COLORS_MATCHED_DATA")
    index, files = _plan(spec, _selection(spec, task_id))
    root = release_root(root)
    return _retrieve(
        root,
        index,
        files,
        None if matched else TAG,
        source,
        dry_run,
        progress,
        workers,
    )


def _retrieve(root, index, files, tag, source, dry_run, progress, workers):
    """Install a verified selection, sharing resumable blocks across all editions."""
    require(
        root.suffix.lower() != ".zip" and (not root.exists() or root.is_dir()),
        "Supply a data directory",
    )
    installed = root / index.name if index is not None else None
    if installed is not None and (installed.exists() or installed.is_symlink()):
        require(
            installed.is_file()
            and not installed.is_symlink()
            and installed.stat().st_size <= 1 << 20
            and installed.read_text(encoding="utf8")
            == index.read_text(encoding="utf8"),
            f"Different catalog at {installed}. Choose a separate directory using --root.",
        )
    needed = peak = 0
    pins = {}
    ranges = {}
    for row in files:
        path = root / row["file"]
        if path.exists() or path.is_symlink():
            _check(path, row)
            row["status"] = "verified"
        else:
            row["status"] = "missing"
            if source is None:
                origin = row.get("tag", tag)
                if origin not in pins:
                    filename = {
                        TAG: "ranges.json",
                        None: "matched-ranges.json",
                        TRAINING_TAG: "training-ranges.json",
                    }[origin]
                    pins[origin] = json.loads((RESOURCES / filename).read_bytes())
                blocks = ranges[path.name] = _blocks(root, row, pins[origin])
                cached = row["cached_bytes"] = sum(b.size for b in blocks if b.cached())
                needed += row["bytes"] - cached
                peak = max(peak, needed + row["bytes"])
            else:
                needed += row["bytes"]
                peak = needed
    result = dict(root=str(root), files=files, bytes=needed)
    if dry_run:
        return result
    root.mkdir(parents=True, exist_ok=True)
    require(
        disk_usage(root).free >= peak + (index.stat().st_size if index else 0),
        "Insufficient space for the selected data",
    )
    with TemporaryDirectory(prefix=".fetch-", dir=root) as tmp:
        stage = Path(tmp)
        releases = {}

        def ensure_catalog():
            if installed is not None and not installed.exists():
                _install(copyfile(index, stage / index.name), installed)

        for row in files:
            if row["status"] == "verified":
                continue
            path = stage / row["file"]
            if source is None:
                origin = row.get("tag", tag)
                if origin not in releases and row["cached_bytes"] < row["bytes"]:
                    releases[origin] = _release() if origin == TAG else _release(origin)
                _download(
                    path, row, releases.get(origin), progress, ranges[path.name], workers
                )
            else:
                copyfile(Path(source) / path.name, path)
            _check(path, row)
            _install(path, root / path.name)
            row["status"] = "installed"
            ensure_catalog()
            for block in ranges.get(path.name, []):
                if block.cached():
                    block.path.unlink()
        ensure_catalog()
    return result
