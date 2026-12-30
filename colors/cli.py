"""Small command surface. Simulation and data libraries load only on demand."""

import argparse
from datetime import datetime
import json
import sys
from pathlib import Path
from shutil import which
from .benchmark import CUBES, SUITES, load, suite_name
from .catalog import describe, list_suites
from . import __version__

TAG = f"v{__version__}"


OVERVIEW = f"""COLORS Benchmark {TAG}

Usage: colors-bench COMMAND [options]

Start here
  list                List task suites and split sizes
  compare             Show a matched pair of registered instructions
  task                Inspect an instruction or save a Studio JSON reference
  demo                Run a scripted task in MuJoCo and inspect the replay
  studio              Browse tasks, edit cubes and play local demonstrations
  doctor              Check the installation, optionally with --sim

Training data
  fetch               Retrieve a shard, a suite or the Contrasts tray updates
  demos               Locate or verify HDF5 files
  materialize         Export one Primitives-Contrasts demo with 20 Hz RGB
  replay-demo         Run recorded actions and compare states and both cameras

Evaluation and task design
  check-catalog       Verify registered splits and controls
  train-plan          Select Independent or filtered Joint training data
  check-mix           Check training suites for exposure to held-out concepts
  check-evaluation    Regrade saved evaluation evidence
  report-result       Prepare a leaderboard submission from a complete evaluation
  review-result       Regrade a submission after maintainer review
  compose             Check an authored program
  generate            Sample diagnostic tasks with optional constraints

Examples
  colors-bench list --series all
  colors-bench compare --axis shape
  colors-bench task --suite CUBES-COLORS --task-id 0 --variant green
  colors-bench fetch --suite colors_pairs --task-id 21 --dry-run
  colors-bench studio --open

Use COMMAND --help for options or --help-all for the complete command list."""


def _selection(parser):
    parser.add_argument(
        "--task-id", type=int, help="zero-based index within the selected split"
    )
    parser.add_argument("--split", choices=("train", "val", "id", "test", "diagnostic"))
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--variant", help="named cube colour, swap, main or paraphrase")
    group.add_argument(
        "--demo-id",
        type=int,
        help="zero-based recorded layout and prompt of a training task",
    )


def output_path():
    return Path("runs") / datetime.now().strftime("%Y%m%d-%H%M%S-%f")


def parser():
    root = argparse.ArgumentParser(
        prog="colors-bench",
        description="COLORS | Compositional Learning of Object Relations and Sequences",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Quick start\n  colors-bench doctor --sim\n  colors-bench demo --suite CUBES-COLORS\n\nPlanning only\n  colors-bench compile recipes/core.yaml --dry-run\n  colors-bench generate --seed 43 --total 12..15 --count 3",
    )
    root.add_argument("--help-all", action="help", help="show all commands")
    root.add_argument("--version", action="version", version=f"COLORS Benchmark {TAG}")
    sub = root.add_subparsers(dest="command", required=True, metavar="COMMAND")
    task = sub.add_parser(
        "task", help="inspect an instruction or export an exact Studio task reference"
    )
    task.add_argument(
        "--suite", type=suite_name, choices=list_suites(series="all"), default=CUBES
    )
    _selection(task)
    task.add_argument(
        "--out", type=Path, help="new JSON file accepted by Studio and demo --config"
    )
    task.add_argument(
        "--json", action="store_true", help="print only the portable task reference"
    )
    doctor = sub.add_parser(
        "doctor", help="check the installation and optionally execute a physical trial"
    )
    doctor.add_argument(
        "--prepare-windows",
        action="store_true",
        help="install the verified MuJoCo DLL for robosuite 1.5.1 on Windows",
    )
    doctor.add_argument(
        "--sim",
        action="store_true",
        help="test an actual Panda reset, render, pick and placement",
    )
    doctor.add_argument(
        "--data", action="store_true", help="test HDF5 and PNG read/write in memory"
    )
    doctor.add_argument(
        "--json", action="store_true", help="print machine-readable results"
    )
    listing = sub.add_parser("list", help="list benchmarks, diagnostics and generators")
    listing.add_argument(
        "--json", action="store_true", help="emit the release catalog as JSON"
    )
    listing.add_argument("--all", action="store_true", help="include task generators")
    listing.add_argument(
        "--series", choices=("classic", "matched", "all"), default="classic"
    )
    compare = sub.add_parser("compare", help="inspect one matched intervention")
    compare.add_argument("--split", choices=("id", "test"), default="id")
    compare.add_argument("--task-id", type=int, default=0)
    compare.add_argument(
        "--axis", choices=("color", "shape", "space", "position"), default="color"
    )
    compare.add_argument(
        "--json", action="store_true", help="portable A and B references"
    )
    checker = sub.add_parser(
        "check-catalog", help="rebuild and audit frozen task partitions"
    )
    selected = checker.add_mutually_exclusive_group()
    selected.add_argument("--suite", type=suite_name, choices=list_suites(series="all"))
    selected.add_argument("--series", choices=("all", "classic", "matched"))
    checker.add_argument("--json", action="store_true")
    from .mixture import TARGETS
    from .training_protocol import EDITIONS, PROTOCOLS, SOURCES

    plan = sub.add_parser(
        "train-plan", help="select training data for one evaluation target"
    )
    plan.add_argument("--suite", type=suite_name, choices=SOURCES, required=True)
    plan.add_argument("--protocol", choices=PROTOCOLS, default="independent")
    plan.add_argument(
        "--edition",
        choices=EDITIONS,
        default="1.2",
        help="1.0 for the original data, 1.2 for the expanded collection",
    )
    plan.add_argument(
        "--sources",
        type=suite_name,
        nargs="+",
        choices=SOURCES,
        help="complete list, including the target. Joint defaults to all six",
    )
    plan.add_argument("--out", type=Path, help="write a reusable training manifest")
    plan.add_argument("--json", action="store_true")

    mix = sub.add_parser(
        "check-mix", help="check complete training splits against test holdouts"
    )
    mix.add_argument("--suite", type=suite_name, choices=TARGETS, required=True)
    version = mix.add_mutually_exclusive_group()
    version.add_argument(
        "--edition", choices=EDITIONS, help="training data edition (default: 1.0)"
    )
    version.add_argument(
        "--classic-plan", help="custom training plan JSON for the five classic suites"
    )
    mix.add_argument(
        "--train",
        nargs="+",
        type=suite_name,
        choices=list_suites(category="benchmark", series="all"),
        required=True,
    )
    mix.add_argument(
        "--json",
        action="store_true",
        help="include training and test examples for each exposed key",
    )
    mix.add_argument(
        "--fail-on-overlap",
        action="store_true",
        help="exit 1 on exposure, shared layouts or overlong training sequences",
    )
    fetch = sub.add_parser(
        "fetch", help="get one training shard or a suite from the GitHub release"
    )
    fetch.add_argument(
        "--suite",
        type=suite_name,
        default=CUBES,
        choices=list_suites(category="benchmark", series="all"),
    )
    fetch.add_argument(
        "--edition", choices=EDITIONS, help="1.0 by task, 1.2 by shard or update"
    )
    select = fetch.add_mutually_exclusive_group(required=True)
    select.add_argument("--task-id", type=int, help="data 1.0 training task")
    select.add_argument("--shard", type=int, help="data 1.2 shard, numbered from 0")
    select.add_argument(
        "--updates", action="store_true", help="only the 12 revised Contrasts files"
    )
    select.add_argument(
        "--all", action="store_true", help="get all training files for this suite"
    )
    fetch.add_argument(
        "--root",
        type=Path,
        help="destination, defaults to COLORS_DATA (1.0) or COLORS_TRAINING_DATA (1.2)",
    )
    fetch.add_argument(
        "--source",
        type=Path,
        help="use a local directory of release assets instead of GitHub",
    )
    fetch.add_argument(
        "--workers",
        type=int,
        choices=(1, 2),
        default=2,
        help="concurrent GitHub requests per file (default 2)",
    )
    fetch.add_argument(
        "--dry-run",
        action="store_true",
        help="show files and bytes without downloading",
    )
    report = sub.add_parser("report-result", help="export a public leaderboard card")
    report.add_argument("run", type=Path, help="saved evaluation folder")
    report.add_argument("--model", required=True)
    report.add_argument("--team", required=True)
    report.add_argument("--logo", type=Path, help="optional team logo or author avatar")
    report.add_argument("--parameters", type=int, required=True)
    report.add_argument("--evidence", required=True, help="public evidence URL")
    report.add_argument("--out", required=True, type=Path)
    review = sub.add_parser(
        "review-result", help="regrade local evidence and issue a reviewed card"
    )
    review.add_argument("run", type=Path, help="local evaluation evidence folder")
    review.add_argument(
        "report", type=Path, help="submitted result JSON or saved issue body"
    )
    review.add_argument("--issue", required=True, type=int)
    review.add_argument("--logo", type=Path, help="local copy of the submitted logo")
    review.add_argument(
        "--reviewed",
        action="store_true",
        required=True,
        help="confirm human review of the issue, evidence, model and training provenance",
    )
    review.add_argument("--out", required=True, type=Path)
    audit_results = sub.add_parser(
        "check-evaluation",
        help="audit a saved policy evaluation from its numeric traces",
    )
    audit_results.add_argument("path", type=Path)
    playback = sub.add_parser(
        "replay-demo", help="replay a training demonstration and compare observations"
    )
    playback.add_argument(
        "--suite",
        type=suite_name,
        default=CUBES,
        choices=list_suites(category="benchmark", series="all"),
    )
    playback.add_argument("--task-id", type=int, default=0)
    playback.add_argument("--demo-id", type=int, default=0)
    playback.add_argument("--root", type=Path)
    playback.add_argument(
        "--pixels", choices=("none", "checkpoints", "all"), default="checkpoints"
    )
    playback.add_argument(
        "--exact",
        action="store_true",
        help="require matching states and all checked RGB pixels",
    )
    demos = sub.add_parser(
        "demos", help="locate or verify pre-collected training files"
    )
    demos.add_argument(
        "--suite",
        type=suite_name,
        default=CUBES,
        choices=list_suites(category="benchmark", series="all"),
    )
    demos.add_argument("--task-id", type=int)
    demos.add_argument("--root", type=Path)
    demos.add_argument(
        "--verify", action="store_true", help="check SHA-256 and every instruction"
    )
    dense = sub.add_parser(
        "materialize", help="write one Primitives-Contrasts demo at 20 Hz"
    )
    dense.add_argument("--task-id", type=int, required=True)
    dense.add_argument("--demo-id", type=int, default=0)
    dense.add_argument("--root", type=Path)
    dense.add_argument("--out", type=Path, required=True)
    d = sub.add_parser(
        "demo", help="record a task, re-run the actions and make a local replay"
    )
    pick = d.add_mutually_exclusive_group()
    pick.add_argument(
        "--preset", choices=("twins", "compass", "twin-towers", "sequence")
    )
    pick.add_argument("--suite", type=suite_name, choices=SUITES)
    pick.add_argument(
        "--config",
        type=Path,
        help="Studio task or task set JSON. Use --task-id to select a set entry (default 0).",
    )
    pick.add_argument(
        "--program", type=Path, help="single authored YAML or generated program JSON"
    )
    author = sub.add_parser(
        "compose", help="check or compile a custom program without a simulator"
    )
    author.add_argument("path", type=Path)
    author.add_argument("--out", type=Path)
    gen = sub.add_parser(
        "generate",
        help="sample a diagnostic batch with optional per-axis and total constraints",
    )
    gen.add_argument("--seed", type=int, default=43)
    from .generator import SUPPORTED, VERSION

    gen.add_argument(
        "--sampler",
        choices=SUPPORTED,
        default=VERSION,
        help="select a recorded sampler for exact replay",
    )
    gen.add_argument(
        "--index", type=int, default=0, help="first sample index, starting at zero"
    )
    gen.add_argument("--count", type=positive, default=1)
    gen.add_argument("--out", type=Path, default=output_path())
    for axis in ("color", "shape", "space", "operation", "sequence", "total"):
        gen.add_argument("--" + axis, help="point or lower..upper")
    gen.add_argument("--hue")
    gen.add_argument("--goal", help="first goal, e.g. left, hold, on or inside")
    gen.add_argument(
        "--probe",
        action="store_true",
        help="also execute the generated tasks with physics",
    )
    test_gen = sub.add_parser(
        "probe", help="verify a generated batch, execute, resume or audit"
    )
    test_gen.add_argument("path", type=Path)
    test_gen.add_argument("--check-only", action="store_true")
    test_gen.add_argument("--limit", type=positive)
    validate_gen = sub.add_parser(
        "check-generator", help="audit a complete probe batch and all compiler cells"
    )
    validate_gen.add_argument("path", type=Path)
    gui = sub.add_parser(
        "studio",
        help="browse tasks, edit cubes and play local demonstrations",
    )
    gui.add_argument(
        "--out",
        type=Path,
        default=output_path(),
        help="output directory for local Studio runs",
    )
    gui.add_argument("--open", action="store_true", help="open your default browser")
    gui.add_argument(
        "--offline",
        type=Path,
        help="write a standalone suite browser and cube editor HTML file",
    )
    gui.add_argument("--port", type=int, default=0)
    gui.add_argument("--export", type=Path, help="offline HTML destination directory")
    gui.add_argument(
        "--source", type=Path, help="executed generator batch for offline export"
    )
    gui.add_argument("--video", action=argparse.BooleanOptionalAction, default=None)
    gui.add_argument(
        "--archive",
        type=Path,
        help="write a verified, portable offline ZIP with --export",
    )
    d.add_argument("--seed", type=int)
    _selection(d)
    d.add_argument("--manifest", type=Path)
    d.add_argument("--out", type=Path, default=output_path())
    d.add_argument("--video", action=argparse.BooleanOptionalAction, default=None)
    replay = sub.add_parser(
        "replay",
        help="reproduce a cubes or station contrast episode, including a failure",
    )
    replay.add_argument("path", type=Path)
    replay.add_argument("episode_id")
    replay.add_argument("--out", type=Path, default=output_path())
    replay.add_argument("--video", action=argparse.BooleanOptionalAction, default=None)
    s = sub.add_parser(
        "screen", help="render the three difficulty levels, without a policy"
    )
    s.add_argument("path", type=Path)
    s.add_argument("--fold", type=int, choices=range(5), default=0)
    s.add_argument("--seed", type=int, default=43)
    s.add_argument("--layouts", type=positive, default=3)
    s.add_argument("--stop-file", type=Path)
    c = sub.add_parser(
        "certify", help="resolve ambiguous candidate families before evaluation"
    )
    c.add_argument("screen", type=Path)
    c.add_argument("--out", type=Path, required=True)
    p = sub.add_parser(
        "remeasure", help="check the exact frozen layouts on another renderer"
    )
    p.add_argument("path", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--limit", type=positive)
    run = sub.add_parser("run", help="evaluate or resume a fixed suite")
    run.add_argument(
        "--suite",
        type=suite_name,
        choices=(
            CUBES,
            "colors_core",
            "colors_sequence",
            "colors_questions",
            "colors_station",
            "colors_compass",
            "colors_pairs",
            "colors_length",
        ),
        default="colors_questions",
    )
    run.add_argument("--manifest", type=Path)
    run.add_argument("--out", type=Path, default=output_path())
    run.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    run.add_argument("--limit", type=positive)
    run.add_argument(
        "--stop-file",
        type=Path,
        help="pause a core or named-cubes run between episodes",
    )
    run.add_argument("--split", choices=("train", "val", "id", "test"))
    run.add_argument("--mode", choices=("target-only", "visual-strict"))
    run.add_argument(
        "--policy",
        choices=(
            "scripted",
            "selector-leftmost",
            "selector-brightest",
            "selector-repeat-dark",
            "selector-chroma",
        ),
        default="scripted",
    )
    r = sub.add_parser("report", help="recompute scores for a saved simulation run")
    r.add_argument("path", type=Path)
    r.add_argument(
        "--deep", action="store_true", help="validate numeric traces and saved actions"
    )
    r.add_argument(
        "--partial",
        action="store_true",
        help="inspect incomplete station runs without saving a report",
    )
    a = sub.add_parser(
        "audit", help="audit semantic folds or a certified physical manifest"
    )
    a.add_argument("path", type=Path)
    a.add_argument(
        "--manifest", type=Path, help="external suite for checking training leakage"
    )
    c = sub.add_parser("compile", help="write five semantic folds, or preview a recipe")
    c.add_argument("path", type=Path)
    c.add_argument("--dry-run", action="store_true")
    c.add_argument("--out", type=Path)
    c.add_argument("--fold", type=int, choices=range(5))
    c.add_argument("--seed", type=int)
    c.add_argument("--budget", type=positive)
    legacy = sub.add_parser(
        "collect",
        aliases=["evaluate"],
        help="collect scripted demonstrations or run a fixed physical suite",
    )
    legacy.add_argument("recipe", type=Path, nargs="?")
    legacy.add_argument(
        "--suite", choices=("colors_tiny", "colors_towers"), default="colors_tiny"
    )
    legacy.add_argument(
        "--policy", choices=("scripted", "fixed-order"), default="scripted"
    )
    legacy.add_argument("--expert", choices=("scripted",))
    legacy.add_argument("--out", type=Path, default=output_path())
    legacy.add_argument("--rgb", action="store_true")
    legacy.add_argument("--fold", type=int, choices=range(5))
    legacy.add_argument("--seed", type=int)
    legacy.add_argument("--budget", type=positive)
    legacy.add_argument("--limit", type=positive)
    legacy.add_argument("--manifest", type=Path)
    legacy.add_argument(
        "--stop-file", type=Path, help="pause training-side production between attempts"
    )
    legacy.add_argument("--phase", choices=("all", "atomic", "mixed"), default="all")
    view = sub.add_parser(
        "schedule",
        help="make a verified subset or a different order from actual training files",
    )
    view.add_argument("source", type=Path)
    view.add_argument("recipe", type=Path)
    view.add_argument("--out", type=Path, required=True)
    view.add_argument("--manifest", type=Path)
    view.add_argument("--fold", type=int, choices=range(5))
    ref = sub.add_parser(
        "reference",
        help="physically collect disjoint fold training and validation rollouts",
    )
    ref.add_argument("--manifest", required=True, type=Path)
    ref.add_argument("--out", required=True, type=Path)
    ref.add_argument("--seed", type=int, default=91021)
    ref.add_argument("--stop-file", type=Path)
    e = sub.add_parser(
        "export",
        help="replay verified training demonstrations into HDF5 and check alignment",
    )
    e.add_argument("path", type=Path)
    e.add_argument("--out", type=Path, required=True)
    e.add_argument("--limit", type=positive, default=6)
    return root


def positive(value):
    v = int(value)
    if v < 1:
        raise argparse.ArgumentTypeError("Expected a positive integer")
    return v


def run_demo(a):
    from .demo import demo
    from .viewer import write_viewer
    from .packs import twins, compass
    from .sequence import orders
    from .benchmark import Suite

    task_id = a.task_id if a.task_id is not None else 0
    seed = 43 if a.seed is None else a.seed
    registered = (
        a.suite in list_suites(series="all") and a.suite != CUBES and not a.manifest
    )
    if (
        registered
        or a.split is not None
        or a.variant is not None
        or a.demo_id is not None
    ):
        from .task_config import load_task, task_reference

        # Older fixed-suite demo commands passed the former default seed explicitly.
        legacy_seed = (
            registered
            and a.seed == 43
            and a.split is None
            and a.variant is None
            and a.demo_id is None
        )
        if (
            a.preset
            or a.config
            or a.program
            or a.manifest
            or (a.seed is not None and not legacy_seed)
        ):
            raise ValueError(
                "Choose a registered suite for a fixed partition, variant or demonstration"
            )
        ref = task_reference(
            a.suite or CUBES,
            task_id,
            split=a.split,
            variant=a.variant,
            demo_id=a.demo_id,
        )
        suite = Suite([load_task(ref)])
        task_id = 0
    elif a.config:
        from .task_config import demo_task

        if a.manifest or a.seed is not None:
            raise ValueError("A Studio configuration already specifies its layout")
        suite = Suite([demo_task(a.config, a.task_id)])
        task_id = 0
    elif a.program:
        from .author import load_program

        if a.manifest or a.seed is not None or a.task_id is not None:
            raise ValueError(
                "A single program already supplies its initial state and seed"
            )
        suite = Suite([load_program(a.program)])
    elif a.suite == CUBES or (a.suite is None and not a.preset):
        suite = load(CUBES, seed=seed, manifest=a.manifest)
    elif a.suite or a.preset == "twin-towers":
        if seed != 43:
            raise ValueError(
                "A fixed suite has frozen layouts. Use --preset twins or compass for new seeds."
            )
        suite = load(a.suite or "colors_towers", manifest=a.manifest)
    else:
        if a.manifest:
            raise ValueError("Use --suite colors_core with --manifest")
        factory = {"compass": compass, "sequence": orders, "twins": twins}[
            a.preset or "twins"
        ]
        suite = Suite(factory(seed=seed))
    tasks = [suite.get_task(task_id)]
    if a.task_id is None and a.preset in ("twins", "twin-towers"):
        tasks = suite.tasks
    if a.video and not which("ffmpeg"):
        raise ValueError("No ffmpeg found. Use --no-video for key frames.")
    video = bool(which("ffmpeg")) if a.video is None else a.video
    for t in tasks:
        demo(t, a.out, video)
    write_viewer(a.out, tasks)


def report(path, deep=False, partial=False):
    from .validation import audit_run

    if not (path / "resolved.json").is_file():
        from .scoring import report as legacy

        if partial or deep:
            raise ValueError("These flags require a station-0.2 run")
        return legacy(path)
    config = json.loads((path / "resolved.json").read_text())
    if "policy" not in config:
        raise ValueError(
            "Not an evaluation run. Use audit on a physical training batch."
        )
    if suite_name(config["config"].get("suite")) == CUBES:
        from .cube_trials import audit as audit_cubes

        return audit_cubes(path, partial=partial)
    if not partial and (path / "summary.json").is_file():
        prior = json.loads((path / "summary.json").read_text())
        deep = (
            deep
            or prior.get("deep", False)
            or prior.get("provenance", {}).get("deep", False)
        )
    if config["policy"] in ("frozen", "preflight"):
        raise ValueError("No physical outcomes here. Select the evaluation output.")
    if config["config"].get("suite") == "length-0.1":
        from .length import score_length

        return score_length(path, partial)
    if config["config"].get("suite") == "sequence-0.1":
        from .order_trials import score_orders

        if partial:
            raise ValueError("Order contrasts require all 24 trajectories")
        result = score_orders(path, deep)
        print(result)
        return result
    result = audit_run(path, deep, partial)
    print(path, result["totals"], "missing", result["missing"])
    if not partial and config["config"].get("source") and deep:
        from .statistics import analyze

        print(analyze(path)["contrasts"])
    return result


def physical(a):
    from .trials import run, run_frozen

    print(a.out.resolve(), flush=True)
    if a.suite == CUBES:
        from .cube_trials import run as run_cubes

        if a.policy != "scripted" or a.manifest or a.mode or a.workers != 1:
            raise ValueError(
                "Use the scripted cube check or colors.evaluate(task, policy)"
            )
        return run_cubes(
            a.out, split=a.split or "test", limit=a.limit, stop_file=a.stop_file
        )
    if (a.split or a.mode) and a.suite != "colors_pairs":
        raise ValueError("--split and --mode require colors_pairs")
    if a.suite == "colors_core":
        from .catalog import CORE_ROOT

        run_frozen(
            a.manifest or CORE_ROOT,
            a.out,
            a.policy,
            a.limit,
            a.workers,
            stop_file=a.stop_file,
        )
        if a.stop_file and a.stop_file.is_file():
            return
    else:
        if a.stop_file:
            raise ValueError("Use --stop-file with colors_core")
        if a.manifest or a.workers != 1:
            raise ValueError(
                "Only colors_core accepts a certified manifest and multiple workers"
            )
        if a.suite == "colors_sequence":
            from .order_trials import collect_orders

            if a.policy != "scripted" or a.limit:
                raise ValueError("Run the full scripted permutation set")
            print(collect_orders(a.out))
            return
        if a.suite == "colors_length":
            from .length import execute_length

            if a.policy != "scripted":
                raise ValueError("The length diagnostic uses scripted trajectories")
            execute_length(a.out, a.limit)
            return
        if a.suite == "colors_pairs":
            from .binary import pair_tasks

            group = a.split or "test"
            mode = a.mode or "visual-strict"
            run(
                a.out,
                pair_tasks(group, mode=mode),
                a.policy,
                dict(suite="p1", mode=mode, group=group, fold=0, seed=1019),
                limit=a.limit,
            )
            report(a.out, deep=True, partial=bool(a.limit))
            return
        cfg = {
            "colors_station": dict(scope="coverage", seed=1831),
            "colors_questions": dict(scope="questions", seed=1741, blocks=10),
            "colors_compass": dict(scope="compass", seed=43),
        }
        run(a.out, load(a.suite), a.policy, cfg[a.suite], limit=a.limit)
    report(a.out, deep=True, partial=bool(a.limit))


def execute(a):
    if a.command == "doctor":
        from .doctor import run as check_installation

        if a.prepare_windows:
            from .doctor import prepare_windows

            prepare_windows()
        check_installation(sim=a.sim, data=a.data, as_json=a.json)
    elif a.command == "task":
        from .task_config import load_task, task_reference
        from .evaluate import horizon

        ref = task_reference(
            a.suite,
            0 if a.task_id is None else a.task_id,
            split=a.split,
            variant=a.variant,
            demo_id=a.demo_id,
        )
        t = load_task(ref)
        raw = json.dumps(ref, indent=2, sort_keys=True)
        if a.out is not None:
            if a.out.suffix.lower() != ".json":
                raise ValueError("Choose a new .json path")
            a.out.parent.mkdir(exist_ok=True, parents=True)
            with a.out.open("x", encoding="utf8", newline="\n") as f:
                f.write(raw + "\n")
        if a.json:
            print(raw)
        else:
            print(t.language)
            print(
                a.suite,
                ref.get("split", t.group if ref["kind"] == "matched" else "train"),
                "task",
                a.task_id if a.task_id is not None else 0,
                "demo" if "demo_id" in ref else "variant",
                ref.get("demo_id", ref.get("variant", "main")),
            )
            print(
                len(t.objects),
                "objects,",
                len(t.steps),
                "steps,",
                horizon(t),
                "controls",
            )
            print(t.episode_id)
            if a.out is not None:
                print("Saved", a.out)
    elif a.command == "compare":
        from .matched import NAME, compare, task_reference
        from .matched_checks import slot

        task = load(NAME, split=a.split)[a.task_id]
        peer = compare(task, a.axis)
        if a.json:
            print(
                json.dumps(
                    {"A": task_reference(task), "B": task_reference(peer)}, indent=2
                )
            )
        else:
            for label, item in (("A", task), ("B", peer)):
                print(f"{label} [{item.group}, slot {slot(item) + 1}] {item.language}")
    elif a.command == "list":
        rows = [
            describe(s).record()
            for s in list_suites(series="all" if a.all else a.series)
        ]
        if a.all:
            rows.extend(
                dict(name=s, category="generator")
                for s in SUITES
                if s not in list_suites(series="all")
            )
        if a.json:
            print(json.dumps(rows, indent=2))
        else:
            for row in rows:
                splits = "  ".join(f"{s}={n}" for s, n in row.get("splits", {}).items())
                demos = (
                    f"  demos={row['demonstrations']}"
                    if row.get("demonstrations")
                    else ""
                )
                title = f"  {row['title']}" if "title" in row else ""
                print(
                    f"{row['name']:<23} {row['category']:<13} {splits}{demos}{title}".rstrip()
                )
    elif a.command == "train-plan":
        from .training_protocol import training_plan

        plan = training_plan(a.suite, a.protocol, sources=a.sources, edition=a.edition)
        if a.out:
            plan.write(a.out)
        report = plan.manifest()
        if a.json:
            print(json.dumps(report, indent=2))
        else:
            print(
                plan.suite,
                plan.protocol,
                plan.edition,
                f"{report['kept']}/{report['available']} demonstrations",
                f"in {report['kept_groups']} complete scenes",
            )
            print(
                "Protected layouts",
                report["protected_layouts"],
                "retained overlaps",
                report["layout_hits_after"],
            )
            for split, count in (
                ("test", "held_out"),
                ("validation", "validation_held_out"),
            ):
                if report[count]:
                    print(
                        split.capitalize(),
                        report[split + "_exposed_before"],
                        "->",
                        report[split + "_exposed_after"],
                        "of",
                        report[count],
                        "held-out concepts",
                    )
            for name in plan.sources:
                row = report["breakdown"][name]
                print(
                    name,
                    f"{row['kept']}/{row['available']}",
                    "kept,",
                    row["direct"],
                    "direct exclusions,",
                    row["companions"],
                    "companions",
                )
            print("SHA-256", plan.checksum)
    elif a.command == "check-mix":
        from .mixture import check_mixture

        report = check_mixture(
            a.suite, a.train, edition=a.edition, classic_plan=a.classic_plan
        )
        if a.json:
            print(json.dumps(report, indent=2))
        else:
            print(
                a.suite,
                report["unit"],
                f"{report['exposed']}/{report['held_out']} exposed",
            )
            for name, row in report["sources"].items():
                print(
                    name,
                    row["exposed"],
                    "exposed,",
                    row["shared_layouts"],
                    "shared layouts",
                )
                if "longer_than_two" in row:
                    print(
                        " ",
                        row["longer_than_two"],
                        "long training episodes,",
                        row["including_contiguous_segments"],
                        "exposed including contiguous segments",
                    )
        if report["overlap"] and a.fail_on_overlap:
            raise SystemExit(1)
    elif a.command == "check-catalog":
        from .registry_checks import verify_catalog

        rows = verify_catalog(a.suite, series=a.series)
        if a.json:
            print(json.dumps(rows, indent=2))
        else:
            for key, values in rows.items():
                print("OK", key, values["protocol"], values["counts"])
    elif a.command in ("report-result", "review-result"):
        from .leaderboard import prepare_submission, review_submission, write_card

        if a.command == "report-result":
            card = prepare_submission(
                a.run,
                model=a.model,
                team=a.team,
                parameters=a.parameters,
                evidence=a.evidence,
                logo=a.logo,
            )
        else:
            card = review_submission(
                a.run, a.report, issue=a.issue, reviewed=a.reviewed, logo=a.logo
            )
        write_card(a.out, card)
        print(a.out, card["suite"], card["protocol"], card["primary"], card["control"])
    elif a.command == "check-evaluation":
        from .runner import audit_evaluation

        summary = audit_evaluation(a.path)
        summary.pop("rows")
        print(json.dumps(summary, indent=2))
    elif a.command == "replay-demo":
        from .playback import replay_demo

        row = replay_demo(a.suite, a.task_id, a.demo_id, root=a.root, pixels=a.pixels)
        print(json.dumps(row, indent=2))
        cameras = row["cameras"]
        if not row["strict"] or (
            a.exact
            and (
                not row["proprio_match"]
                or not row.get("simulator_match", True)
                or cameras["frames"] != cameras["identical"]
            )
        ):
            raise ValueError("Replay did not meet the requested agreement")
    elif a.command == "fetch":
        from .fetch import fetch_demos

        def progress(name, received, total, retry):
            note = f" (retry {retry})" if retry else ""
            print(
                f"Fetching {name} {received:,}/{total:,} bytes{note}",
                file=sys.stderr,
                flush=True,
            )

        try:
            options = dict(
                root=a.root,
                source=a.source,
                dry_run=a.dry_run,
                progress=progress,
                workers=a.workers,
            )
            edition = a.edition or (
                "1.2" if a.shard is not None or a.updates else "1.0"
            )
            if edition == "1.2":
                from .training_fetch import fetch_training

                if a.task_id is not None:
                    raise ValueError("Data 1.2 uses --shard or --all")
                result = fetch_training(
                    a.suite, a.shard, updates_only=a.updates, **options
                )
            else:
                if a.shard is not None or a.updates:
                    raise ValueError("Data 1.0 uses --task-id or --all")
                result = fetch_demos(a.suite, a.task_id, **options)
        except OSError as exc:
            raise ValueError(str(exc)) from exc
        for row in result["files"]:
            cached = row.get("cached_bytes")
            note = f" ({cached:,} cached)" if cached else ""
            print(row["status"], row["file"], f"{row['bytes']:,} bytes{note}")
        print(f"{result['bytes']:,} new bytes in {result['root']}")
    elif a.command == "materialize":
        from .matched_data import materialize

        print(materialize(a.task_id, a.demo_id, a.out, root=a.root))
    elif a.command == "demos":
        if a.suite != CUBES:
            from .demonstrations import verify_files

            for path in verify_files(a.suite, a.task_id, root=a.root, verify=a.verify):
                print("OK" if a.verify else "Found", path)
            return
        from .cube_data import demo_root, demo_path, is_archive, open_task, task_file

        root = demo_root(a.root)
        packed = is_archive(root)
        for tid in range(20) if a.task_id is None else [a.task_id]:
            if tid not in range(20):
                raise ValueError("CUBES-COLORS task IDs run from 0 to 19")
            if packed:
                from .cube_archive import PREFIX

                path = f"{root}!/{PREFIX}{task_file('.', tid).name}"
            else:
                path = demo_path(tid, root)
            if a.verify or packed:
                with open_task(tid, root, verify=a.verify):
                    pass
            print("OK" if a.verify else "Found", path)
    elif a.command == "demo":
        run_demo(a)
    elif a.command == "compose":
        from .author import load_program, write_program

        task = load_program(a.path)
        print(task.language)
        print("Initial bindings", task.bindings, "legal plan", task.order)
        if a.out:
            print(write_program(task, a.out))
    elif a.command == "generate":
        from .generator import Request, freeze, domain

        request = Request(
            seed=a.seed,
            hue=a.hue,
            goal=a.goal,
            **{
                k: getattr(a, k)
                for k in ("shape", "space", "operation", "sequence", "total", "color")
                if getattr(a, k) is not None
            },
        )
        samples = freeze(request, a.count, a.out, start=a.index, version=a.sampler)
        print(
            len(domain(request)),
            "feasible ordinal cells,",
            len(samples),
            "diagnostic programs in",
            a.out,
        )
        for s in samples[:3]:
            print(f"{s.total:.2f}", s.task.language)
            print(a.out / "programs" / (s.task.episode_id + ".json"))
        if a.probe:
            from .probe import execute

            execute(a.out)
    elif a.command == "studio":
        from .studio import export, serve

        if a.offline:
            from .workbench import export as offline

            if (
                a.open
                or a.port
                or a.export
                or a.source
                or a.video is not None
                or a.archive
            ):
                raise ValueError(
                    "Use --offline with a standalone HTML destination only"
                )
            print(offline(a.offline))
        elif a.export:
            if a.open or a.port:
                raise ValueError("Use --open or --port with live Studio")
            export(a.export, a.source, video=a.video)
            if a.archive:
                from .archive import package

                print(package(a.export, a.archive))
        else:
            if a.source or a.video is not None or a.archive:
                raise ValueError("--source, --archive and --video require --export")
            serve(a.out, a.port, a.open)
    elif a.command == "check-generator":
        from .generator_validation import validate

        result = validate(a.path)
        print(result["overall"], result["eligible_wilson95"], result["compiler"])
    elif a.command == "probe":
        if a.check_only:
            from .generator import check

            print(len(check(a.path)), "verified diagnostic programs")
        else:
            from .probe import execute

            execute(a.path, a.limit)
    elif a.command == "replay":
        from .inspection import inspect

        inspect(
            a.path,
            a.episode_id,
            a.out,
            bool(which("ffmpeg")) if a.video is None else a.video,
        )
    elif a.command == "screen":
        from .preflight import preflight

        preflight(a.path, a.fold, a.layouts, a.seed, stop_file=a.stop_file)
    elif a.command == "certify":
        from .eligibility import certify

        certify(a.screen, a.out)
    elif a.command == "remeasure":
        from .portability import remeasure

        remeasure(a.path, a.out, a.limit)
    elif a.command == "run":
        physical(a)
    elif a.command == "reference":
        from .corpus import collect_reference
        from .eligibility import load_frozen
        from .validation import read_manifest

        load_frozen(a.manifest)
        h, _ = read_manifest(a.manifest)
        collect_reference(
            a.out, a.manifest, h["config"]["fold"], a.seed, stop_file=a.stop_file
        )
    elif a.command == "export":
        from .dataset import export

        print(export(a.path, a.out, a.limit))
    elif a.command == "compile":
        if a.path.suffix in (".yaml", ".yml"):
            from .recipes import compile_recipe

            print(
                compile_recipe(
                    a.path,
                    None if a.dry_run else a.out,
                    fold=a.fold,
                    seed=a.seed,
                    budget=a.budget,
                )
            )
        else:
            from .protocol import compile_core

            if (
                any(v is not None for v in (a.fold, a.seed, a.budget, a.out))
                or a.dry_run
            ):
                raise ValueError("Recipe options require a YAML file")
            compile_core(a.path)
    elif a.command == "audit":
        if (a.path / "attempts").is_dir():
            from .production import audit

            return audit(a.path, a.manifest)
        if a.manifest:
            raise ValueError("--manifest requires a physical training batch")
        if a.path.is_dir():
            from .eligibility import load_frozen

            print("certified episodes", len(load_frozen(a.path)))
        else:
            from .protocol import audit_file

            print(audit_file(a.path)["sizes"])
    elif a.command == "schedule":
        from .production import schedule_view

        schedule_view(a.source, a.recipe, a.out, a.manifest, fold=a.fold)
    elif a.command in ("collect", "evaluate"):
        from .recipes import legacy_suite, read_yaml

        if a.recipe and (a.recipe.is_dir() or "suite" not in read_yaml(a.recipe)):
            if a.policy != "scripted" or a.rgb or a.command == "evaluate":
                raise ValueError(
                    "Use collect for recipe production. Use run --suite colors_core for certified evaluation."
                )
            from .production import collect as produce

            return produce(
                a.recipe,
                a.out,
                phase_name=a.phase,
                limit=a.limit,
                stop_file=a.stop_file,
                external=a.manifest,
                seed=a.seed,
                budget=a.budget,
                fold=a.fold,
            )
        if (
            any(
                v is not None
                for v in (a.fold, a.seed, a.budget, a.limit, a.manifest, a.stop_file)
            )
            or a.phase != "all"
        ):
            raise ValueError("Fixed suites cannot accept training options")
        from .collect import collect

        if a.recipe:
            a.suite = legacy_suite(a.recipe)
        if a.expert and a.policy != "scripted":
            raise ValueError("Conflicting expert and policy")
        if a.policy == "fixed-order" and a.suite != "colors_towers":
            raise ValueError(
                "fixed-order requires a sequence. Use recipes/towers.yaml."
            )
        collect(a.out, a.suite, a.policy == "fixed-order", a.rgb)
        report(a.out)
    elif a.command == "report":
        report(a.path, a.deep, a.partial)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if not argv or argv in (["-h"], ["--help"]):
        print(OVERVIEW)
        return
    p = parser()
    args = p.parse_args(argv)
    try:
        execute(args)
    except ModuleNotFoundError as e:
        if e.name not in {
            "numpy",
            "cv2",
            "mujoco",
            "robosuite",
            "scipy",
            "PIL",
            "h5py",
            "numba",
        }:
            raise
        if args.command == "demos":
            p.error(
                f"Missing {e.name}. Install the data extra with pip install '.[data]'."
            )
        p.error(
            f"Missing {e.name}. Run colors-bench doctor and install the sim extra for this command."
        )
    except (ValueError, FileNotFoundError, FileExistsError, IndexError) as e:
        p.error(str(e))
