"""Fixed evaluation rosters and matched summaries shared by all release suites."""

from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass

from .benchmark import load
from .catalog import describe
from .cubes import SUITE as CUBES
from .evaluate import horizon
from .protocol import require
from .station import digest


@dataclass(frozen=True)
class Case:
    suite: str
    split: str
    task_id: int
    kind: str
    task: object

    @property
    def key(self):
        return self.task.episode_id

    def record(self):
        return dict(
            suite=self.suite,
            split=self.split,
            task_id=self.task_id,
            kind=self.kind,
            episode_id=self.key,
            task_digest=digest(self.task.record()),
            steps=horizon(self.task),
        )


def evaluation_plan(name, *, split=None, paraphrases=False):
    """Return a canonical roster. Training tasks cannot be evaluation cases."""
    spec = describe(name)
    name = spec.name
    require(
        type(paraphrases) is bool
        and (not paraphrases or (name == "colors_order_language" and split != "val")),
        "Paraphrases are an evaluation-only order diagnostic",
    )
    require(
        split is None or (split in spec.splits and split != "train"),
        f"Unknown evaluation partition for {name}",
    )
    if name == CUBES:
        from .cube_trials import cases

        rows = tuple(Case(name, "test", i, kind, t) for i, kind, t in cases())
    else:
        groups = (split,) if split else spec.evaluations
        rows = tuple(
            Case(name, group, i, kind, t)
            for group in groups
            for kind in (("main", "paraphrase") if paraphrases else ("main",))
            for i, t in enumerate(
                load(
                    name,
                    split=group,
                    template="reversed-mention" if kind == "paraphrase" else None,
                )
            )
        )
    require(
        len({r.key for r in rows}) == len(rows) > 0,
        "Unexpected duplicate evaluation task",
    )
    return rows


def group_name(case):
    if case.suite == CUBES:
        return case.kind
    return case.split if case.kind == "main" else case.split + "-" + case.kind


def _stats(rows):
    failures = Counter()
    for r in rows:
        if not r["strict"]:
            reason = r.get("failure")
            if not reason:
                reason = (
                    "no_selection"
                    if r["first"] is None
                    else "wrong_first"
                    if not r["first_correct"]
                    else "wrong_process"
                    if not r["process"]
                    else "terminal_failure"
                )
            failures[reason] += 1
    totals = {
        m: sum(r[m] for r in rows)
        for m in ("first_correct", "process", "final", "strict", "masked")
    }
    return dict(
        n=len(rows),
        **totals,
        strict_rate=totals["strict"] / len(rows),
        masked_given_final=dict(n=totals["final"], masked=totals["masked"]),
        final_given_first=dict(
            n=totals["first_correct"],
            passed=sum(r["first_correct"] and r["final"] for r in rows),
        ),
        no_selection=sum(
            r["first"] is None and not r.get("policy_error") for r in rows
        ),
        wrong_first=sum(
            r["first"] is not None and not r["first_correct"] for r in rows
        ),
        policy_errors=sum(bool(r.get("policy_error")) for r in rows),
        failures=dict(failures),
    )


def _matched(groups, size):
    require(
        groups and all(len(g) == size for g in groups), "Incomplete matched comparison"
    )
    return dict(
        n=len(groups),
        size=size,
        all_strict=sum(all(r["strict"] for r in g) for g in groups),
        all_first_correct=sum(all(r["first_correct"] for r in g) for g in groups),
    )


def _same_start(pairs):
    return len({(r["initial_physics"], r["image_digest"]) for r in pairs}) == 1


def _cube_control(items):
    from .cube_trials import summarize

    by_id = defaultdict(list)
    rows = []
    for c, r in items:
        t = c.task
        row = dict(
            r,
            kind=c.kind,
            task_id=c.task_id,
            color=t.target_color,
            slot=t.colors.index(t.target_color),
        )
        by_id[c.task_id].append(row)
        rows.append(row)
    for group in by_id.values():
        main = [r for r in group if r["kind"] == "main"]
        swap = next(r for r in group if r["kind"] == "swap")
        require(
            _same_start(main)
            and main[0]["initial_physics"] == swap["initial_physics"]
            and main[0]["image_digest"] != swap["image_digest"],
            "Unmatched cube intervention",
        )
    return summarize(rows)


def _order_control(items):
    parity_pairs = defaultdict(list)
    templates = defaultdict(list)
    layouts = defaultdict(list)
    for c, r in items:
        t = c.task
        if c.kind == "main":
            parity_pairs[t.record()["pair_id"]].append(r)
        templates[(t.family, t.order)].append(r)
        layouts[t.family].append(r)
    require(all(_same_start(g) for g in layouts.values()), "Order reset mismatch")
    result = {"layouts": len(layouts)}
    if {c.split for c, _ in items} == {"id", "test"}:
        result["adjacent_swaps"] = _matched(list(parity_pairs.values()), 2)
    if any(c.kind == "paraphrase" for c, _ in items):
        result["paraphrases"] = _matched(list(templates.values()), 2)
    return result


def _core_control(items):
    from .statistics import summarize_contrast

    tasks = []
    rows = []
    for case, row in items:
        t = case.task
        tasks.append(t.record())
        rows.append(
            dict(
                row,
                level=t.level,
                cell=t.cell,
                family=t.family,
                recovered=row.get("recovered", False),
                failure=row.get("failure"),
                destination_error_mm=row.get("destination_error_mm"),
            )
        )
    return summarize_contrast(tasks, rows)


def summarize(plan, rows):
    """Require one result per case. Never silently drop errors or merge probes."""
    require(plan and len(rows) == len(plan), "Incomplete evaluation")
    require(
        all(
            isinstance(r, Mapping) and isinstance(r.get("episode_id"), str)
            for r in rows
        ),
        "Missing episode identity",
    )
    index = {r["episode_id"]: r for r in rows}
    require(
        len(index) == len(plan) and set(index) == {c.key for c in plan},
        "Duplicate, missing or unknown outcome",
    )
    name = plan[0].suite
    groups = defaultdict(list)
    items = []
    for case in plan:
        r = index[case.key]
        require(
            case.suite == name
            and "first" in r
            and (r.get("failure") is None or isinstance(r["failure"], str))
            and all(
                type(r.get(k)) is bool
                for k in ("first_correct", "process", "final", "strict", "masked")
            )
            and r["strict"] == (r["final"] and r["process"])
            and r["masked"] == (r["final"] and not r["process"])
            and not (r.get("policy_error") and r["strict"]),
            "Invalid episode outcome",
        )
        groups[group_name(case)].append(r)
        items.append((case, r))
    summary = dict(
        suite=name,
        protocol=describe(name).protocol,
        complete=True,
        planned=len(plan),
        completed=len(plan),
        missing=0,
        groups={k: _stats(v) for k, v in groups.items()},
    )
    if name == "colors_matched":
        from .matched_scores import paired_scores

        summary["paired"] = paired_scores(items)
    elif name == CUBES:
        summary["paired"] = _cube_control(items)
    elif name == "colors_core" and set(groups) == {"id", "test"}:
        summary["contrast"] = _core_control(items)
    elif name == "colors_order_language":
        summary["paired"] = _order_control(items)
    elif name == "colors_length":
        require(_same_start(rows), "Length reset mismatch")
        summary["by_length"] = {
            str(n): _stats([r for c, r in items if len(c.task.steps) == n])
            for n in sorted({len(c.task.steps) for c, _ in items})
        }
    elif name in ("colors_questions", "colors_compass", "colors_twins"):
        blocks = defaultdict(list)
        for c, r in items:
            blocks[c.task.family].append(r)
        if name == "colors_twins":
            a, b, c = rows_in_order = [r for _, r in items]
            require(
                _same_start((b, c))
                and a["initial_physics"] == b["initial_physics"]
                and a["image_digest"] != b["image_digest"],
                "Stacking reset mismatch",
            )
            summary["paired"] = dict(
                swap=_matched([rows_in_order[:2]], 2),
                destination=_matched([rows_in_order[1:]], 2),
            )
        else:
            require(
                all(_same_start(g) for g in blocks.values()),
                "Counterfactual reset mismatch",
            )
            summary["paired"] = _matched(
                list(blocks.values()), 4 if name == "colors_questions" else 10
            )
    return summary
