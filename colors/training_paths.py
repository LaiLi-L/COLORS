"""Stable suite-based names for published training shards."""

from functools import lru_cache
from pathlib import Path

from .catalog import describe, list_suites
from .protocol import require


@lru_cache(maxsize=6)
def suite_stem(name):
    # Release assets use a hyphen for the ampersands in the two composite titles.
    spec = describe(name)
    require(spec.demonstrations > 0, "Expected a training suite")
    return spec.title.replace("&", "-")


@lru_cache(maxsize=1)
def suite_ids():
    ids = {}
    for name in list_suites(category="benchmark", series="all"):
        for key in (describe(name).title, suite_stem(name)):
            require(ids.setdefault(key, name) == name, "Conflicting suite filenames")
    return ids


def training_filename(name, number):
    require(type(number) is int and 0 <= number <= 999, "Invalid shard number")
    return f"{suite_stem(name)}_{number:03d}.hdf5"


def suite_directory(root, name):
    """Prefer the published folder. Existing protocol-ID folders still work."""
    root = Path(root).expanduser()
    preferred = root / suite_stem(name)
    if preferred.is_dir() or preferred.is_symlink():
        return preferred
    if (root / name).is_dir():
        return root / name
    return preferred


def available_file(folder, name, number, previous):
    """Only consult an earlier filename when the canonical entry is absent."""
    path = folder / training_filename(name, number)
    if path.exists() or path.is_symlink():
        return path
    old = folder / previous
    return old if old.is_file() else path
