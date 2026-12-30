"""The release catalog. All entries have a fixed protocol and an offline loader."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .cubes import SUITE as CUBES, REVISION
from .protocol import require

CORE_ROOT = Path(__file__).parent / "resources" / "core"
CORE_DIGEST = "c19b3ae1be359b6da3e160357e2568ec68e0ef6f53f9dd52981b727ac5decbcf"


@dataclass(frozen=True)
class SuiteSpec:
    """name is the persistent protocol ID. title is the human-facing suite name."""

    name: str
    title: str
    protocol: str
    question: str
    axes: tuple[str, ...]
    partitions: tuple[tuple[str, int], ...]
    evaluations: tuple[str, ...]
    demonstrations: int = 0
    shard_size: int = 0

    @property
    def category(self):
        return "benchmark" if self.demonstrations else "diagnostic"

    @property
    def splits(self):
        return dict(self.partitions)

    @property
    def demos_per_task(self):
        return self.demonstrations // self.splits["train"] if self.demonstrations else 0

    def record(self):
        return dict(
            name=self.name,
            title=self.title,
            category=self.category,
            question=self.question,
            protocol=self.protocol,
            axes=self.axes,
            splits=self.splits,
            evaluations=self.evaluations,
            demonstrations=self.demonstrations,
            demos_per_task=self.demos_per_task,
        )


def _diagnostic(name, title, question, axes, count):
    return SuiteSpec(
        name,
        title,
        name + "-0.1",
        question,
        axes,
        (("diagnostic", count),),
        ("diagnostic",),
    )


_ENTRIES = (
    SuiteSpec(
        CUBES,
        "Cubes-Colors",
        REVISION,
        "Does the grasp follow the named colour when colours exchange places?",
        ("color", "space"),
        (("train", 20), ("test", 20)),
        ("test",),
        1000,
        1,
    ),
    SuiteSpec(
        "colors_pairs",
        "Primitives-Color&Shape",
        "pairs-visual-strict-0.1",
        "Can the robot select a colour and shape that never appeared together in training?",
        ("color", "shape", "space"),
        (("train", 180), ("val", 60), ("id", 60), ("test", 60)),
        ("id", "test"),
        180,
        20,
    ),
    SuiteSpec(
        "colors_core",
        "Primitives-Color&Shape&Space",
        "station-0.2",
        "Can familiar pairs form a new triple as the distractor gets more similar?",
        ("color", "shape", "space"),
        (("train", 180), ("val", 60), ("id", 540), ("test", 540)),
        ("id", "test"),
        180,
        20,
    ),
    SuiteSpec(
        "colors_order_language",
        "Primitives-Order",
        "order-language-0.1",
        "Does the first action follow the requested order even when the end state is identical?",
        ("operation", "sequence"),
        (("train", 12), ("val", 12), ("id", 36), ("test", 36)),
        ("id", "test"),
        120,
        1,
    ),
    SuiteSpec(
        "colors_length",
        "Primitives-Length",
        "length-0.1",
        "Do one- and two-step instructions transfer to three or four steps?",
        ("operation", "sequence"),
        (("train", 16), ("val", 16), ("id", 16), ("test", 48)),
        ("id", "test"),
        160,
        1,
    ),
    _diagnostic(
        "colors_questions",
        "Same Scene",
        "Which of four objects is selected as only the words change?",
        ("color", "shape"),
        40,
    ),
    _diagnostic(
        "colors_compass",
        "Destinations",
        "Does one object reach each of ten destinations?",
        ("space", "operation"),
        10,
    ),
    _diagnostic(
        "colors_twins",
        "Stacking",
        "Does the second action refer to the object moved in the first?",
        ("color", "space", "operation", "sequence"),
        3,
    ),
)
_INDEX = {entry.name: entry for entry in _ENTRIES}


def _matched_spec():
    from .matched import VERSION, TITLE, NAME, CELLS, REPEATS

    return SuiteSpec(
        NAME,
        TITLE,
        VERSION,
        "Which single change breaks a policy on an otherwise identical scene?",
        ("color", "shape", "space"),
        (("train", len(CELLS)), ("val", 120), ("id", 1440), ("test", 1440)),
        ("id", "test"),
        len(CELLS) * REPEATS,
        1,
    )


def list_suites(*, category=None, series="classic"):
    """Discover the classic release, the matched series or both."""
    require(series in ("classic", "matched", "all"), "Unknown series")
    require(category in (None, "benchmark", "diagnostic"), "Unknown suite category")
    entries = () if series == "matched" else _ENTRIES
    if series != "classic":
        entries += (_matched_spec(),)
    return tuple(spec.name for spec in entries if category in (None, spec.category))


def describe(name):
    from .benchmark import suite_name

    name = suite_name(name)
    if name == "colors_matched":
        return _matched_spec()

    try:
        return _INDEX[name]
    except KeyError:
        raise ValueError(
            f"No release protocol for {name!r}. Choose from {list_suites()}"
        ) from None


@lru_cache(maxsize=1)
def core_tasks():
    """Verify the embedded screen, photometry and every deterministic retry."""
    from .eligibility import load_frozen
    from .station import digest

    require(
        digest((CORE_ROOT / "manifest.jsonl").read_text(encoding="utf8"))
        == CORE_DIGEST,
        "The registered fold-0 challenge changed",
    )
    return tuple(load_frozen(CORE_ROOT))
