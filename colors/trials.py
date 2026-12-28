"""Frozen physical probes. Each episode commits only after saving its raw evidence."""

from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import json
import gzip
import sys
import platform
from importlib.metadata import version
from .station import VERSION, HORIZON, canonical, digest, suite_tasks
from .judge import grade


def freeze(folder, tasks, policy, config):
    folder = Path(folder)
    manifest = "".join(canonical(t.record()) + "\n" for t in tasks)
    if len(set(t.episode_id for t in tasks)) != len(tasks) or not tasks:
        raise ValueError("Empty or duplicate task list")
    info = dict(
        protocol=VERSION,
        policy=policy,
        config=config,
        manifest_digest=digest(manifest),
        n=len(tasks),
        python=platform.python_version(),
        system=platform.system(),
        versions={
            name: version(name)
            for name in ("mujoco", "robosuite", "numpy", "scipy", "opencv-python")
        },
    )
    folder.mkdir(parents=True, exist_ok=True)
    for name, payload in [
        ("manifest.jsonl", manifest),
        ("resolved.json", canonical(info)),
    ]:
        path = folder / name
        if path.exists():
            if path.read_text(encoding="utf8") != payload:
                raise ValueError(f"Run mismatch: {name}")
        else:
            with path.open("x", encoding="utf8", newline="\n") as f:
                f.write(payload)
    return folder


def capture(task, path, policy, expected=None, *, environment=None):
    from contextlib import nullcontext
    from .dataset import fingerprint
    import numpy as np
    from PIL import Image
    from .vision import masks, resize, stats, compare

    start = perf_counter()
    frames, actions, qpos, qvel = [], [], [], []
    if environment is not None and environment.task != task:
        raise ValueError("A resettable world must have the same task and initial scene")
    with task.make_env() if environment is None else nullcontext(environment) as w:
        if environment is not None:
            w.reset()
        image = resize(w.render())
        if expected is not None and digest(image.tolist()) != expected:
            raise ValueError("Policy frame differs from the certified frame")
        Image.fromarray(image).save(path / "initial.png")
        info = stats(image, masks(w))
        measured = compare(info, task)

        def tick():
            frames.append(w.state())
            qpos.append(w.d.qpos.copy())
            qvel.append(w.d.qvel.copy())

        tick()
        if policy == "scripted":
            stream = w.actions()
        elif policy.startswith("selector-"):
            from .baselines import select

            picked = select(policy[9:], task.record()["objects"], info)
            if picked is None:
                stream = (np.r_[np.zeros(6), -1.0] for _ in range(HORIZON))
            else:
                stream = w.actions(name=picked)
        else:
            raise ValueError(f"Unknown baseline {policy}")
        for action in stream:
            actions.append(action)
            w.step(action)
            tick()
        if len(actions) != HORIZON:
            raise ValueError("Invalid episode length")
        Image.fromarray(resize(w.render())).save(path / "final.png")
        np.savez_compressed(
            path / "trace.npz",
            qpos=qpos,
            qvel=qvel,
            action=actions,
            time=[s["t"] for s in frames],
        )
    with gzip.open(
        path / "states.json.gz", "wt", encoding="utf8", compresslevel=4
    ) as f:
        json.dump(frames, f, separators=(",", ":"), allow_nan=False)
    result = grade(task.record(), frames)
    meta = dict(
        task_digest=digest(task.record()),
        files={
            name: fingerprint(path / name)
            for name in ("initial.png", "final.png", "trace.npz", "states.json.gz")
        },
        seconds=perf_counter() - start,
        levels=task.level,
        observed=measured,
        objects=info,
        policy=policy,
        initial_physics=digest([qpos[0].tolist(), qvel[0].tolist()]),
        physics=digest([np.asarray(x).tolist() for x in (qpos, qvel, actions)]),
        score=result,
        policy_error=None,
        predicted_slot=None,
    )
    (path / "result.json").write_text(canonical(meta), encoding="utf8")
    return meta


def run(
    folder,
    tasks,
    policy="scripted",
    config=None,
    limit=None,
    expected=None,
    shard=(0, 1),
    stop_file=None,
):
    tasks = tuple(tasks)
    folder = freeze(folder, tasks, policy, config or {})
    count = 0
    for i, task in enumerate(tasks):
        if stop_file and Path(stop_file).is_file():
            print("Paused before episode", i + 1, flush=True)
            return
        if i % shard[1] != shard[0]:
            continue
        path = folder / task.episode_id
        if path.exists():
            done = json.loads((path / "result.json").read_text())
            if done["task_digest"] != digest(task.record()) or done["policy"] != policy:
                raise ValueError("Bad checkpoint")
            continue
        if limit is not None and count >= limit:
            break
        try:
            with TemporaryDirectory(dir=folder, prefix=".pending-") as tmp:
                stage = Path(tmp) / "episode"
                stage.mkdir()
                meta = capture(
                    task,
                    stage,
                    policy,
                    expected[task.episode_id] if expected is not None else None,
                )
                stage.rename(path)
        except Exception as exc:
            with (folder / "errors.jsonl").open("a", encoding="utf8") as f:
                print(
                    canonical(
                        dict(
                            episode_id=task.episode_id,
                            type=type(exc).__name__,
                            message=str(exc),
                        )
                    ),
                    file=f,
                )
            raise
        count += 1
        if (
            i % 10 == 0
            or i + 1 == len(tasks)
            or not meta["score"]["strict"]
            or meta["observed"]["issues"]
        ):
            print(
                i + 1,
                len(tasks),
                task.episode_id,
                task.cell,
                meta["score"]["failure"],
                meta["observed"]["issues"],
                flush=True,
            )


def run_frozen(
    source,
    folder,
    policy="scripted",
    limit=None,
    workers=1,
    *,
    stop_file=None,
):
    from .eligibility import load_frozen
    from .validation import read_manifest

    tasks = load_frozen(source)
    header, _ = read_manifest(source)
    config = {**header["config"], "source": header["manifest_digest"]}
    expected = {
        r["episode_id"]: r["image_digest"]
        for r in map(
            json.loads, (Path(source) / "measurements.jsonl").read_text().splitlines()
        )
    }
    if workers == 1:
        return run(
            folder,
            tasks,
            policy,
            config,
            limit,
            expected,
            stop_file=stop_file,
        )
    if not 1 < workers <= 4 or limit is not None:
        raise ValueError("Use one worker for limited runs, or 1 to 4 for full runs")
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context

    freeze(folder, tasks, policy, config)
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=get_context("spawn")
    ) as pool:
        jobs = [
            pool.submit(
                run,
                folder,
                tasks,
                policy,
                config,
                None,
                expected,
                (i, workers),
                stop_file,
            )
            for i in range(workers)
        ]
        for job in jobs:
            job.result()


if __name__ == "__main__":
    run(
        sys.argv[1],
        suite_tasks(scope="coverage", seed=1831),
        config={"scope": "coverage", "seed": 1831},
    )
