"""Check matched instruction sets directly against the evaluation plans."""

from collections import Counter, defaultdict
from itertools import permutations

import pytest

from colors import evaluation_plan
from colors.evaluate import horizon
from colors.station import digest


@pytest.mark.parametrize(
    "name, episodes, pairs",
    [
        ("CUBES-COLORS", 60, 120),
        ("colors_questions", 40, 120),
        ("colors_compass", 10, 90),
        ("colors_twins", 2, 2),
        ("colors_length", 64, 1248),
        ("colors_order_language", 72, 1656),
    ],
)
def test_different_instructions_share_scene_and_duration(name, episodes, pairs):
    scenes = defaultdict(list)
    for case in evaluation_plan(name):
        if case.kind == "main":
            task = case.task
            key = digest(task.record()["objects"]), horizon(task)
            scenes[key].append(task)
    matched = [tasks for tasks in scenes.values() if len(tasks) > 1]
    assert sum(map(len, matched)) == episodes

    contrasts = Counter()
    for group in matched:
        for a, b in permutations(group, 2):
            assert a.language != b.language and a.steps != b.steps
            same_first = a.steps[0][0] == b.steps[0][0]
            same_goal = sorted(a.steps) == sorted(b.steps)
            contrasts[same_first, same_goal] += 1
    assert sum(contrasts.values()) == pairs
    if name == "colors_order_language":
        assert contrasts[True, True] > 0 and contrasts[False, True] > 0
        assert all(same_goal for _, same_goal in contrasts)
    if name == "CUBES-COLORS":
        assert contrasts == {(False, False): pairs}
