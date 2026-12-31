"""Check proposed mixtures of complete training splits against held-out concepts."""

from .benchmark import load
from .catalog import describe, list_suites
from .corpus import layout_key
from .protocol import require

TARGETS = (
    "colors_pairs",
    "colors_core",
    "colors_order_language",
    "colors_length",
    "colors_matched",
)


def _attributes(task):
    return _record_attributes(task.record())


def _record_attributes(record):
    objects = {o["name"]: (o["color"], o["shape"]) for o in record["objects"]}
    # Object IDs change across scenes. Keep destinations: a pad is not a platform.
    plan = tuple(
        (*objects[obj], relation, anchor) for obj, relation, anchor in record["steps"]
    )
    return set(objects.values()), plan, layout_key(record)


def _training(source):
    suite = load(source, split="train")
    for i in range(len(suite)):
        for j in range(describe(source).demos_per_task):
            yield i, j, suite.get_demo_task(i, j)


def check_mixture(suite, train, *, edition=None, classic_plan=None):
    """Check semantic exposure in the release plans, without accessing robot data.

    Check the published 1.2 collection by default. A custom classic_plan
    selects its own files. Explicit archival editions use their own registry.
    Counts use distinct held-out keys. Each hit retains the first training demo
    and one test episode with the same key. A match need not have the same pixels.
    """
    require(suite in TARGETS, "Choose a suite with held-out combinations")
    require(not isinstance(train, str), "Pass a list of training suites")
    train = tuple(train)
    require(
        train
        and len(set(train)) == len(train)
        and set(train) <= set(list_suites(category="benchmark", series="all")),
        "Expected distinct training suites",
    )
    require(edition in (None, "1.0", "1.2"), "Unknown training data edition")
    require(
        edition is None or classic_plan is None,
        "Choose a registered data edition or a custom plan",
    )
    if edition == "1.2" or (edition is None and classic_plan is None):
        from pathlib import Path

        classic_plan = Path(__file__).with_name("resources") / "classic-plan.json"
    catalog = None
    if classic_plan is not None:
        from .training_design import COPIES, read_plan, planned_tasks

        catalog = read_plan(classic_plan)
    pairs = suite == "colors_pairs"
    length = suite == "colors_length"
    goals, layouts = {}, {}
    for t in load(suite, split="test"):
        _, plan, layout = _attributes(t)
        goals.setdefault(plan[0][:2] if pairs else plan, t.episode_id)
        layouts.setdefault(layout, t.episode_id)
    sources = {}
    total = set()
    overlap = False
    for source in train:
        hits, segments, scenes = {}, {}, {}
        episodes = too_long = 0
        if catalog is not None and source in COPIES:
            tasks = planned_tasks(catalog, source)
            expected = len(load(source, split="train")) * COPIES[source]
        else:
            tasks = _training(source)
            expected = describe(source).demonstrations
        for i, j, t in tasks:
            visible, plan, layout = _attributes(t)
            episodes += 1
            ref = dict(task_id=i, demo_id=j, episode_id=t.episode_id)
            if layout in layouts:
                scenes.setdefault(layout, dict(**ref, test_episode=layouts[layout]))
            for key in visible if pairs else (plan,):
                if key in goals:
                    hits.setdefault(key, dict(**ref, test_episode=goals[key], key=key))
            if length and len(plan) > 2:
                too_long += 1
                for size in range(3, len(plan)):
                    for start in range(len(plan) - size + 1):
                        key = plan[start : start + size]
                        if key in goals:
                            segments.setdefault(
                                key,
                                dict(
                                    **ref, test_episode=goals[key], key=key, start=start
                                ),
                            )
        require(episodes == expected, "Incomplete training plan")
        total.update(hits)
        overlap |= bool(hits or scenes or too_long)
        sources[source] = dict(
            episodes=episodes,
            exposed=len(hits),
            witnesses=[hits[k] for k in sorted(hits)],
            shared_layouts=len(scenes),
            layout_examples=list(scenes.values())[:1],
        )
        if length:
            sources[source].update(
                longer_than_two=too_long,
                including_contiguous_segments=len(hits.keys() | segments.keys()),
                segment_witnesses=[segments[k] for k in sorted(segments)],
            )
    result = dict(
        suite=suite,
        split="test",
        unit="visible_color_shape" if pairs else "ordered_target_plan",
        held_out=len(goals),
        exposed=len(total),
        overlap=overlap,
        sources=sources,
    )
    if catalog is not None:
        result.update(
            classic_version=catalog["version"], classic_checksum=catalog["checksum"]
        )
    return result
