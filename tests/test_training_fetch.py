"""Public manifests, release selection and resumable training downloads."""

from hashlib import sha256
import json

import pytest

import colors
from colors import fetch, training_fetch as download
from colors.cli import main
from colors.matched_tray import TASKS
from colors.training_protocol import CUBES, MATCHED, SOURCES


@pytest.mark.parametrize(
    "suite, index",
    [(CUBES, "index.json"), ("colors_pairs", "demonstrations.json"),
     (MATCHED, "matched-index.json")],
)
def test_original_catalog_next_to_new_edition(tmp_path, suite, index):
    from colors.protocol_reader import _Original

    nested = tmp_path / suite
    nested.mkdir()
    assert _Original(suite, tmp_path).root == nested
    (tmp_path / index).touch()
    assert _Original(suite, tmp_path).root == tmp_path
    if suite == MATCHED:
        from colors.matched_tray import filename

        (nested / filename(TASKS[0])).touch()
        data = colors.load_training(suite, root=tmp_path, original_root=tmp_path)
        assert data.root == nested and data.original_root == tmp_path


def test_release_inventory_has_complete_plans_and_range_hashes(tmp_path):
    total = episodes = 0
    visited = set()
    for name in SOURCES:
        plan = colors.training_plan(name)
        assert plan.edition == "1.2"
        result = colors.fetch_training(name, None, root=tmp_path, dry_run=True)
        files = result["files"]
        assert result["bytes"] == sum(f["bytes"] for f in files)
        assert sum(f["episodes"] for f in files) == plan.demonstrations
        assert [f["shard"] for f in files] == list(range(len(files)))
        for i, f in enumerate(files):
            assert f["status"] == "missing" and not f["cached_bytes"]
            assert f["file"] not in visited
            visited.add(f["file"])
            url = fetch._transfer(tmp_path / f["file"], f, f["tag"]).args[0]
            assert url.endswith("/" + f["tag"] + "/" + f["file"])
            title = colors.describe(name).title
            stem = title.replace("&", "-")
            assert f["file"] == f"{stem}_{i:03d}.hdf5"
            assert f["tag"] == "v1.2.0"
            assert result["root"] == str(tmp_path / stem)
            total += f["bytes"]
            episodes += f["episodes"]
    assert (len(visited), total, episodes) == (328, 49346190823, 20520)
    assert not list(tmp_path.iterdir())


def test_tray_upgrade_keeps_the_other_files(tmp_path):
    result = colors.fetch_training(
        MATCHED, None, updates_only=True, root=tmp_path, dry_run=True
    )
    assert [f["shard"] for f in result["files"]] == list(TASKS)
    assert result["bytes"] == 494738811
    assert len(colors.training_files(MATCHED)) == 120
    with pytest.raises(ValueError):
        colors.fetch_training(CUBES, None, root=tmp_path, updates_only=True)


@pytest.mark.parametrize("bad", [-1, 20, True, 1.5, "1"])
def test_shard_numbers_are_explicit(tmp_path, bad):
    with pytest.raises(ValueError):
        colors.fetch_training(CUBES, bad, root=tmp_path, dry_run=True)


def test_cli_selects_edition_without_confusing_tasks_and_shards(tmp_path, capsys):
    args = ["fetch", "--suite", CUBES, "--root", str(tmp_path), "--dry-run"]
    main(args + ["--shard", "0"])
    assert "Cubes-Colors_000.hdf5" in capsys.readouterr().out
    main(args + ["--task-id", "0"])
    assert "Cubes-Colors_000.hdf5" in capsys.readouterr().out
    main(args + ["--edition", "1.2", "--task-id", "0", "--demo-id", "149"])
    assert "Cubes-Colors_000.hdf5" in capsys.readouterr().out
    for extra in (["--edition", "1.0", "--all"], ["--all", "--demo-id", "0"],
                  ["--task-id", "0", "--demo-id", "150"]):
        with pytest.raises(SystemExit):
            main(args + extra)
    from colors.classic_data import locate

    for name in ("colors_pairs", "colors_core", "colors_length", "colors_order_language"):
        for did in (0, 1, 9):
            result = colors.fetch_demos(name, 0, demo_id=did, root=tmp_path, dry_run=True)
            file, = result["files"]
            assert file["shard"] == locate(name, 0, did)[0]
            assert file["tag"] == "v1.2.0"
    for tid in (0, 9, 119):
        result = colors.fetch_demos(MATCHED, tid, demo_id=49, root=tmp_path, dry_run=True)
        assert result["files"][0]["file"] == f"Primitives-Contrasts_{tid:03d}.hdf5"
    assert not list(tmp_path.iterdir())


def test_fetch_checks_both_files_and_resumes(tmp_path, monkeypatch):
    a = b"paired control episode"
    b = b"updated tray episode"
    rows = [
        dict(
            file=f"fixture_{i}.hdf5",
            tag="v1.2.0",
            bytes=len(raw),
            sha256=sha256(raw).hexdigest(),
            episodes=1,
            shard=i,
        )
        for i, raw in enumerate((a, b))
    ]
    monkeypatch.setattr(download, "training_files", lambda _: [dict(x) for x in rows])
    monkeypatch.setattr(fetch, "RESOURCES", tmp_path)
    monkeypatch.setenv("COLORS_TRAINING_DATA", str(tmp_path / "data"))
    pins = dict(
        block_bytes=fetch.BLOCK_BYTES,
        files={r["file"]: [r["sha256"]] for r in rows},
    )
    (tmp_path / "training-ranges.json").write_text(json.dumps(pins), "utf8")
    called = []
    interrupted = True

    def transfer(target, row, tag):
        called.append((tag, target.name))
        assert tag == row["tag"]

        def read(start, stop, dest):
            if row["shard"] == 1 and interrupted:
                raise TimeoutError
            dest.write((a if row["shard"] == 0 else b)[start:stop])
            return True

        return read

    monkeypatch.setattr(fetch, "_transfer", transfer)
    monkeypatch.setattr(fetch, "_release", lambda tag: tag)
    with pytest.raises(ValueError, match="interrupted"):
        colors.fetch_training(MATCHED, None)
    expected = tmp_path / "data" / "Primitives-Contrasts"
    assert (expected / rows[0]["file"]).read_bytes() == a
    assert not (expected / rows[1]["file"]).exists()
    interrupted = False
    result = colors.fetch_training(MATCHED, None)
    assert [f["status"] for f in result["files"]] == ["verified", "installed"]
    assert result["bytes"] == len(b)
    assert [t for t, _ in called] == ["v1.2.0"] * 3
    assert (expected / rows[1]["file"]).read_bytes() == b
    assert colors.fetch_training(MATCHED, None)["bytes"] == 0
    assert colors.load_training(MATCHED).root == expected
    assert colors.training_plan(MATCHED).open()._reader(MATCHED).root == expected
    (expected / rows[0]["file"]).write_bytes(b"altered")
    with pytest.raises(ValueError, match="SHA-256"):
        colors.fetch_training(MATCHED, None)
    assert (expected / rows[0]["file"]).read_bytes() == b"altered"


def test_sidecar_does_not_override_installed_tray_binding(tmp_path):
    from colors.matched_tray import filename, verify_file

    path = tmp_path / filename(TASKS[0])
    path.write_bytes(b"fake")
    path.with_suffix(".json").write_text("{}", "utf8")
    with pytest.raises(ValueError, match="Conflicting"):
        verify_file(path, TASKS[0])


@pytest.mark.parametrize(
    "name, stem, last",
    [
        (CUBES, "Cubes-Colors", 19),
        ("colors_pairs", "Primitives-Color-Shape", 35),
        ("colors_core", "Primitives-Color-Shape-Space", 35),
        ("colors_order_language", "Primitives-Order", 79),
        ("colors_length", "Primitives-Length", 35),
        (MATCHED, "Primitives-Contrasts", 119),
    ],
)
def test_title_prefix_and_id_resolve_the_same_collection(tmp_path, name, stem, last):
    files = colors.training_files(name)
    for alias in (stem, colors.describe(name).title):
        assert colors.training_files(alias) == files
        assert colors.training_plan(alias).suite == name
    assert [r["file"] for r in files] == [
        f"{stem}_{i:03d}.hdf5" for i in range(last + 1)
    ]
    selected = colors.fetch_training(stem, last, root=tmp_path, dry_run=True)
    assert selected["files"][0]["file"] == files[-1]["file"]
    assert selected["root"] == str(tmp_path / stem)


def test_tray_update_uses_the_same_number_without_changing_other_tasks(tmp_path):
    root = tmp_path / "Primitives-Contrasts"
    root.mkdir()
    tid = TASKS[0]
    old = root / f"colors_matched_{tid:02d}_demo.hdf5"
    old.touch()
    current = root / f"Primitives-Contrasts_{tid:03d}.hdf5"
    current.touch()
    control = root / "Primitives-Contrasts_000.hdf5"
    control.touch()
    new = colors.training_plan(MATCHED).open(root=tmp_path)
    assert new.location(MATCHED, tid, 0)[0] == current
    assert new.location(MATCHED, 0, 0)[0] == control
    prior = colors.training_plan(MATCHED, edition="1.0").open(root=tmp_path)
    assert prior.location(MATCHED, tid, 0)[0] == old
    assert prior.location(MATCHED, 0, 0)[0] == control
    from colors.matched_tray import INDEX, is_tray_file
    from colors.demonstrations import MATCHED_INDEX

    (root / MATCHED_INDEX).touch()
    (root / INDEX).touch()
    assert new._evidence(current, MATCHED, tid, 0) == root / INDEX
    assert new._evidence(control, MATCHED, 0, 0) == root / MATCHED_INDEX
    assert is_tray_file(f"colors_matched-tray-1.1-{tid:03d}.hdf5")
    assert not is_tray_file(old.name)
    old.unlink()
    with pytest.raises(FileNotFoundError):
        prior.location(MATCHED, tid, 0)


def test_classic_shard_prefers_canonical_file_to_legacy_alias(tmp_path):
    folder = tmp_path / "colors_pairs"
    folder.mkdir()
    old = folder / "colors_pairs-classic-1.1-000.hdf5"
    old.touch()
    data = colors.load_training("Primitives-Color&Shape", root=tmp_path)
    ref = next(data.scene_refs())[0]
    assert data.location(*ref)[0] == old
    current = folder / "Primitives-Color-Shape_000.hdf5"
    current.touch()
    assert data.location(*ref)[0] == current
