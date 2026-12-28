"""Synthetic media bytes here test the bundle contract, never physical acceptance."""

import json
from zipfile import ZipFile
import pytest
from colors.archive import package, file_hash
from colors.generator import Request, freeze
from colors.station import canonical, digest
from colors.studio_data import describe


def library(root):
    s = freeze(Request(operation=2, sequence=1), 1, root)[0]
    key = s.task.episode_id
    path = root / "assets" / key
    path.mkdir(parents=True)
    photo = dict(task_digest=digest(s.task.record()))
    verdict = dict(episode_id=key, events=[dict(frame=40)])
    item = describe(s, photo, verdict=verdict, seed=43, index=0)
    for name in ("start.jpg", "frame-40.jpg", "frame-200.jpg", "initial.png"):
        (path / name).write_bytes(b"test fixture")
    (path / "program.json").write_text(canonical(s.task.record()))
    (path / "preview.json").write_text(canonical(photo))
    verified = dict(
        source=dict(
            task=photo["task_digest"], score=digest(verdict), images=digest(photo)
        ),
        files={p.name: file_hash(p) for p in path.iterdir()},
        actions=200,
        checked_states=201,
    )
    (path / "verified.json").write_text(canonical(verified))
    cfg = json.loads((root / "request.json").read_text())
    data = dict(
        items=[item],
        request=cfg["request"],
        version=cfg["version"],
        source=cfg["manifest_digest"],
    )
    (root / "catalog.json").write_text(canonical(data))
    return path, data


def test_package_only_registered_files(tmp_path):
    root = tmp_path / "studio"
    folder, _ = library(root)
    (folder / "scratch.txt").write_text("unrelated")
    a = package(root, tmp_path / "a.zip")
    b = package(root, tmp_path / "b.zip")
    assert a["sha256"] == b["sha256"]
    with ZipFile(a["archive"]) as archive:
        assert not any("scratch.txt" in p for p in archive.namelist())
        assert "index.html" in archive.namelist() and "SHA256SUMS" in archive.namelist()
        page = archive.read("index.html")
        assert b'"library":{' in page and b'href="../index.html"' not in page
    (folder / "frame-40.jpg").write_bytes(b"bad")
    with pytest.raises(ValueError, match="modified clip file"):
        package(root, tmp_path / "different.zip")


def test_reject_unbound_task_or_path(tmp_path):
    root = tmp_path / "studio"
    _, data = library(root)
    for k, v in (("allowed_first", []), ("episode_id", "../other")):
        data["items"][0][k] = v
        (root / "catalog.json").write_text(canonical(data))
        with pytest.raises(ValueError, match="disagree|Unregistered"):
            package(root, tmp_path / "new.zip")
