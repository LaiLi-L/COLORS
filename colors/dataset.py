"""Compact demonstration export with independent read-back of every submitted sample.

The model loader exposes only the public observation and action. Source identifiers,
truth labels, acceptance metadata and raw state stay in the separate audit manifest.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
import json
from hashlib import sha256
import numpy as np
from .station import canonical, digest, HZ
from .protocol import require


def read_episode(file):
    import h5py

    with h5py.File(file, "r") as h:
        require(
            h.attrs["format"] == "colors-actions-v1" and h.attrs["hz"] == HZ,
            "Unsupported demo",
        )
        action = h["actions"][:]
        rgb = h["obs/rgb"][:]
        proprio = h["obs/proprio"][:]
        time = h["time"][:]
        last_rgb = h["terminal/rgb"][:]
        last_state = h["terminal/proprio"][:]
        text = h.attrs["language"]
    n = len(action)
    require(
        n > 0
        and action.shape == (n, 7)
        and np.isfinite(action).all()
        and np.max(np.abs(action)) <= 1,
        "Invalid control",
    )
    require(
        rgb.shape == (n, 224, 224, 3)
        and rgb.dtype == np.uint8
        and last_rgb.dtype == np.uint8
        and last_rgb.shape == rgb.shape[1:],
        "Invalid video",
    )
    require(
        proprio.shape == (n, 18)
        and np.isfinite(proprio).all()
        and np.isfinite(last_state).all()
        and last_state.shape == (18,),
        "Invalid proprioception",
    )
    require(
        time.shape == (n,) and np.allclose(time, np.arange(n) / HZ, rtol=0, atol=1e-8),
        "Bad observation clock",
    )
    require(isinstance(text, str) and text.strip(), "Missing instruction")
    return dict(
        obs=dict(rgb=rgb, proprio=proprio, language=text),
        actions=action,
        time=time,
        terminal=dict(rgb=last_rgb, proprio=last_state),
    )


def fingerprint(file):
    with open(file, "rb") as stream:
        h = sha256()
        while block := stream.read(1024**2):
            h.update(block)
        return h.hexdigest()


def export_one(task, path, out):
    from PIL import Image
    import h5py
    from .vision import resize
    from .evaluate import score
    from .validation import row_for

    require(task.group == "train", "Export requires a training task")
    if (path / "task.json").exists():
        from .production import read_attempt

        require(read_attempt(task, path)["accepted"], "Unaccepted training attempt")
    else:
        r = row_for(task.record(), path, "scripted", deep=True)
        require(
            r["strict"] and r["first_correct"] and not r["issues"],
            "Rejected demonstration",
        )
    snapshots = {}
    with np.load(path / "trace.npz") as t, task.make_env() as w:
        a = t["action"]
        q = t["qpos"]
        v = t["qvel"]
        times = t["time"] - t["time"][0]
        public = np.c_[q[:, :9], v[:, :9]]
        states = []
        with h5py.File(out, "x") as h:
            h.attrs.update(
                language=task.language,
                format="colors-actions-v1",
                hz=HZ,
                protocol=task.protocol,
                controller="Panda OSC_POSE delta + GRIP",
                source="scripted",
                observation_order="pre_action",
            )
            images = h.create_dataset(
                "obs/rgb",
                shape=(len(a), 224, 224, 3),
                dtype="u1",
                chunks=(1, 224, 224, 3),
                compression="lzf",
            )
            h["obs/proprio"] = public[:-1]
            h["actions"] = a
            h["time"] = times[:-1]
            h["terminal/proprio"] = public[-1]
            for i in range(len(a) + 1):
                if i:
                    w.step(a[i - 1])
                np.testing.assert_allclose(w.d.qpos, q[i], atol=1e-9, rtol=0)
                np.testing.assert_allclose(w.d.qvel, v[i], atol=1e-9, rtol=0)
                np.testing.assert_allclose(w.proprio(), public[i], atol=1e-9, rtol=0)
                states.append(w.state())
                rgb = resize(w.render())
                if i < len(a):
                    images[i] = rgb
                else:
                    h["terminal/rgb"] = rgb
                if i in (0, len(a) // 2, len(a) - 1, len(a)):
                    snapshots[i] = rgb
            require(score(task, states)["strict"], "Expert did not reproduce")
    for i, filename in [(0, "initial.png"), (len(a), "final.png")]:
        with Image.open(path / filename) as im:
            np.testing.assert_array_equal(snapshots[i], np.asarray(im))
    loaded = read_episode(out)
    np.testing.assert_array_equal(loaded["actions"], a)
    np.testing.assert_array_equal(loaded["obs"]["proprio"], public[:-1])
    np.testing.assert_array_equal(loaded["terminal"]["proprio"], public[-1])
    require(loaded["obs"]["language"] == task.language, "Changed instruction")
    for i, img in snapshots.items():
        np.testing.assert_array_equal(
            img, loaded["obs"]["rgb"][i] if i < len(a) else loaded["terminal"]["rgb"]
        )
    return dict(
        episode_id=task.episode_id,
        task_digest=digest(task.record()),
        sha256=fingerprint(out),
        n=len(a),
        rgb_checked=list(snapshots),
        bytes=out.stat().st_size,
    )


def export(base, folder, limit=6):
    """Deterministic prefix of approved training rows. Leave the rest for explicit opt-in."""
    from .eligibility import restore
    from .validation import read_manifest

    base = Path(base)
    root = Path(folder)
    from .cubes import STORAGE_ID as CUBES

    resolved = base / "resolved.json"
    if (
        resolved.is_file()
        and json.loads(resolved.read_text()).get("config", {}).get("suite") == CUBES
    ):
        from .cube_trials import frozen, audit as verify_cubes

        header, plan_rows = frozen(base)
        require(
            header["config"]["split"] == "train",
            "Only the train partition can be exported",
        )
        verify_cubes(base)
        by_id = {t.episode_id: t for _, kind, t in plan_rows if kind == "main"}
        approved = [
            r
            for r in map(json.loads, (base / "results.jsonl").read_text().splitlines())
            if r["accepted"]
        ]

        def source(entry):
            task = by_id[entry["episode_id"]]
            return task, base / task.episode_id
    elif (base / "train.jsonl").exists():
        from .atomic import build
        from .recipes import plan as compile_plan

        details = json.loads((base / "summary.json").read_text())
        raw_index = (base / "train.jsonl").read_text()
        require(digest(raw_index) == details["train_digest"], "Training index changed")
        approved = list(map(json.loads, raw_index.splitlines()))
        rows, stats, _ = compile_plan(json.loads((base / "resolved.json").read_text()))
        require(
            stats["plan_digest"] == details["plan_digest"]
            and canonical([e["request"] for e in approved]) == canonical(rows),
            "Unfilled or mismatched production schedule",
        )
        training = base / details.get("source", ".") / "attempts"

        def source(entry):
            task = build(entry["request"], int(entry["episode_id"].rsplit("-r", 1)[1]))
            require(
                canonical(task.record()) == canonical(entry["task"])
                and task.episode_id == entry["episode_id"],
                "Wrong training request",
            )
            path = training / task.episode_id
            require(
                fingerprint(path / "trace.npz") == entry["source_files"]["trace.npz"],
                "Training source changed",
            )
            return task, path
    else:
        approved = list(
            map(json.loads, (base / "accepted/train.jsonl").read_text().splitlines())
        )
        _, raw = read_manifest(base / "train")
        lookup = {t["episode_id"]: t for t in raw}

        def source(entry):
            t = entry.copy()
            t.pop("executed")
            require(lookup[t["episode_id"]] == t, "Export source changed")
            return restore(t), base / "train" / t["episode_id"]

    require(0 < limit <= len(approved), "Insufficient accepted demonstrations")
    root.mkdir(parents=True, exist_ok=True)
    plan = canonical([digest(t) for t in approved[:limit]])
    frozen = root / "plan.json"
    if frozen.exists():
        require(frozen.read_text() == plan, "Export plan changed")
    else:
        frozen.write_text(plan)
    records = []
    for i, entry in enumerate(approved[:limit]):
        task, path = source(entry)
        folder = root / f"episode-{i:05d}"
        if not folder.exists():
            with TemporaryDirectory(dir=root, prefix=".pending-") as tmp:
                stage = Path(tmp) / "ready"
                stage.mkdir()
                receipt = export_one(task, path, stage / "episode.h5")
                (stage / "receipt.json").write_text(canonical(receipt))
                stage.rename(folder)
        receipt = json.loads((folder / "receipt.json").read_text())
        require(
            receipt["sha256"] == fingerprint(folder / "episode.h5")
            and receipt["task_digest"] == digest(task.record())
            and receipt["episode_id"] == task.episode_id,
            "Export changed",
        )
        records.append(dict(file=f"{folder.name}/episode.h5", **receipt))
        print(i + 1, task.episode_id, receipt["n"], flush=True)
    (root / "index.jsonl").write_text("".join(canonical(x) + "\n" for x in records))
    return dict(
        episodes=len(records),
        steps=sum(r["n"] for r in records),
        bytes=sum(r["bytes"] for r in records),
    )


def episodes(folder):
    """Stream verified HDF5 episodes without the private index or answer keys."""
    root = Path(folder)
    rows = list(map(json.loads, (root / "index.jsonl").read_text().splitlines()))
    require(
        len(rows) == len(json.loads((root / "plan.json").read_text())) > 0,
        "Truncated data export",
    )
    seen = set()
    for i, row in enumerate(rows):
        path = root / f"episode-{i:05d}"
        require(
            row["episode_id"] not in seen and row["file"] == f"{path.name}/episode.h5",
            "Repeated or reordered training row",
        )
        seen.add(row["episode_id"])
        file = path / "episode.h5"
        require(
            row["sha256"] == fingerprint(file)
            and row
            == dict(
                file=row["file"], **json.loads((path / "receipt.json").read_text())
            ),
            "Changed data file",
        )
        data = read_episode(file)
        require(len(data["actions"]) == row["n"], "Missing training actions")
        yield data
