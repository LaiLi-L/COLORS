"""Target-specific training plans. Planning needs only the frozen task registries."""

from dataclasses import dataclass, field
from functools import lru_cache
import json
from pathlib import Path

from .assessment import evaluation_plan
from .benchmark import suite_name
from .catalog import describe
from .cubes import SUITE as CUBES
from .matched import NAME as MATCHED
from .mixture import _attributes, _record_attributes, _training
from .protocol import require
from .station import canonical, digest
from .training_design import (
    COPIES,
    CORE,
    LENGTH,
    ORDER,
    PAIRS,
    planned_tasks,
    read_plan,
    scenes,
)

PROTOCOLS = ("independent", "joint")
EDITIONS = ("1.0", "1.2")
SOURCES = (*COPIES, MATCHED)
SCHEMA = "colors-training-plan-1"
_CLASSIC_PLAN = Path(__file__).with_name("resources") / "classic-plan.json"
_UNITS = {
    CUBES: "layout",
    PAIRS: "visible_color_shape",
    CORE: "commanded_color_shape_destination",
    ORDER: "ordered_target_plan",
    LENGTH: "length_above_two",
    MATCHED: "commanded_color_shape_destination",
}


@dataclass(frozen=True)
class _Row:
    ref: tuple
    task_digest: str
    visible: frozenset
    steps: tuple
    layout: str


@lru_cache(maxsize=12)
def _source(edition, name):
    """Group by actual physical objects. Families can span multiple cube resets."""
    classic = edition == "1.2" and name in COPIES
    if classic:
        plan = read_plan(_CLASSIC_PLAN)
        tasks = planned_tasks(plan, name)
    else:
        tasks = _training(name)
    groups = {}
    refs = set()
    for tid, did, task in tasks:
        record = task.record()
        visible, steps, layout = _record_attributes(record)
        ref = (name, tid, did)
        require(ref not in refs, "Repeated training reference")
        refs.add(ref)
        row = _Row(ref, digest(record), frozenset(visible), steps, layout)
        groups.setdefault(digest(record["objects"]), []).append(row)
    spec = describe(name)
    copies = COPIES[name] if classic else spec.demos_per_task
    require(
        refs
        == {(name, i, j) for i in range(spec.splits["train"]) for j in range(copies)},
        "Incomplete training registry",
    )
    blocks = tuple(tuple(rows) for rows in groups.values())
    if classic or name == MATCHED:
        if classic:
            expected = (s.refs for s in scenes(name))
        else:
            from .matched_data import _cohorts

            expected = _cohorts().values()
        require(
            {frozenset(r.ref[1:] for r in g) for g in blocks}
            == {frozenset(g) for g in expected},
            "Physical scene groups changed",
        )
    return blocks


@dataclass(frozen=True)
class _Guard:
    suite: str
    test: frozenset
    validation: frozenset
    layouts: frozenset
    roster: str

    def hits(self, row):
        # A visible distractor discloses a colour/shape pairing. A destination
        # requires an actual instruction, including one embedded in a longer task.
        if self.suite == CUBES:
            return frozenset()
        if self.suite == PAIRS:
            return row.visible
        if self.suite in (CORE, MATCHED):
            return frozenset(row.steps)
        return frozenset((row.steps,))

    def blocked(self, row):
        keys = self.hits(row)
        return (
            row.layout in self.layouts
            or self.suite == LENGTH
            and len(row.steps) > 2
            or not self.test.isdisjoint(keys)
            or not self.validation.isdisjoint(keys)
        )


@lru_cache(maxsize=len(SOURCES))
def _guard(suite):
    """Protect novel validation concepts and every evaluation reset, including ID."""
    cases = evaluation_plan(suite, paraphrases=suite == ORDER)
    if "val" in describe(suite).splits:
        cases += evaluation_plan(suite, split="val")
    test, validation, layouts = set(), set(), set()
    for case in cases:
        _, steps, layout = _attributes(case.task)
        layouts.add(layout)
        if suite == CUBES or case.split == "id":
            continue
        if case.split == "val" and suite not in (PAIRS, CORE):
            continue  # These validation splits intentionally use familiar concepts.
        dest = test if case.split == "test" else validation
        if suite == PAIRS:
            dest.add(steps[0][:2])
        elif suite in (CORE, MATCHED):
            dest.add(steps[0])
        else:
            dest.add(steps)
    require(test.isdisjoint(validation), "Overlapping held-out concepts")
    return _Guard(
        suite,
        frozenset(test),
        frozenset(validation),
        frozenset(layouts),
        digest([c.record() for c in cases]),
    )


@dataclass(frozen=True)
class TrainingPlan:
    """Immutable selection of complete resets. Every reference includes its source suite."""

    suite: str
    protocol: str
    edition: str
    sources: tuple
    _groups: tuple = field(repr=False)
    _receipt: str = field(repr=False)

    @property
    def demonstrations(self):
        return sum(map(len, self._groups))

    @property
    def checksum(self):
        return self.manifest()["checksum"]

    def scene_refs(self):
        """Yield complete groups of (source, task_id, demo_id) for worker sharding."""
        for group in self._groups:
            yield tuple(r.ref for r in group)

    def refs(self):
        """Yield retained references in stable source and reset order."""
        for group in self.scene_refs():
            yield from group

    def manifest(self):
        """Return a portable receipt with no local paths or hidden example answers."""
        return json.loads(self._receipt)

    def binding(self):
        """Bind evaluation to the selected release, target, source set and row hashes."""
        expected = training_plan(
            self.suite, self.protocol, sources=self.sources, edition=self.edition
        )
        require(self == expected, "Training selection changed")
        info = self.manifest()
        return {
            k: info[k]
            for k in ("schema", "suite", "protocol", "edition", "sources", "checksum")
        }

    def write(self, path):
        """Save a reproducible manifest without overwriting a previous selection."""
        with Path(path).open("x", encoding="utf8", newline="\n") as f:
            f.write(json.dumps(self.manifest(), sort_keys=True, indent=2) + "\n")

    def open(self, *, root=None, original_root=None):
        from .protocol_reader import ProtocolReader

        return ProtocolReader(self, root, original_root)


def _selection(suite, protocol, sources):
    require(
        isinstance(suite, str) and suite in SOURCES, "Choose a benchmark training suite"
    )
    require(protocol in PROTOCOLS, "Choose independent or joint")
    if sources is None:
        return (suite,) if protocol == "independent" else SOURCES
    require(
        isinstance(sources, (tuple, list))
        and sources
        and all(isinstance(s, str) for s in sources),
        "Use a nonempty list of source suites",
    )
    names = tuple(map(suite_name, sources))
    require(
        len(set(names)) == len(names) and set(names) <= set(SOURCES),
        "Choose distinct benchmark source suites",
    )
    require(suite in names, "Include the target suite in sources")
    require(
        (len(names) == 1) == (protocol == "independent"),
        "Independent takes only the target. Joint requires at least one other suite",
    )
    return tuple(n for n in SOURCES if n in names)


def training_plan(suite, protocol="independent", *, sources=None, edition="1.2"):
    """Plan training for one evaluation target, without loading pixels or robot data.

    Independent uses only the target. Joint defaults to all six sources. If
    provided, sources is the complete list including the target. Choose edition
    '1.0' for the original release or '1.2' for the expanded data and revised trays.
    """
    suite = suite_name(suite)
    names = _selection(suite, protocol, sources)
    require(edition in EDITIONS, "Unknown training data edition")
    return _plan(suite, protocol, names, edition)


@lru_cache(maxsize=24)
def _plan(suite, protocol, names, edition):
    guard = _guard(suite)
    kept, stats = [], {}
    test_keys, val_keys = set(), set()
    for name in names:
        blocks = _source(edition, name)
        accepted, direct, layout_hits, long = [], 0, 0, 0
        test, val = set(), set()
        for group in blocks:
            drop = False
            for row in group:
                keys = guard.hits(row)
                test.update(guard.test.intersection(keys))
                val.update(guard.validation.intersection(keys))
                layout_hits += row.layout in guard.layouts
                long += suite == LENGTH and len(row.steps) > 2
                if guard.blocked(row):
                    direct += 1
                    drop = True
            if not drop:
                accepted.append(group)
        require(
            name != suite or not direct,
            "Target training split violates its own holdout",
        )
        offered, selected = sum(map(len, blocks)), sum(map(len, accepted))
        stats[name] = dict(
            available=offered,
            kept=selected,
            removed=offered - selected,
            direct=direct,
            companions=offered - selected - direct,
            groups=len(blocks),
            kept_groups=len(accepted),
            test_exposed=len(test),
            validation_exposed=len(val),
            layout_hits=layout_hits,
            overlong=long,
            bindings=digest(
                [[(r.ref, r.task_digest) for r in group] for group in blocks]
            ),
            selection=digest([[r.ref for r in group] for group in accepted]),
        )
        kept.extend(accepted)
        test_keys.update(test)
        val_keys.update(val)
    require(
        protocol != "joint" or any(n != suite and stats[n]["kept"] for n in names),
        "No additional source survives filtering. Use Independent or add a source",
    )
    remaining = {key for group in kept for row in group for key in guard.hits(row)}
    test_after = len(guard.test & remaining)
    validation_after = len(guard.validation & remaining)
    layouts_after = sum(row.layout in guard.layouts for group in kept for row in group)
    require(
        not (test_after or validation_after or layouts_after)
        and (
            suite != LENGTH or all(len(r.steps) <= 2 for group in kept for r in group)
        ),
        "Retained a protected evaluation concept or layout",
    )
    receipt = dict(
        schema=SCHEMA,
        suite=suite,
        protocol=protocol,
        edition=edition,
        sources=names,
        roster=guard.roster,
        unit=_UNITS[suite],
        protected_layouts=len(guard.layouts),
        held_out=len(guard.test),
        validation_held_out=len(guard.validation),
        test_exposed_before=len(test_keys),
        validation_exposed_before=len(val_keys),
        test_exposed_after=test_after,
        validation_exposed_after=validation_after,
        layout_hits_after=layouts_after,
        available=sum(s["available"] for s in stats.values()),
        kept=sum(map(len, kept)),
        kept_groups=len(kept),
        breakdown=stats,
    )
    receipt["checksum"] = digest(receipt)
    return TrainingPlan(
        suite, protocol, edition, names, tuple(kept), canonical(receipt)
    )


def read_training_plan(path):
    """Rebuild from the local registry. A supplied list of 'safe' rows is never trusted."""
    receipt = json.loads(Path(path).read_bytes())
    require(
        isinstance(receipt, dict) and receipt.get("schema") == SCHEMA,
        "Invalid training manifest",
    )
    plan = training_plan(
        receipt.get("suite"),
        receipt.get("protocol"),
        sources=receipt.get("sources"),
        edition=receipt.get("edition"),
    )
    require(
        canonical(receipt) == plan._receipt,
        "Training manifest differs from the registry",
    )
    return plan
