"""Release selection, interrupted downloads, corruption and no-overwrite behaviour."""

from hashlib import sha256
import json
from pathlib import Path

import pytest

from colors import fetch, fetch_demos, list_suites, training_files
from colors.fetch import _fetch_registered
from colors.cli import main
from colors.cubes import SUITE
from colors.cube_data import read_index
from scripts.index_downloads import block_hashes
from colors.demonstrations import (
    shard_name,
    shard_metadata,
    shard_tasks,
    VERSION,
    INDEX,
)


def test_matched_release_and_data_root(tmp_path, monkeypatch):
    monkeypatch.setenv("COLORS_TRAINING_DATA", str(tmp_path / "training"))
    monkeypatch.setenv("COLORS_MATCHED_DATA", str(tmp_path / "archive"))
    monkeypatch.delenv("COLORS_DOWNLOAD", raising=False)
    plan = fetch_demos("colors_matched", None, dry_run=True)
    expected = training_files("colors_matched")
    assert len(plan["files"]) == 120 and plan["bytes"] == sum(r["bytes"] for r in expected)
    assert Path(plan["root"]) == tmp_path / "training" / "Primitives-Contrasts"
    single = fetch_demos("colors_matched", 119, dry_run=True, root=tmp_path / "other")
    assert Path(single["root"]) == tmp_path / "other" / "Primitives-Contrasts"
    row = single["files"][0]
    assert row["file"] == "Primitives-Contrasts_119.hdf5"
    assert fetch._transfer(
        tmp_path / row["file"], row, fetch._release(fetch.TRAINING_TAG)
    ).args[0] == (
        "https://github.com/LaiLi-L/COLORS/releases/download/v1.2.0/Primitives-Contrasts_119.hdf5"
    )
    assert not list(tmp_path.iterdir())


def test_plan_offline_is_exact(tmp_path, capsys):
    destination = tmp_path / "no-directory"
    main(["fetch", "--task-id", "19", "--root", str(destination), "--dry-run"])
    output = capsys.readouterr().out
    assert "Cubes-Colors_019.hdf5" in output and not destination.exists()
    plan = fetch_demos(SUITE, None, dry_run=True, root=destination)
    rows = training_files(SUITE)
    assert plan["bytes"] == sum(row["bytes"] for row in rows)
    assert len(plan["files"]) == len(rows) == 20
    for n in [-1, True, 1.0, 20]:
        with pytest.raises(ValueError):
            fetch_demos(SUITE, n, dry_run=True, root=destination)
    for name in list_suites(category="diagnostic"):
        with pytest.raises(ValueError, match="Diagnostic"):
            fetch_demos(name, None, dry_run=True, root=destination)
    with pytest.raises(SystemExit):
        main(["fetch"])
    assert not destination.exists()


def pin(mirror, size):
    rows = read_index(fetch.RESOURCES)["files"]
    files = {r["file"]: block_hashes(mirror / r["file"], r, size) for r in rows}
    (fetch.RESOURCES / "ranges.json").write_text(
        json.dumps(dict(block_bytes=size, files=files)), encoding="utf8"
    )


@pytest.fixture
def assets(tmp_path, monkeypatch):
    packed = tmp_path / "package"
    mirror = tmp_path / "mirror"
    packed.mkdir()
    mirror.mkdir()
    manifest = read_index(fetch.RESOURCES)
    for row in manifest["files"]:
        payload = row["file"].encode()
        row.update(bytes=len(payload), sha256=sha256(payload).hexdigest())
        (mirror / row["file"]).write_bytes(payload)
    (packed / "index.json").write_text(json.dumps(manifest), encoding="utf8")
    monkeypatch.setattr(fetch, "RESOURCES", packed)
    pin(mirror, fetch.BLOCK_BYTES)
    return mirror, tmp_path / "new"


def test_interruption_and_retry(assets, monkeypatch):
    mirror, root = assets
    monkeypatch.setenv("COLORS_DATA", str(root))

    def broken(path, *_):
        if "01_demo" in path.name:
            path.write_bytes(b"broken")
        else:
            path.write_bytes((mirror / path.name).read_bytes())

    monkeypatch.setattr(fetch, "_release", lambda: ("gh", {}))
    monkeypatch.setattr(fetch, "_download", broken)
    with pytest.raises(ValueError, match="SHA-256"):
        _fetch_registered(SUITE, None)
    assert {p.name for p in root.iterdir()} == {"index.json", "cubes_00_demo.hdf5"}
    result = _fetch_registered(SUITE, None, source=mirror)
    assert result["files"][0]["status"] == "verified"
    assert all(x["status"] == "installed" for x in result["files"][1:])
    assert _fetch_registered(SUITE, None)["bytes"] == 0
    file = root / "cubes_01_demo.hdf5"
    file.write_bytes(b"x" * file.stat().st_size)
    with pytest.raises(ValueError, match="SHA-256"):
        _fetch_registered(SUITE, 1, source=mirror)
    assert file.read_bytes().startswith(b"x")
    (root / "index.json").write_text("{}", encoding="utf8")
    with pytest.raises(ValueError, match="Different catalog"):
        _fetch_registered(SUITE, 0, source=mirror)


def test_station_shard_boundaries(assets):
    mirror, root = assets
    name = "colors_pairs"
    filename = shard_name(name, 1)
    task_set = shard_tasks(name, 20)
    meta = shard_metadata(name, task_set, 20)
    row = dict(
        file=filename,
        first_task=20,
        suite=name,
        episodes=20,
        steps=meta["total"],
        manifest_digest=meta["manifest_digest"],
        sha256=sha256(b"data").hexdigest(),
        bytes=4,
    )
    index = fetch.RESOURCES / INDEX
    index.write_text(json.dumps(dict(dataset=VERSION, files=[row])), encoding="utf8")
    (mirror / filename).write_bytes(b"data")
    result = _fetch_registered(name, 39, root=root, source=mirror)
    assert result["files"][0]["file"] == filename
    assert _fetch_registered(name, 20, root=root)["bytes"] == 0
    with pytest.raises(ValueError, match="Missing"):
        _fetch_registered(name, 40, root=root, dry_run=True)
    row["first_task"] = 40
    index.write_text(json.dumps(dict(dataset=VERSION, files=[row])), encoding="utf8")
    with pytest.raises(ValueError, match="match"):
        _fetch_registered(name, 20, root=root, dry_run=True)


def test_gh_only_uses_fixed_tag_repo_and_asset(assets, monkeypatch):
    monkeypatch.setenv("COLORS_DOWNLOAD", "gh")
    mirror, root = assets
    monkeypatch.setattr(fetch, "which", lambda _: None)
    with pytest.raises(FileNotFoundError, match="GitHub CLI"):
        _fetch_registered(SUITE, 0, root=root)
    assert not list(root.iterdir())
    monkeypatch.setattr(fetch, "which", lambda _: "gh")

    filename = "cubes_00_demo.hdf5"
    content = (mirror / filename).read_bytes()
    asset = dict(
        name=filename,
        size=len(content),
        apiUrl="https://api.github.com" + fetch.API + "42",
    )
    seen = []

    def run(argv, *, check, timeout, **kwargs):
        assert check is False and 0 < timeout <= 90
        if argv[1] == "release":
            assert argv == [
                "gh",
                "release",
                "view",
                fetch.TAG,
                "--repo",
                fetch.REPO,
                "--json",
                "assets",
            ]
            return fetch.subprocess.CompletedProcess(
                argv, 0, stdout=json.dumps({"assets": [asset]}).encode()
            )
        assert argv[:-1] == [
            "gh",
            "api",
            fetch.API.lstrip("/") + "42",
            "--hostname",
            "github.com",
            "-H",
            "Accept: application/octet-stream",
            "-H",
        ]
        lo, hi = map(int, argv[-1].removeprefix("Range: bytes=").split("-"))
        seen.append(lo)
        output = kwargs["stdout"]
        if len(seen) == 2:
            output.write(b"short")
            raise fetch.subprocess.TimeoutExpired(argv, timeout)
        if len(seen) == 3:
            output.write(b"bad data")
            return fetch.subprocess.CompletedProcess(argv, 1)
        output.write(content[lo : hi + 1])
        return fetch.subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(fetch, "BLOCK_BYTES", 8)
    pin(mirror, 8)
    monkeypatch.setattr(fetch.subprocess, "run", run)
    log = []
    assert (
        _fetch_registered(SUITE, 0, root=root, workers=1, progress=lambda *v: log.append(v))[
            "bytes"
        ]
        > 0
    )
    assert seen == [0, 8, 8, 8, 16]
    assert [v[-1] for v in log] == [0, 0, 1, 2, 0, 0]
    assert log[-1][1] == len(content)
    assert (root / filename).read_bytes() == content
    monkeypatch.setattr(
        fetch, "_release", lambda: pytest.fail("Unexpected network call")
    )
    assert _fetch_registered(SUITE, 0, root=root)["bytes"] == 0


def test_reject_foreign_asset_and_never_install_partial_download(assets, monkeypatch):
    mirror, root = assets
    filename = "cubes_00_demo.hdf5"
    asset = dict(
        name=filename,
        size=(mirror / filename).stat().st_size,
        apiUrl="https://example.org/" + filename,
    )
    monkeypatch.setattr(fetch, "_release", lambda: ("gh", {filename: asset}))
    with pytest.raises(ValueError, match="release asset"):
        _fetch_registered(SUITE, 0, root=root)
    asset["apiUrl"] = "https://api.github.com" + fetch.API + "8"

    def truncated(argv, **kw):
        kw["stdout"].write(b"oops")
        return fetch.subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(fetch.subprocess, "run", truncated)
    with pytest.raises(ValueError, match="interrupted"):
        _fetch_registered(SUITE, 0, root=root)
    assert not list(root.iterdir())


def test_slow_connection_resumes_at_the_received_byte(tmp_path, monkeypatch):
    payload = b"a" * (384 << 10) + b"b" * (1 << 18)
    target = tmp_path / "cubes_00_demo.hdf5"
    row = dict(bytes=len(payload), sha256=sha256(payload).hexdigest(), file=target.name)
    meta = dict(size=len(payload), apiUrl="https://api.github.com" + fetch.API + "42")
    positions = []

    def run(argv, **kw):
        begin = int(argv[-1].split("=")[1].split("-")[0])
        positions.append(begin)
        if begin == 0:
            kw["stdout"].write(payload[: 384 << 10])
            raise fetch.subprocess.TimeoutExpired(argv, kw["timeout"])
        kw["stdout"].write(payload[begin:])
        return fetch.subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(fetch.subprocess, "run", run)
    blocks = [
        fetch._Block(tmp_path / "cache" / "test.part", 0, len(payload), row["sha256"])
    ]
    blocks[0].path.parent.mkdir()
    fetch._download(target, row, ("gh", {target.name: meta}), None, blocks, 1)
    fetch._check(target, row)
    assert positions == [0, 384 << 10]


def test_restart_skips_only_pinned_blocks(assets, monkeypatch):
    mirror, root = assets
    filename = "cubes_00_demo.hdf5"
    payload = (mirror / filename).read_bytes()
    asset = dict(size=len(payload), apiUrl="https://api.github.com" + fetch.API + "42")
    monkeypatch.setattr(fetch, "_release", lambda: ("gh", {filename: asset}))
    monkeypatch.setattr(fetch, "BLOCK_BYTES", 8)
    pin(mirror, 8)
    requests = []
    cut = True

    def run(argv, **kw):
        start, end = map(int, argv[-1].split("=")[1].split("-"))
        requests.append(start)
        chunk = payload[start : end + 1]
        if cut and start == 8:
            chunk = bytes(len(chunk))
        kw["stdout"].write(chunk)
        return fetch.subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(fetch.subprocess, "run", run)
    with pytest.raises(ValueError, match="Range SHA-256"):
        _fetch_registered(SUITE, 0, root=root)
    assert not (root / filename).exists() and not (root / "index.json").exists()
    cache = sorted(root.glob(".colors-*.part"))
    assert cache and cache[0].read_bytes() == payload[:8]
    assert all(p.read_bytes() in (payload[:8], payload[16:]) for p in cache)
    before = sum(p.stat().st_size for p in cache)
    plan = _fetch_registered(SUITE, 0, root=root, dry_run=True)
    assert plan["bytes"] == len(payload) - before
    assert plan["files"][0]["cached_bytes"] == before
    assert _fetch_registered(SUITE, 0, root=root, source=mirror, dry_run=True)[
        "bytes"
    ] == len(payload)

    cache[0].write_bytes(bytes(8))
    requests.clear()
    with pytest.raises(ValueError, match="Invalid download cache"):
        _fetch_registered(SUITE, 0, root=root)
    assert not requests and cache[0].read_bytes() == bytes(8)
    cache[0].write_bytes(payload[:8])
    cut = False
    _fetch_registered(SUITE, 0, root=root)
    assert sorted(requests) == ([8] if len(cache) == 2 else [8, 16])
    assert (root / filename).read_bytes() == payload
    assert not list(root.glob(".colors-*.part"))


def test_complete_cache_works_offline_and_does_not_bypass_file_digest(
    assets, monkeypatch
):
    mirror, root = assets
    root.mkdir()
    row = read_index(fetch.RESOURCES)["files"][0]
    payload = (mirror / row["file"]).read_bytes()

    def fail():
        pytest.fail("No network needed to assemble a complete cache")

    monkeypatch.setattr(fetch, "_release", fail)
    pins = json.loads((fetch.RESOURCES / "ranges.json").read_text(encoding="utf8"))
    (block,) = fetch._blocks(root, row, pins)
    block.path.write_bytes(payload)
    assert _fetch_registered(SUITE, 0, root=root, dry_run=True)["bytes"] == 0
    for n in [True, 0, 1.0, 3]:
        with pytest.raises(ValueError, match="workers"):
            _fetch_registered(SUITE, 0, root=root, workers=n)
    with monkeypatch.context() as ctx:
        ctx.setattr(
            fetch, "_download", lambda path, *_: path.write_bytes(b"x" * len(payload))
        )
        with pytest.raises(ValueError, match="Wrong size or SHA-256"):
            _fetch_registered(SUITE, 0, root=root)
    assert block.path.exists() and not (root / row["file"]).exists()
    _fetch_registered(SUITE, 0, root=root)
    assert not block.path.exists() and (root / row["file"]).read_bytes() == payload


def test_https_windows_are_anonymous_pinned_and_resumable(assets, monkeypatch):
    from io import BytesIO
    from types import SimpleNamespace

    mirror, root = assets
    filename = "cubes_00_demo.hdf5"
    content = (mirror / filename).read_bytes()
    size = 7
    monkeypatch.delenv("COLORS_DOWNLOAD", raising=False)
    monkeypatch.setattr(fetch, "which", lambda _: pytest.fail("Unexpected CLI lookup"))
    monkeypatch.setattr(fetch, "BLOCK_BYTES", size)
    pin(mirror, size)
    seen = []

    def request(req, *, timeout):
        assert (
            req.full_url
            == f"https://github.com/LaiLi-L/COLORS/releases/download/{fetch.TAG}/{filename}"
        )
        assert not req.has_header("Authorization")
        assert req.get_header("Accept-encoding") == "identity" and timeout <= 90
        start, end = map(int, req.get_header("Range").removeprefix("bytes=").split("-"))
        seen.append(start)
        payload = content[start : end + 1]
        if start == size and seen.count(start) == 1:
            payload = payload[:-1]
        response = BytesIO(payload)
        response.status = 206
        response.headers = {"Content-Range": f"bytes {start}-{end}/{len(content)}"}
        return response

    monkeypatch.setattr(fetch, "build_opener", lambda *_: SimpleNamespace(open=request))
    _fetch_registered(SUITE, 0, root=root, workers=1)
    assert (root / filename).read_bytes() == content and not list(root.glob("*.part"))
    assert seen == [0, size, *range(size, len(content), size)]
    assert _fetch_registered(SUITE, 0, root=root)["bytes"] == 0


def test_download_redirect_hosts_and_exact_range(monkeypatch):
    from io import BytesIO
    from types import SimpleNamespace

    req = fetch.Request(
        "https://github.com/LaiLi-L/COLORS/releases/download/v0.3.0/demo.hdf5"
    )
    req.add_header("Range", "bytes=1-3")
    new = fetch._AssetRedirect()
    allowed = "https://release-assets.githubusercontent.com/github-production-release-asset/test"
    redirect = new.redirect_request(req, None, 302, "", {}, allowed)
    assert redirect.get_header("Range") == "bytes=1-3"
    for destination in [
        "https://example.org/asset",
        "http://github.com/asset",
        "https://user@github.com/asset",
        "https://github.com.example.org/asset",
    ]:
        with pytest.raises(ValueError, match="Unexpected release"):
            new.redirect_request(req, None, 302, "", {}, destination)

    def request(req, *, timeout):
        response = BytesIO(b"abc")
        response.status = 206
        response.headers = {"Content-Range": "bytes 0-2/9"}
        return response

    monkeypatch.setattr(fetch, "build_opener", lambda *_: SimpleNamespace(open=request))
    out = BytesIO()
    with pytest.raises(ValueError, match="byte range"):
        fetch._https_range(req.full_url, 9, 1, 4, out)
    assert not out.getvalue()
