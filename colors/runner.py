"""Fixed-horizon evaluation from one RGB camera, proprioception and language."""

from datetime import datetime, timezone
import gzip
import json
from math import dist
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from .assessment import evaluation_plan, summarize
from .catalog import describe
from .coding import lock
from .evaluate import observe, score, horizon
from .protocol import require
from .registry_checks import verify_catalog
from .station import canonical, digest, seed_for, destination
from .validation import check_trace

VERSION = "colors-evaluation-1"
FILES = ("initial.png", "states.json.gz", "trace.npz")
POLICY_ERRORS = ("invalid_action", "timeout", "policy_exception")


def _call(policy, observation=None):
    import numpy as np

    try:
        if observation is None:
            policy.reset()
            return None, None
        action = np.asarray(policy.act(observation))
        if (
            action.shape != (7,)
            or action.dtype.kind not in "fiu"
            or not np.isfinite(action).all()
            or np.max(np.abs(action.astype(float))) > 1
        ):
            return None, "invalid_action"
        return action.astype(np.float64, copy=True), None
    except TimeoutError:
        return None, "timeout"
    except MemoryError:
        raise
    except Exception:
        return None, "policy_exception"


def _verdict(task, frames, error):
    if error is None:
        return score(task, frames)
    require(error in POLICY_ERRORS, "Unknown policy error")
    return dict(
        episode_id=task.episode_id,
        first=None,
        first_correct=False,
        process=False,
        final=False,
        strict=False,
        masked=False,
        recovered=False,
        failure=error,
        events=[],
    )


def _measure(case, world, rgb):
    if case.suite != "colors_core":
        return {}
    from .vision import masks, stats, compare
    from .validation import BANDS

    t = case.task
    values = stats(rgb, masks(world))
    m = compare(values, t)
    lo, hi = BANDS[t.level]
    if m["delta_e76"] is None or not lo <= m["delta_e76"] < hi:
        m["issues"].append("out_of_band")
    other = [o.name for o in t.objects if o.shape != t.cell[1]]
    if (
        any(values[k]["lab"] is None for k in other)
        or abs(values[other[0]]["lab"][0] - values[other[1]]["lab"][0]) < 1.5
    ):
        m["issues"].append("ambiguous_second_pair")
    return m


def _row(case, meta, frames):
    verdict = _verdict(case.task, frames, meta["policy_error"])
    require(
        canonical(verdict) == canonical(meta["score"]),
        "Stored verdict differs from the trace",
    )
    result = dict(
        verdict,
        initial_physics=meta["initial_physics"],
        image_digest=meta["image_digest"],
        physics=meta["physics"],
        policy_error=meta["policy_error"],
        actions=meta["actions"],
    )
    if case.suite == "colors_core":
        t = case.task
        _check_measurement(case, meta["photometry"])
        result.update(meta["photometry"])
        xy = frames[-1]["objects"][t.target][:2]
        result["destination_error_mm"] = 1000 * dist(xy, destination(t.cell[2])[:2])
    return result


def _check_measurement(case, values):
    """Stop on an invalid render before consuming a policy action."""
    from .validation import BANDS

    lo, hi = BANDS[case.task.level]
    require(
        set(values) == {"delta_e76", "delta_l", "issues"}
        and values["issues"] == []
        and type(values["delta_e76"]) in (float, int)
        and lo <= values["delta_e76"] < hi
        and type(values["delta_l"]) in (float, int)
        and values["delta_l"] >= 1.5,
        f"Recheck the renderer for {case.key}. Visual calibration failed. Retry this same case.",
    )


def _execute(case, policy, run_id, folder):
    import numpy as np
    from PIL import Image
    from .dataset import fingerprint

    task = case.task
    frames, actions, q, v = [], [], [], []
    with task.make_env() as w:

        def capture():
            frames.append(w.state())
            q.append(w.d.qpos.copy())
            v.append(w.d.qvel.copy())

        capture()
        obs = observe(w)
        image = obs["rgb"].copy()
        measured = _measure(case, w, image)
        if case.suite == "colors_core":
            _check_measurement(case, measured)
        _, error = _call(policy)
        for i in range(horizon(task)):
            if error:
                break
            action, error = _call(policy, observe(w) if i else obs)
            if error:
                break
            actions.append(action)
            w.step(action)
            capture()
    controls = np.asarray(actions, dtype=np.float64).reshape(-1, 7)
    meta = dict(
        case=case.record(),
        run_id=run_id,
        actions=len(actions),
        policy_error=error,
        initial_physics=digest([q[0].tolist(), v[0].tolist()]),
        physics=digest(
            [np.asarray(q).tolist(), np.asarray(v).tolist(), controls.tolist()]
        ),
        image_digest=digest(image.tolist()),
        photometry=measured,
        score=_verdict(task, frames, error),
    )
    if folder is not None:
        Image.fromarray(image).save(folder / "initial.png")
        with gzip.open(
            folder / "states.json.gz", "wt", encoding="utf8", compresslevel=3
        ) as f:
            f.write(canonical(frames))
        np.savez_compressed(
            folder / "trace.npz",
            action=controls,
            qpos=q,
            qvel=v,
            time=[s["t"] for s in frames],
        )
        meta["files"] = {key: fingerprint(folder / key) for key in FILES}
        (folder / "result.json").write_text(canonical(meta), encoding="utf8")
    return _row(case, meta, frames)


def _checked(case, folder, run_id):
    from .dataset import fingerprint
    from PIL import Image
    import numpy as np

    meta = json.loads((folder / "result.json").read_text(encoding="utf8"))
    n = meta["actions"]
    require(
        meta["case"] == case.record()
        and meta["run_id"] == run_id
        and type(n) is int
        and 0 <= n <= horizon(case.task)
        and (n == horizon(case.task)) == (meta["policy_error"] is None)
        and meta["files"] == {k: fingerprint(folder / k) for k in FILES},
        "Corrupt or mismatched evaluation record",
    )
    with Image.open(folder / "initial.png") as im:
        require(
            im.mode == "RGB"
            and im.size == (224, 224)
            and digest(np.asarray(im).tolist()) == meta["image_digest"],
            "Stored first frame changed",
        )
    with gzip.open(folder / "states.json.gz", "rb") as f:
        data = f.read(16 * 1024**2 + 1)
        require(len(data) <= 16 * 1024**2, "Oversized state log")
        frames = json.loads(data)
    check_trace(case.task.record(), folder, meta, frames, n)
    return _row(case, meta, frames)


def _config(plan, split, paraphrases, policy_id, training=None):
    config = dict(
        version=VERSION,
        suite=plan[0].suite,
        split=split,
        protocol=describe(plan[0].suite).protocol,
        policy_id=policy_id,
        paraphrases=paraphrases,
        observation="rgb-proprio-language",
        roster=digest([c.record() for c in plan]),
    )
    if training is not None:
        from .training_protocol import TrainingPlan

        require(
            isinstance(training, TrainingPlan) and training.suite == config["suite"],
            "Training plan must match the evaluation target",
        )
        config["training"] = training.binding()
    return config


def _stored_training(config):
    """Rebuild a declared plan before regrading. Older runs have no declaration."""
    if "training" not in config:
        return None
    from .training_protocol import training_plan

    row = config["training"]
    require(isinstance(row, dict), "Invalid training declaration")
    return training_plan(
        config["suite"],
        row.get("protocol"),
        edition=row.get("edition"),
        sources=row.get("sources"),
    )


def _finish(plan, rows, config, out, *, read_only=False):
    results = [rows[c.key] for c in plan if c.key in rows]
    if len(plan) == len(rows):
        summary = summarize(plan, results)
    else:
        summary = dict(
            suite=plan[0].suite,
            complete=False,
            planned=len(plan),
            completed=len(rows),
            missing=len(plan) - len(rows),
        )
    summary["run"] = config
    summary["results_digest"] = digest(results)
    if out is not None:
        file = out / "interruptions.jsonl"
        summary["interruptions"] = (
            len(file.read_text(encoding="utf8").splitlines()) if file.exists() else 0
        )
        if summary["complete"] and read_only:
            require(
                (out / "summary.json").is_file()
                and canonical(json.loads((out / "summary.json").read_bytes()))
                == canonical(summary),
                "Stored summary differs from the regraded evaluation",
            )
        elif summary["complete"]:
            lock(
                out / "summary.json",
                json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n",
            )
        elif (out / "summary.json").exists():
            raise ValueError("A completed evaluation is now missing cases")
    return dict(summary, rows=results)


def _existing(plan, out, config):
    root = out / "cases"
    expected = {c.key: c for c in plan}
    require(
        root.is_dir()
        and all(p.is_dir() and p.name in expected for p in root.iterdir()),
        "Unknown case in the evaluation folder",
    )
    run_id = digest(config)
    return {
        c.key: _checked(c, root / c.key, run_id)
        for c in plan
        if (root / c.key).exists()
    }


def _check_evidence_files(out):
    """Only open bounded, regular files from the selected evidence directory."""
    from zipfile import ZipFile

    def local(path, limit):
        require(
            path.is_file() and path.resolve() == path and path.stat().st_size <= limit,
            "Missing, linked or oversized evaluation file",
        )

    local(out / "run.json", 65536)
    for name in ("summary.json", "interruptions.jsonl"):
        if (out / name).exists():
            local(out / name, 8 * 1024**2)
    root = out / "cases"
    require(root.is_dir() and root.resolve() == root, "Invalid evidence root")
    for i, case in enumerate(root.iterdir()):
        require(
            i < 2880 and case.is_dir() and case.resolve() == case,
            "Invalid evaluation case folder",
        )
        for name in (*FILES, "result.json"):
            local(case / name, 4 * 1024**2)
        with ZipFile(case / "trace.npz") as trace:
            require(
                sorted(trace.namelist())
                == ["action.npy", "qpos.npy", "qvel.npy", "time.npy"]
                and sum(m.file_size for m in trace.infolist()) <= 4 * 1024**2,
                "Unexpected numeric trace archive",
            )


def audit_evaluation(out, *, read_only=False):
    """Reload the frozen plan and independently regrade every saved episode."""
    out = Path(out)
    if read_only:
        out = out.resolve(strict=True)
        _check_evidence_files(out)
    config = json.loads((out / "run.json").read_text(encoding="utf8"))
    verify_catalog(config["suite"])
    plan = evaluation_plan(
        config["suite"], split=config["split"], paraphrases=config["paraphrases"]
    )
    require(
        canonical(
            _config(
                plan,
                config["split"],
                config["paraphrases"],
                config["policy_id"],
                _stored_training(config),
            )
        )
        == canonical(config),
        "Evaluation configuration changed",
    )
    return _finish(plan, _existing(plan, out, config), config, out, read_only=read_only)


def evaluate_suite(
    name,
    policy,
    *,
    split=None,
    paraphrases=False,
    out=None,
    policy_id=None,
    training_plan=None,
    resume=False,
    limit=None,
    stop_file=None,
):
    """Run a registered roster, optionally persisting replayable evidence.

    A saved run needs a stable policy/checkpoint ID. Use resume=True to recheck
    finished cases before running any missing cases. A partial run returns
    coverage and rows without a score. Policy exceptions fail the current case.
    Simulator failures stop the run so the same case can be retried.
    Pass the exact TrainingPlan used for training to bind its selection to every case.
    """
    require(
        callable(getattr(policy, "reset", None))
        and callable(getattr(policy, "act", None)),
        "A policy must implement reset() and act(obs)",
    )
    require(
        limit is None or type(limit) is int and limit > 0, "Invalid evaluation limit"
    )
    require(
        type(resume) is bool and (not resume or out is not None),
        "Resume needs an output directory",
    )
    require(
        policy_id is None
        or type(policy_id) is str
        and 0 < len(policy_id.strip()) <= 256,
        "Use a nonempty policy ID of at most 256 characters",
    )
    verify_catalog(name)
    plan = evaluation_plan(name, split=split, paraphrases=paraphrases)
    config = _config(plan, split, paraphrases, policy_id, training_plan)
    run_id = digest(config)
    rows = {}
    if out is not None:
        require(policy_id is not None, "Supply policy_id for a saved evaluation")
        out = Path(out)
        if resume:
            require((out / "run.json").is_file(), "No stored evaluation to resume")
            lock(out / "run.json", canonical(config) + "\n")
            rows = _existing(plan, out, config)
        else:
            out.mkdir(parents=True, exist_ok=True)
            require(not any(out.iterdir()), "Use an empty folder or resume=True")
            lock(out / "run.json", canonical(config) + "\n")
            (out / "cases").mkdir()
    presentation = list(plan)
    Random(seed_for(VERSION, config["roster"])).shuffle(presentation)
    executed = 0
    for case in presentation:
        if case.key in rows:
            continue
        if (
            limit is not None
            and executed >= limit
            or stop_file
            and Path(stop_file).exists()
        ):
            break
        if out is None:
            rows[case.key] = _execute(case, policy, run_id, None)
        else:
            try:
                with TemporaryDirectory(dir=out, prefix=".pending-") as tmp:
                    stage = Path(tmp) / "case"
                    stage.mkdir()
                    _execute(case, policy, run_id, stage)
                    rows[case.key] = _checked(case, stage, run_id)
                    stage.rename(out / "cases" / case.key)
            except Exception as exc:
                with (out / "interruptions.jsonl").open("a", encoding="utf8") as f:
                    f.write(
                        canonical(
                            dict(
                                episode_id=case.key,
                                exception=type(exc).__name__,
                                utc=datetime.now(timezone.utc).isoformat(),
                            )
                        )
                        + "\n"
                    )
                raise
        executed += 1
    return _finish(plan, rows, config, out)
