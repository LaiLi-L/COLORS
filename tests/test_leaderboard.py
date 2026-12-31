"""Only regraded, complete, reviewed submissions can enter an official track."""

from datetime import datetime, timezone
import base64
from hashlib import sha256
from io import BytesIO
import json
from types import SimpleNamespace

import pytest

import colors
from colors.cli import main
from colors.leaderboard import (
    SCHEMA,
    denominators,
    load_card,
    review_submission,
    validate_submission,
    write_card,
)
from colors.station import digest
from colors.training_protocol import CUBES, LENGTH
from scripts.build_leaderboard import OUTPUT, board_data, javascript, ranked


def example(**changes):
    p = colors.training_plan(CUBES, edition="1.2")
    row = dict(
        schema=SCHEMA,
        suite=CUBES,
        protocol="independent",
        edition="1.2",
        model="Test 1",
        team="Test Group",
        parameters=12345,
        evidence="https://github.com/example/project",
        plan=p.checksum,
        policy=digest("policy"),
        results=digest("outcomes"),
        primary=35,
        control=7,
    )
    return dict(row, **changes)


def reviewed(n, **changes):
    row = example(
        policy=digest(("policy", n)),
        results=digest(("run", n)),
        issue=n,
        verified_on=datetime.now(timezone.utc).date().isoformat(),
        **changes,
    )
    return dict(row, review_digest=digest(row))


def test_public_asset_is_reproducible_without_an_external_service():
    actual = board_data()
    assert javascript(actual) == OUTPUT.read_text("utf8")
    assert len(actual["suites"]) == 6
    assert [(s["primary"], s["control"]) for s in actual["suites"]] == [
        (60, 20),
        (60, 60),
        (540, 540),
        (36, 36),
        (48, 16),
        (1440, 1440),
    ]
    assert list(actual["editions"]) == list(actual["published"]) == ["1.2"]
    assert all(list(s["plans"]) == ["1.2"] for s in actual["suites"])
    assert [s["plans"]["1.2"]["joint"]["kept"] for s in actual["suites"]] == [
        20520,
        4414,
        13320,
        20520,
        17640,
        16952,
    ]
    assert denominators(CUBES) == (("main", 60), ("swap", 20))


@pytest.mark.parametrize(
    "change",
    [
        dict(policy="local/checkpoint"),
        dict(model="<b>name</b>"),
        dict(team="bad\nname"),
        dict(parameters=True),
        dict(parameters=0),
        dict(parameters=2**53),
        dict(primary=61),
        dict(control=21),
        dict(primary=3.5),
        dict(primary=True),
        dict(edition="1.1"),
        dict(plan="a" * 64),
        dict(protocol="global"),
        dict(protocol="joint"),
        dict(private="file.txt"),
        dict(evidence="https://github.com.evil.example/a/b"),
        dict(evidence="https://github.com/p/q?t=123"),
        dict(evidence="https://user:token@github.com/a/b"),
        dict(evidence="file:///a"),
        dict(evidence="https://github.com/test/../a"),
        dict(evidence="javascript:bad"),
    ],
)
def test_public_schema_rejects_ambiguous_or_private_fields(change):
    with pytest.raises(ValueError):
        validate_submission(example(**change))


def test_ranking_with_ties_is_per_track_and_uses_only_primary_successes(tmp_path):
    joint = colors.training_plan(CUBES, "joint", edition="1.2")
    cards = [
        reviewed(1, primary=25),
        reviewed(2, primary=40, control=9),
        reviewed(3, primary=40, control=2),
        reviewed(4, protocol="joint", plan=joint.checksum, primary=2),
    ]
    rows = ranked(cards)
    assert [(r["rank"], r["primary"]) for r in rows] == [
        (1, 40),
        (1, 40),
        (3, 25),
        (1, 2),
    ]
    assert rows == ranked(reversed(cards))
    for r in cards:
        write_card(tmp_path / f"{r['issue']}.json", r)
    assert board_data(tmp_path)["results"] == rows
    for invalid in (
        cards + [cards[0]],
        cards + [example()],
        [dict(cards[0], primary=30)],
    ):
        with pytest.raises(ValueError):
            ranked(invalid)
    clone = dict(cards[0], issue=8, results=digest("repeat"))
    clone.pop("review_digest")
    clone["review_digest"] = digest(clone)
    with pytest.raises(ValueError, match="already ranked"):
        ranked([cards[0], clone])
    (tmp_path / "5.json").write_text(json.dumps(example()), "utf8")
    with pytest.raises(ValueError):
        board_data(tmp_path)


def test_duplicate_json_keys_are_rejected(tmp_path):
    path = tmp_path / "entry.json"
    path.write_text('{"suite":"colors_pairs",' + json.dumps(example())[1:], "utf8")
    with pytest.raises(ValueError, match="Duplicate"):
        load_card(path)
    issue = (
        "COLORS Benchmark local evaluation\n\n~~~json\n"
        + json.dumps(example())
        + "\n~~~\n"
    )
    path.write_text(issue + "\n![image](https://example.org/logo.png)\n", "utf8")
    assert load_card(path) == example()
    path.write_text(issue + issue, "utf8")
    with pytest.raises(ValueError, match="Ambiguous"):
        load_card(path)


def test_reviewed_artwork_is_local_and_drops_metadata(tmp_path):
    image = pytest.importorskip("PIL.Image")
    from PIL.PngImagePlugin import PngInfo
    from colors.team_logo import read_logo, validate_logo

    path = tmp_path / "mark.png"
    metadata = PngInfo()
    metadata.add_text("Comment", "private-test-path")
    image.new("RGBA", (160, 80), (20, 100, 150, 255)).save(path, pnginfo=metadata)
    fingerprint, png = read_logo(path)
    assert fingerprint == sha256(path.read_bytes()).hexdigest()
    assert b"private-test-path" not in base64.b64decode(png)
    with image.open(BytesIO(base64.b64decode(png))) as im:
        assert im.size == (96, 96) and im.getbbox() == (0, 24, 96, 72) and not im.info
    marked = reviewed(1, logo_sha256=fingerprint, logo_png=png)
    write_card(tmp_path / "1.json", marked)
    assert load_card(tmp_path / "1.json", reviewed=True) == marked
    for invalid in (
        "https://example.org/avatar",
        "",
        base64.b64encode(path.read_bytes()).decode(),
        base64.b64encode(base64.b64decode(png) + b"extra").decode(),
    ):
        with pytest.raises(ValueError):
            validate_logo(invalid)
    with pytest.raises(ValueError):
        validate_submission(example(logo_png=png))
    path.write_bytes(b"<svg><script>bad</script></svg>")
    with pytest.raises(ValueError):
        read_logo(path)
    path.write_bytes(bytes(2 * 1024**2 + 1))
    with pytest.raises(ValueError):
        read_logo(path)


def test_complete_run_to_review_and_regrade(tmp_path, monkeypatch):
    """Use a zero-action test double to exercise all actual evidence and scoring code."""
    np = pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    from colors import runner

    class Scene:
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

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def state(self):
            return dict(
                t=0.4,
                width=0,
                objects={o.name: [*o.xy, 0.02] for o in self.task.objects},
                quat={o.name: [1, 0, 0, 0] for o in self.task.objects},
                speed={o.name: [0, 0] for o in self.task.objects},
            )

    cls = type(colors.evaluation_plan(LENGTH)[0].task)
    monkeypatch.setattr(cls, "make_env", lambda task: Scene(task))
    monkeypatch.setattr(
        runner,
        "observe",
        lambda w: dict(
            rgb=np.zeros((224, 224, 3), "u1"),
            language=w.task.language,
            proprio=np.zeros(18),
        ),
    )
    run = tmp_path / "run"
    policy = SimpleNamespace(reset=lambda: None, act=lambda obs: [3] * 7)
    kwargs = dict(
        out=run,
        policy_id=digest("test-only"),
        training_plan=colors.training_plan(LENGTH, edition="1.2"),
    )
    report = tmp_path / "report.json"
    final = tmp_path / "27.json"
    export = [
        "report-result",
        str(run),
        "--model",
        "Fixture",
        "--team",
        "Tests",
        "--parameters",
        "100",
        "--evidence",
        "https://huggingface.co/example/project",
        "--out",
        str(report),
    ]
    colors.evaluate_suite(LENGTH, policy, limit=1, **kwargs)
    with pytest.raises(SystemExit):
        main(export)
    assert not report.exists() and not (run / "summary.json").exists()
    with pytest.raises(ValueError):
        colors.evaluate_suite(
            LENGTH,
            policy,
            resume=True,
            **dict(kwargs, training_plan=colors.training_plan(LENGTH, edition="1.0")),
        )
    colors.evaluate_suite(LENGTH, policy, resume=True, **kwargs)
    main(export)
    row = load_card(report)
    assert (
        row["primary"] == row["control"] == 0
        and row["plan"] == kwargs["training_plan"].checksum
    )
    assert str(tmp_path) not in report.read_text("utf8")
    with pytest.raises(ValueError, match="human review"):
        review_submission(run, report, issue=27)
    main(
        [
            "review-result",
            str(run),
            str(report),
            "--reviewed",
            "--issue",
            "27",
            "--out",
            str(final),
        ]
    )
    assert load_card(final, reviewed=True)["issue"] == 27
    from colors.team_logo import read_logo

    logo = next((run / "cases").glob("*/initial.png"))
    pin, image = read_logo(logo)
    marked = tmp_path / "with-logo.json"
    write_card(marked, dict(row, logo_sha256=pin))
    with pytest.raises(ValueError, match="attachment"):
        review_submission(run, marked, issue=30, reviewed=True)
    assert (
        review_submission(run, marked, issue=30, reviewed=True, logo=logo)["logo_png"]
        == image
    )
    forged = tmp_path / "forged.json"
    write_card(forged, dict(row, primary=1))
    with pytest.raises(ValueError, match="differs"):
        review_submission(run, forged, issue=28, reviewed=True)
    summary = run / "summary.json"
    good = summary.read_bytes()
    summary.write_text("{}", "utf8")
    with pytest.raises(ValueError, match="summary"):
        review_submission(run, report, issue=29, reviewed=True)
    assert summary.read_text("utf8") == "{}"
    summary.write_bytes(good)
