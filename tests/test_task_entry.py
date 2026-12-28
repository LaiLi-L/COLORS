"""Public CLI, Python and Studio use the same task ID inside an explicit split."""

import json

import pytest

import colors
from colors.cli import main
from colors.cubes import SUITE


def test_help_shows_quickstart_and_complete_command_list(capsys):
    main(["--help"])
    text = capsys.readouterr().out
    for args in ([], ["-h"]):
        main(args)
        assert text == capsys.readouterr().out
    assert "fetch" in text and "task" in text and "--help-all" in text
    assert "check-generator" not in text
    with pytest.raises(SystemExit) as done:
        main(["--help-all"])
    assert done.value.code == 0
    commands = capsys.readouterr().out
    for name in (
        "check-generator",
        "check-catalog",
        "replay-demo",
        "check-evaluation",
        "compile",
        "collect",
        "export",
    ):
        assert name in commands
    with pytest.raises(SystemExit):
        main(["--version"])
    assert colors.__version__ in capsys.readouterr().out


def test_plain_json_and_duplicate_output_refusal(tmp_path, capsys):
    path = tmp_path / "nested" / "studio.json"
    args = [
        "task",
        "--task-id",
        "0",
        "--variant",
        "green",
        "--out",
        str(path),
        "--json",
    ]
    main(args)
    row = json.loads(capsys.readouterr().out)
    assert row == json.loads(path.read_text(encoding="utf8"))
    assert colors.load_task(path) == colors.load(SUITE)[0].for_color("green")
    with pytest.raises(SystemExit):
        main(args)
    main(["task", "--suite", "colors_length", "--task-id", "0", "--split", "test"])
    expected = colors.load("colors_length", split="test")[0]
    assert expected.language in capsys.readouterr().out


@pytest.mark.parametrize("name", colors.list_suites())
def test_demo_all_defaults_and_training_reference(name, monkeypatch, tmp_path):
    import colors.demo
    import colors.viewer

    recorded = []
    monkeypatch.setattr(colors.demo, "demo", lambda t, out, video: recorded.append(t))
    monkeypatch.setattr(colors.viewer, "write_viewer", lambda out, tasks: None)
    spec = colors.describe(name)
    split = "test" if spec.demonstrations else "diagnostic"
    tid = spec.splits[split] - 1
    expected = colors.load(name, split=split)[tid]
    ref = colors.task_reference(name, tid)
    assert ref["split"] == split and colors.load_task(ref) == expected
    args = ["demo", "--suite", name, "--no-video", "--out", str(tmp_path)]
    main([*args, "--task-id", str(tid)])
    assert recorded.pop() == expected
    main([*args, "--task-id", str(tid), "--seed", "43"])
    assert recorded.pop() == expected
    with pytest.raises(SystemExit):
        main([*args, "--split", split, "--seed", "43"])
    with pytest.raises(SystemExit):
        main(["task", "--suite", name, "--split", split, "--task-id", "-1"])
    if spec.demonstrations:
        last = spec.splits["train"] - 1
        di = spec.demos_per_task - 1
        ref = colors.task_reference(name, last, demo_id=di)
        expected = colors.load(name, split="train").get_demo_task(last, di)
        assert colors.load_task(ref) == expected
        main([*args, "--task-id", str(last), "--demo-id", str(di)])
        assert recorded.pop() == expected
        with pytest.raises(SystemExit):
            main([*args, "--split", "test", "--demo-id", "0"])
    else:
        with pytest.raises(ValueError):
            colors.task_reference(name, demo_id=0)


def test_reference_rejects_unsupported_choices():
    for options in (
        dict(variant="brown"),
        dict(split="val"),
        dict(demo_id=True),
        dict(split="train", variant="swap"),
        dict(demo_id=0, variant="swap"),
    ):
        with pytest.raises((ValueError, IndexError)):
            colors.task_reference(SUITE, **options)
    assert colors.load_task(
        colors.task_reference("colors_order_language", variant="paraphrase")
    ).language.startswith("Before you")
