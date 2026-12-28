"""Counterfactual metrics, strict denominators and replayable interruptions."""

from types import SimpleNamespace
import json
import pytest

from colors import audit_evaluation, evaluate_suite, evaluation_plan
from colors.assessment import summarize
from colors.runner import _call


def test_core_renderer_diagnostics_reject_bad_contrasts_before_control():
    from colors.runner import _check_measurement
    from colors.catalog import CORE_ROOT
    from colors.validation import BANDS

    frames = {
        r["episode_id"]: r
        for r in map(
            json.loads,
            (CORE_ROOT / "measurements.jsonl").read_text(encoding="utf8").splitlines(),
        )
    }
    plan = evaluation_plan("colors_core")
    for case in plan:
        row = frames[case.key]
        values = {k: row[k] for k in ("issues", "delta_e76", "delta_l")}
        _check_measurement(case, values)
    case = plan[-1]
    lo, hi = BANDS[case.task.level]
    for change in [
        dict(delta_l=1.4),
        dict(delta_e76=None),
        dict(delta_e76=lo - 0.01),
        dict(delta_e76=hi),
        dict(issues=["occluded"]),
        dict(strict=True),
    ]:
        with pytest.raises(ValueError, match="calibration"):
            _check_measurement(case, dict(values, **change))


def fixture_row(c):
    return dict(
        episode_id=c.key,
        first="obj0",
        first_correct=True,
        final=True,
        process=True,
        strict=True,
        masked=False,
        initial_physics=c.task.family,
        image_digest=c.task.family if c.kind != "swap" else "swap",
        policy_error=None,
    )


def test_rosters_and_no_training_exposure():
    plan = evaluation_plan("CUBES-COLORS")
    assert len(plan) == 80
    assert len(evaluation_plan("colors_pairs")) == 120
    assert len(evaluation_plan("colors_length", split="test")) == 48
    assert len(evaluation_plan("colors_core")) == 1080
    with pytest.raises(ValueError):
        evaluation_plan("colors_pairs", split="train")
    with pytest.raises(ValueError):
        evaluation_plan("CUBES-COLORS", paraphrases=True)
    with pytest.raises(ValueError):
        evaluation_plan("colors_tiny")
    rows = [fixture_row(c) for c in plan]
    for c, r in zip(plan, rows):
        r["initial_physics"] = str(c.task_id)
    counts = summarize(plan, list(reversed(rows)))
    assert counts["groups"]["main"]["n"] == 60
    assert counts["groups"]["swap"]["n"] == 20
    assert counts["paired"]["same_image"]["all_three_strict"] == 20
    assert counts["paired"]["swap_check"]["both_strict"] == 20
    with pytest.raises(ValueError, match="Incomplete"):
        summarize(plan, rows[:-1])
    with pytest.raises(ValueError, match="Duplicate"):
        summarize(plan, rows[1:] + rows[1:2])
    rows[0]["image_digest"] = "altered"
    with pytest.raises(ValueError, match="Unmatched"):
        summarize(plan, rows)


def test_order_contrasts_join_by_layout_and_order():
    plan = evaluation_plan("colors_order_language", paraphrases=True)
    rows = [fixture_row(c) for c in plan]
    for c, r in zip(plan, rows):
        if c.kind == "paraphrase":
            r.update(process=False, strict=False, masked=True)
    report = summarize(plan, rows)
    assert report["paired"]["paraphrases"] == dict(
        n=72, size=2, all_strict=0, all_first_correct=72
    )
    assert report["paired"]["adjacent_swaps"]["all_strict"] == 36
    for split in ("id", "test"):
        assert report["groups"][split + "-paraphrase"]["masked"] == 36
    rows[0]["strict"] = False
    with pytest.raises(ValueError, match="Invalid"):
        summarize(plan, rows)


def test_boundary_rejects_illegal_controls():
    np = pytest.importorskip("numpy")
    for action in (
        [1] * 6,
        [False] * 7,
        [np.nan] * 7,
        [1.01] * 7,
        [2**63 + 1] * 7,
        ["0"] * 7,
    ):
        assert _call(SimpleNamespace(act=lambda _: action), {}) == (
            None,
            "invalid_action",
        )
    for exception, code in (
        (TimeoutError, "timeout"),
        (RuntimeError, "policy_exception"),
    ):

        def fail():
            raise exception("internal")

        assert _call(SimpleNamespace(reset=fail)) == (None, code)

    def exhausted():
        raise MemoryError

    with pytest.raises(MemoryError):
        _call(SimpleNamespace(reset=exhausted))


def test_partial_resume_reaudit_zero_step_and_corruption(monkeypatch, tmp_path):
    np = pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    from colors import runner
    from colors.station import Episode

    class World:
        def __init__(self, t):
            self.task = t
            self.d = SimpleNamespace(
                qpos=np.concatenate(
                    [
                        np.zeros(9),
                        *[
                            [-o.xy[1], o.xy[0], 0.82, 1.0, 0.0, 0.0, 0.0]
                            for o in t.objects
                        ],
                    ]
                ),
                qvel=np.zeros(9 + 6 * len(t.objects)),
            )

        def state(self):
            return dict(
                t=0.4,
                width=0,
                objects={o.name: [*o.xy, 0.02] for o in self.task.objects},
                quat={o.name: [1, 0, 0, 0] for o in self.task.objects},
                speed={o.name: [0, 0] for o in self.task.objects},
            )

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    monkeypatch.setattr(Episode, "make_env", lambda t: World(t))
    monkeypatch.setattr(
        runner,
        "observe",
        lambda w: dict(
            rgb=np.zeros((224, 224, 3), "u1"),
            language=w.task.language,
            proprio=np.zeros(18),
        ),
    )
    calls = []

    def act(obs):
        assert set(obs) == {"rgb", "proprio", "language"}
        calls.append(obs["language"])
        return [3.0] * 7

    policy = SimpleNamespace(reset=lambda: None, act=act)
    options = dict(out=tmp_path, policy_id="contract-test")
    result = evaluate_suite("colors_compass", policy, limit=1, **options)
    assert (
        result["completed"] == 1 and not result["complete"] and "groups" not in result
    )
    with pytest.raises(ValueError):
        evaluate_suite("colors_compass", policy, **options)
    with pytest.raises(ValueError):
        evaluate_suite(
            "colors_compass", policy, resume=True, out=tmp_path, policy_id="changed"
        )
    result = evaluate_suite("colors_compass", policy, resume=True, **options)
    assert len(calls) == 10 and len(set(calls)) == 10
    assert result["groups"]["diagnostic"]["policy_errors"] == 10
    assert audit_evaluation(tmp_path) == result
    file = next((tmp_path / "cases").glob("*/result.json"))
    altered = json.loads(file.read_text())
    altered["score"]["strict"] = True
    file.write_text(json.dumps(altered))
    with pytest.raises(ValueError, match="verdict"):
        audit_evaluation(tmp_path)
