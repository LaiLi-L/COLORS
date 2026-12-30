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
    total = episodes = updated = reused = 0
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
            if name == MATCHED and i not in TASKS:
                assert f["tag"] == "v1.0.0"
                reused += 1
            else:
                assert f["tag"] == "v1.2.0"
                updated += 1
            total += f["bytes"]
            episodes += f["episodes"]
    assert (updated, reused, total, episodes) == (220, 108, 49346190823, 20520)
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
    assert "CUBES-COLORS-classic-1.1-000.hdf5" in capsys.readouterr().out
    main(args + ["--task-id", "0"])
    assert "cubes_00_demo.hdf5" in capsys.readouterr().out
    for extra in (["1.0", "--shard", "0"], ["1.2", "--task-id", "0"]):
        with pytest.raises(SystemExit):
            main(args + ["--edition", *extra])
    assert not list(tmp_path.iterdir())


def test_mixed_release_fetch_checks_both_origins_and_resumes(tmp_path, monkeypatch):
    a = b"paired control episode"
    b = b"updated tray episode"
    rows = [
        dict(
            file=f"fixture_{i}.hdf5",
            tag=tag,
            bytes=len(raw),
            sha256=sha256(raw).hexdigest(),
            episodes=1,
            shard=i,
        )
        for i, (raw, tag) in enumerate(((a, "v1.0.0"), (b, "v1.2.0")))
    ]
    monkeypatch.setattr(download, "training_files", lambda _: [dict(x) for x in rows])
    monkeypatch.setattr(fetch, "RESOURCES", tmp_path)
    monkeypatch.setenv("COLORS_TRAINING_DATA", str(tmp_path / "data"))
    for row, label in zip(rows, ("matched", "training")):
        pins = dict(block_bytes=fetch.BLOCK_BYTES, files={row["file"]: [row["sha256"]]})
        (tmp_path / (label + "-ranges.json")).write_text(json.dumps(pins), "utf8")
    called = []
    interrupted = True

    def transfer(target, row, tag):
        called.append((tag, target.name))
        assert tag == row["tag"]

        def read(start, stop, dest):
            if tag == "v1.2.0" and interrupted:
                raise TimeoutError
            dest.write((a if tag == "v1.0.0" else b)[start:stop])
            return True

        return read

    monkeypatch.setattr(fetch, "_transfer", transfer)
    monkeypatch.setattr(fetch, "_release", lambda tag: tag)
    with pytest.raises(ValueError, match="interrupted"):
        colors.fetch_training(MATCHED, None)
    expected = tmp_path / "data" / MATCHED
    assert (expected / rows[0]["file"]).read_bytes() == a
    assert not (expected / rows[1]["file"]).exists()
    interrupted = False
    result = colors.fetch_training(MATCHED, None)
    assert [f["status"] for f in result["files"]] == ["verified", "installed"]
    assert result["bytes"] == len(b)
    assert [t for t, _ in called] == ["v1.0.0", "v1.2.0", "v1.2.0"]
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
