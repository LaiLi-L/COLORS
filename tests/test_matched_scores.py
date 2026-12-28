"""Synthetic controls for the registered matched evaluation, without rendering."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from colors import evaluation_plan, evaluate_suite, runner
from colors.assessment import summarize
from colors.matched import NAME, MatchedTask, compare
from colors.station import HORIZON, HZ, digest


def _event(i, kind, obj, **fields):
    return dict(frame=i, t=i / HZ, event=kind, object=obj, **fields)


def _outcome(case, *, blind=False, error=None):
    t = case.task
    start = digest(("physics", t.family))
    row = dict(
        episode_id=t.episode_id,
        initial_physics=start,
        image_digest=digest(("rgb", t.family)),
        policy_error=error,
        actions=0 if error else HORIZON,
    )
    if error:
        row.update(runner._verdict(t, [], error), physics=digest((start, [])))
        return row
    # A prompt-blind controller always takes the leftmost object to the left.
    obj = min(t.objects, key=lambda o: o.xy[0]).name if blind else t.target
    goal = "left" if blind else t.cell[2]
    correct = obj == t.target
    passed = correct and goal == t.cell[2]
    return dict(
        row,
        first=obj,
        first_correct=correct,
        first_place=(obj, goal),
        process=passed,
        final_relation=goal if correct else None,
        final=passed,
        strict=passed,
        masked=False,
        recovered=False,
        failure=None if passed else ("wrong_relation" if correct else "wrong_object"),
        physics=digest((start, obj, goal)),
        events=[
            _event(40, "contact", obj),
            _event(64, "lift", obj),
            _event(150, "release", obj),
            _event(170, "stable_place", obj, relation=goal),
        ],
    )


def test_full_registered_runner_and_partial_coverage(monkeypatch):
    # Keep runner configuration, roster, shuffle, completion and scoring live.
    monkeypatch.setattr(runner, "_execute", lambda c, *args: _outcome(c))
    policy = SimpleNamespace(reset=lambda: None, act=lambda obs: None)
    report = evaluate_suite(NAME, policy)
    assert report["complete"] and report["completed"] == 2880
    paired = report["paired"]
    assert (paired["blocks"], paired["families"], paired["episodes"]) == (
        150,
        360,
        2880,
    )
    assert paired["all_eight"] == dict(n=360, all_strict=360, all_first_correct=360)
    assert paired["all_four"] is None
    assert set(paired["conditions"]) == {"crossed", "control_id", "control_test"}
    for name, scores in paired["conditions"].items():
        assert scores["blocks"] == (30 if name == "crossed" else 60)
        assert (scores["families"], scores["episodes"]) == (120, 960)
        assert scores["all_eight"]["all_strict"] == 120
        assert set(scores["axes"]) == {"color", "shape", "space", "position"}
        for axis, table in scores["axes"].items():
            assert table["n"] == 480
            assert (
                table["strict"]
                == table["first_correct"]
                == dict(
                    both=480, a_only=0, b_only=0, neither=0, discordant=0, both_rate=1.0
                )
            )
            if axis != "position":
                assert table["same_trace"] == dict(n=480, equal=0)
    plan = evaluation_plan(NAME)
    assert paired == summarize(plan[::-1], report["rows"])["paired"]
    partial = runner._finish(
        plan, {plan[0].key: report["rows"][0]}, report["run"], None
    )
    assert partial["missing"] == 2879 and "paired" not in partial


@pytest.mark.parametrize("split", ["id", "test", "val"])
def test_single_split_never_scores_absent_edges_or_incomplete_eights(split):
    plan = evaluation_plan(NAME, split=split)
    paired = summarize(plan, [_outcome(c) for c in plan])["paired"]
    crossed = paired["conditions"]["crossed"]
    assert crossed["all_eight"] is None
    assert all(crossed["axes"][axis] is None for axis in ("color", "shape", "space"))
    if split == "val":
        assert set(paired["conditions"]) == {"crossed"}
        assert paired["episodes"] == 120 and paired["all_eight"] is None
        assert crossed["all_four"]["all_strict"] == 30
        assert crossed["axes"]["position"] is None
    else:
        assert set(paired["conditions"]) == {"crossed", "control_" + split}
        assert paired["episodes"] == 1440 and paired["all_eight"]["n"] == 120
        assert crossed["all_four"]["all_strict"] == 120
        assert crossed["axes"]["position"]["n"] == 240
        control = paired["conditions"]["control_" + split]
        assert all(table["n"] == 480 for table in control["axes"].values())


def test_blind_leftmost_policy_exposes_identical_trace_and_marginal_shortcuts():
    plan = evaluation_plan(NAME)
    rows = [_outcome(c, blind=True) for c in plan]
    paired = summarize(plan, rows[::-1])["paired"]
    assert paired["all_eight"]["all_strict"] == 0
    for scores in paired["conditions"].values():
        for axis, table in scores["axes"].items():
            assert table["strict"]["both"] == 0
            assert table["strict"]["discordant"] == 24
            assert table["strict"]["neither"] == 456
            if axis == "space":
                assert table["first_correct"]["both"] == 120
                assert table["first_correct"]["discordant"] == 0
            else:
                assert table["first_correct"]["both"] == 0
                assert table["first_correct"]["discordant"] == 240
            if axis != "position":
                assert table["same_trace"] == dict(n=480, equal=480)


@pytest.mark.parametrize("passing,side", [("id", "a_only"), ("test", "b_only")])
def test_direction_is_exposure_on_crossed_prompts_and_errors_stay_in_denominator(
    passing, side
):
    plan = evaluation_plan(NAME)
    rows = [_outcome(c, error=None if c.split == passing else "timeout") for c in plan]
    report = summarize(plan, rows)
    assert sum(g["policy_errors"] for g in report["groups"].values()) == 1440
    scores = report["paired"]["conditions"]["crossed"]
    for axis in ("color", "shape", "space"):
        table = scores["axes"][axis]
        assert table["strict"][side] == table["first_correct"][side] == 480
        assert table["same_trace"] == dict(n=0, equal=0)
    assert scores["axes"]["position"]["strict"]["both"] == 240
    assert scores["axes"]["position"]["strict"]["neither"] == 240
    assert scores["by_split"][passing]["position"]["strict"]["both"] == 240


def test_recovery_masked_final_and_wrong_first_have_distinct_scores():
    plan = evaluation_plan(NAME, split="val")
    rows = [_outcome(c) for c in plan]
    wrong = plan[0].task.distractor
    rows[0].update(first=wrong, first_correct=False, recovered=True)
    rows[0]["events"][:0] = [
        _event(10, "contact", wrong),
        _event(15, "lift", wrong),
        _event(20, "release", wrong),
    ]
    rows[4].update(
        first=None,
        first_place=None,
        first_correct=False,
        strict=False,
        failure="no_selection",
        process=False,
        events=[],
        masked=True,
    )
    simultaneous = plan[8].task.distractor
    row = rows[8]
    row.update(first="simultaneous", first_correct=False, recovered=True)
    row["events"][2:2] = [
        _event(64, "lift", simultaneous),
        _event(70, "release", simultaneous),
    ]
    row["events"].insert(1, _event(40, "contact", simultaneous))
    result = summarize(plan, rows)
    assert result["groups"]["val"]["masked"] == 1
    assert result["paired"]["all_four"] == dict(
        n=30, all_first_correct=27, all_strict=29
    )


def test_control_prompt_and_position_pairs_use_distinct_directions():
    plan = evaluation_plan(NAME, split="id")
    # First color, second rotation. Every shape and destination receives the
    # same outcome when these two factors are fixed.
    rows = [
        _outcome(
            c,
            error=None
            if int(c.task.variant) < 4 and c.task.family.endswith("-r1")
            else "invalid_action",
        )
        for c in plan
    ]
    scores = summarize(plan, rows)["paired"]["conditions"]["control_id"]["axes"]
    assert scores["color"]["strict"]["a_only"] == 240
    assert scores["position"]["strict"]["b_only"] == 240
    assert scores["shape"]["strict"]["both"] == scores["space"]["strict"]["both"] == 120


def test_partial_or_modified_registered_rosters_cannot_be_scored():
    plan = evaluation_plan(NAME, split="val")
    rows = [_outcome(c) for c in plan]
    with pytest.raises(ValueError, match="Incomplete"):
        summarize(plan[:-4], rows[:-4])
    with pytest.raises(ValueError, match="Duplicate"):
        summarize(plan, rows[1:] + [rows[1]])
    with pytest.raises(ValueError, match="splits"):
        summarize((replace(plan[0], split="test"), *plan[1:]), rows)
    for change in (
        dict(task_id=1),
        dict(kind="swap"),
        dict(task=replace(plan[0].task, variant="7")),
    ):
        with pytest.raises(ValueError, match="Unregistered"):
            summarize((replace(plan[0], **change), *plan[1:]), rows)


@pytest.mark.parametrize("key", ["initial_physics", "image_digest"])
def test_reset_must_agree_within_a_family_and_change_between_rotations(key):
    plan = evaluation_plan(NAME)
    rows = [_outcome(c) for c in plan]
    task = plan[0].task
    others = {c.key: r for c, r in zip(plan, rows)}
    other = others[compare(task, "color").episode_id]
    other[key] = digest("altered")
    with pytest.raises(ValueError, match="reset mismatch"):
        summarize(plan, rows)
    other[key] = rows[0][key]
    swapped = compare(task, "position").family
    for c, row in zip(plan, rows):
        if c.task.family == swapped:
            row[key] = rows[0][key]
    with pytest.raises(ValueError, match="reused"):
        summarize(plan, rows)


def test_reject_conflicting_trace_or_fabricated_verdict():
    plan = evaluation_plan(NAME, split="val")
    rows = [_outcome(c) for c in plan]
    for change in (
        dict(physics=rows[1]["physics"]),
        dict(image_digest="fake"),
        dict(actions=HORIZON - 1),
        dict(first_correct=False, recovered=True),
        dict(first_place=None),
        dict(final_relation=None),
        dict(events=[]),
        dict(events=rows[0]["events"][1:]),
        dict(events=rows[0]["events"][:2] + rows[0]["events"][3:]),
        dict(events=list(reversed(rows[0]["events"]))),
        dict(recovered=True),
        dict(policy_error="timeout"),
        dict(strict=1),
    ):
        with pytest.raises(ValueError):
            summarize(plan, [dict(rows[0], **change), *rows[1:]])


def test_same_motion_cannot_have_two_incompatible_terminal_relations():
    plan = evaluation_plan(NAME, split="test")
    rows = [_outcome(c, blind=True) for c in plan]
    for c, row in zip(plan, rows):
        if "-control-" in c.key and row["first_correct"] and not row["strict"]:
            row.update(final_relation=c.task.cell[2], final=True, masked=True)
            break
    with pytest.raises(ValueError, match="Conflicting terminal"):
        summarize(plan, rows)


def test_runner_audit_distinguishes_almost_equal_actions(monkeypatch, tmp_path):
    """Use the ordinary trace writer, station judge and file checks on a static scene."""
    np = pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    plan = evaluation_plan(NAME, split="id")
    family = next(c.task.family for c in plan if "-control-" in c.key)
    action = {
        c.task.language: (int(c.task.variant) & 1) * 1e-12
        for c in plan
        if c.task.family == family
    }

    class StaticWorld:
        def __init__(self, task):
            self.task = task
            self.tick = 0
            self.d = SimpleNamespace(
                qpos=np.concatenate(
                    [
                        np.zeros(9),
                        *[[-o.xy[1], o.xy[0], 0.82, 1, 0, 0, 0] for o in task.objects],
                    ]
                ),
                qvel=np.zeros(9 + 6 * len(task.objects)),
            )

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def step(self, control):
            self.tick += 1

        def state(self):
            objects = self.task.objects
            return dict(
                t=self.tick / HZ,
                width=0,
                ee=[0, 0, 0.2],
                supports=[],
                contacts=[],
                objects={o.name: [*o.xy, 0.02] for o in objects},
                quat={o.name: [1, 0, 0, 0] for o in objects},
                speed={o.name: [0, 0] for o in objects},
            )

    rgb = np.zeros((224, 224, 3), dtype=np.uint8)
    monkeypatch.setattr(MatchedTask, "make_env", lambda t: StaticWorld(t))
    monkeypatch.setattr(
        runner,
        "observe",
        lambda w: dict(
            rgb=rgb,
            proprio=np.zeros(18),
            language=w.task.language,
        ),
    )
    policy = SimpleNamespace(
        reset=lambda: None,
        act=lambda obs: [action[obs["language"]]] + [0.0] * 6,
    )
    rows = []
    for case in plan:
        if case.task.family != family:
            rows.append(_outcome(case))
            continue
        folder = tmp_path / case.key
        folder.mkdir()
        row = runner._execute(case, policy, "fixture", folder)
        assert row == runner._checked(case, folder, "fixture")
        assert row["failure"] == "no_selection"
        rows.append(row)
    scores = summarize(plan, rows)["paired"]["conditions"]["control_id"]["axes"]
    for axis in ("color", "shape", "space"):
        assert scores[axis]["strict"]["neither"] == 4
        assert scores[axis]["same_trace"]["equal"] == (0 if axis == "space" else 4)
    case = next(c for c in plan if c.task.family == family)
    folder = tmp_path / case.key
    (folder / "trace.npz").write_bytes(b"changed")
    with pytest.raises(ValueError, match="Corrupt"):
        runner._checked(case, folder, "fixture")


def test_block_intervals_keep_all_rotations_and_queries_together(monkeypatch):
    np = pytest.importorskip("numpy")
    import colors
    from examples.block_intervals import analyze

    plan = evaluation_plan(NAME)
    blocks = sorted(
        {c.task.layout_seed for c in plan if compare(c.task, "color").group != c.split}
    )
    assert len(blocks) == 30

    def run(label, failed):
        rows = {
            c.key: _outcome(
                c, error="timeout" if c.task.layout_seed in failed else None
            )
            for c in plan
        }
        return runner._finish(
            plan, rows, runner._config(plan, None, False, label), None
        )

    # Each run misses one complete crossed block, in different layouts.
    reports = {"a": run("a", blocks[:1]), "b": run("b", blocks[-1:])}
    reports["b"]["rows"].reverse()
    monkeypatch.setattr(colors, "audit_evaluation", reports.__getitem__)
    result = analyze("a", compare="b", seed=3, draws=2000)
    rng = np.random.default_rng(3)
    weights = rng.multinomial(30, np.full(30, 1 / 30), size=2000)
    delta = weights[:, 0] - weights[:, -1]
    bounds = np.quantile(delta, [0.025, 0.975], method="inverted_cdf") / 30
    panel = result["conditions"]["crossed"]
    for metric in ("strict", "first_correct"):
        for name in (
            "id",
            "test",
            "color_both",
            "shape_both",
            "space_both",
            "position_both",
            "all_eight",
        ):
            value = panel[metric][name]
            assert value["n"] == (120 if name == "all_eight" else 480)
            assert value["a"]["estimate"] == value["b"]["estimate"] == 29 / 30
            assert value["b_minus_a"]["estimate"] == 0
            assert value["b_minus_a"]["interval"] == bounds.tolist()
        assert panel[metric]["position_discordant"]["a"]["interval"] == [0, 0]
    for name in ("control_id", "control_test"):
        control = result["conditions"][name]
        assert control["blocks"] == 60
        assert control["strict"]["all_eight"]["b"]["interval"] == [1, 1]
    same = analyze("b", compare="b", seed=1, draws=100)
    assert same["conditions"]["crossed"]["strict"]["id"]["b_minus_a"]["interval"] == [
        0,
        0,
    ]
    assert "b" not in analyze("a", draws=100)["sources"]

    reports["b"]["rows"][0]["image_digest"] = digest("other camera")
    with pytest.raises(ValueError, match="identical initial"):
        analyze("a", compare="b", draws=100)


def test_block_intervals_reject_partial_or_unpaired_inputs(monkeypatch):
    pytest.importorskip("numpy")
    import colors
    from examples.block_intervals import analyze

    for draws, seed in [(0, 1), (False, 1), (10, -1)]:
        with pytest.raises(ValueError, match="draws"):
            analyze("run", draws=draws, seed=seed)
    for complete, split in [(False, None), (True, "val"), (True, "test")]:
        report = dict(complete=complete, run=dict(suite=NAME, split=split))
        monkeypatch.setattr(colors, "audit_evaluation", lambda _: report)
        with pytest.raises(ValueError, match="both splits"):
            analyze("run")
