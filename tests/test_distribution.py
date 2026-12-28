"""Check that release files come from the source inventory and matching wheel."""

from zipfile import ZipFile

import pytest

from scripts import package_local


def source_tree(root):
    files = [*package_local.TOP, "colors/__init__.py", "docs/README.md"]
    for name in files:
        path = root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text("source", encoding="utf8")
    (root / "SHA256SUMS").write_text(
        "".join("0" * 64 + "  " + name + "\n" for name in files), encoding="utf8"
    )
    return set(files)


def test_packaging_uses_only_listed_files(tmp_path, monkeypatch):
    files = source_tree(tmp_path)
    (tmp_path / "docs/notes.md").write_text("scratch", encoding="utf8")
    assert set(package_local.source_paths(tmp_path)) == files
    (tmp_path / ".git").mkdir()

    def git(args, *, cwd):
        assert cwd == tmp_path and args[:2] == ["git", "ls-files"]
        return ("\0".join(files) + "\0").encode()

    monkeypatch.setattr(package_local.subprocess, "check_output", git)
    assert set(package_local.source_paths(tmp_path)) == files


def test_distribution_rejects_extra_or_mismatched_modules(tmp_path):
    source_tree(tmp_path)
    wheel = tmp_path / "colors_bench-test.whl"
    for content, extra in [
        ("different", ""),
        ("source", "colors/other.py"),
        ("source", "other/file.txt"),
    ]:
        with ZipFile(wheel, "w") as output:
            output.writestr("colors/__init__.py", content)
            if extra:
                output.writestr(extra, "")
        with pytest.raises(ValueError, match="Source and wheel"):
            package_local.sources(tmp_path, wheel)


def test_distribution_rejects_escaping_paths(tmp_path):
    source_tree(tmp_path)
    with (tmp_path / "SHA256SUMS").open("a", encoding="utf8") as output:
        output.write("0" * 64 + "  docs/../../outside.md\n")
    with pytest.raises(ValueError, match="Invalid source path"):
        package_local.source_paths(tmp_path)
