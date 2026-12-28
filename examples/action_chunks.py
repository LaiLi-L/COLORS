"""Read action chunks directly from the COLORS 1.0 training files.

Run from the source tree with python -m examples.action_chunks --help.
A dataset index selects one demonstration. The collator puts its chunks and
the chunks of other selected demonstrations along a single batch dimension.
"""

from argparse import ArgumentParser, BooleanOptionalAction
from contextlib import contextmanager
from functools import lru_cache
from operator import index as integer_index
import os
from pathlib import Path

import numpy as np

import colors


@lru_cache(maxsize=6)
def _suite(name):
    return colors.load(name, split="train")


def _ids(values, count, label):
    values = tuple(range(count) if values is None else values)
    if not values or any(type(i) is not int or not 0 <= i < count for i in values):
        raise ValueError(f"Choose {label} IDs in [0, {count})")
    if len(values) != len(set(values)):
        raise ValueError(f"Duplicate {label} ID")
    return values


def _size(width):
    if type(width) is not int or width < 1:
        raise ValueError("chunk_size must be a positive integer")


def chunks(reader, chunk_size=20, *, wrist=True, render=False, stop=None):
    """One pre-action observation per chunk, up to the exclusive dense stop."""
    _size(chunk_size)
    n = len(reader) if stop is None else stop
    if type(n) is not int or not 0 < n <= len(reader):
        raise ValueError("Choose an exclusive stop within the demonstration")
    if n < len(reader) and not getattr(reader, "dense", True):
        raise ValueError("A shortened training prefix requires dense cameras")
    starts = range(0, n, chunk_size)
    keys = ["rgb", "proprio"] + (["wrist_rgb"] if wrist else [])
    if (
        n == len(reader)
        and hasattr(reader, "decisions")
        and (chunk_size % 20 == 0 or chunk_size >= n)
    ):
        # These exact pre-action pairs are on disk for both camera clocks.
        data = reader.decisions(wrist=wrist)
        obs = {k: data["obs"][k][:: max(1, chunk_size // 20)] for k in keys}
        actions = data["actions"].reshape(n, 7)
    elif not getattr(reader, "dense", True):
        if not render:
            raise ValueError(
                "This demo stores a camera pair every 20 actions. Choose a multiple "
                "of 20 or install the sim extra and enable render=True."
            )
        # Replay only the required observation times. The labels always come from disk.
        actions = reader.trajectory()["actions"]
        frames = [reader.read(t, t + 1, wrist=wrist)["obs"] for t in starts]
        obs = {k: np.concatenate([f[k] for f in frames]) for k in keys}
    else:
        # The release stores dense RGB in blocks of 50 ticks. Decode each block
        # once, regardless of where the requested action chunks start.
        obs = {}
        spans = []
        pos = filled = 0
        while pos < n:
            part = reader.read(pos, min(pos + 50, n), wrist=wrist)
            if len(part["actions"]) != min(50, n - pos):
                raise ValueError("Incomplete action block")
            offset = (-pos) % chunk_size
            for key in keys:
                x = part["obs"][key][offset::chunk_size]
                if key not in obs:
                    obs[key] = np.empty((len(starts), *x.shape[1:]), dtype=x.dtype)
                obs[key][filled : filled + len(x)] = x
            filled += len(part["actions"][offset::chunk_size])
            pos += len(part["actions"])
            spans.append(part["actions"])
        if filled != len(starts):
            raise ValueError("Incomplete training observations")
        actions = np.concatenate(spans)

    if actions.shape != (n, 7) or any(len(v) != len(starts) for v in obs.values()):
        raise ValueError("The action and observation clocks disagree")
    labels = np.zeros((len(starts), chunk_size, 7), dtype=actions.dtype)
    labels.reshape(-1, 7)[:n] = actions
    padding = np.arange(len(starts) * chunk_size).reshape(labels.shape[:2]) >= n
    result = {
        "language": [reader.language] * len(starts),
        "observation.state": np.ascontiguousarray(obs["proprio"]),
        "action": labels,
        "action_is_pad": padding,
    }
    for view, key in (("desk", "rgb"), ("wrist", "wrist_rgb")):
        if key in obs:
            result["observation.images." + view] = np.ascontiguousarray(
                obs[key].transpose(0, 3, 1, 2)
            )
    return result


class EpisodeDataset:
    """Map-style, one suite at a time. Open files in the worker that reads them."""

    def __init__(
        self,
        name,
        *,
        root=None,
        task_ids=None,
        demo_ids=None,
        chunk_size=20,
        wrist=True,
        render=False,
        trim_hold=False,
    ):
        _size(chunk_size)
        if name not in colors.list_suites(category="benchmark", series="all"):
            raise ValueError("Choose a benchmark with training demonstrations")
        if type(trim_hold) is not bool:
            raise ValueError("trim_hold must be a boolean")
        if trim_hold and name != "CUBES-COLORS":
            raise ValueError("trim_hold applies only to Cubes-Colors")
        self.trim_hold = trim_hold
        self.name = name
        self.root = Path(root).expanduser().resolve() if root is not None else None
        self._archive = False
        if name == "CUBES-COLORS":
            from colors.cube_data import demo_root, is_archive

            self.root = Path(demo_root(self.root)).resolve()
            self._archive = is_archive(self.root)
        self.chunk_size = chunk_size
        self.wrist = wrist
        self.render = render
        self.tasks = _ids(task_ids, len(_suite(name)), "task")
        self.demos = _ids(demo_ids, colors.describe(name).demos_per_task, "demo")
        self._verified = {}
        self._pid = os.getpid()

    def __len__(self):
        return len(self.tasks) * len(self.demos)

    def reference(self, index):
        """Return the source task and demonstration IDs outside the policy batch."""
        if isinstance(index, bool):
            raise TypeError("Use an integer episode index")
        index = integer_index(index)
        if not 0 <= index < len(self):
            raise IndexError("Demonstration index out of range")
        t, d = divmod(index, len(self.demos))
        return self.tasks[t], self.demos[d]

    @contextmanager
    def _open(self, suite, task_id, demo_id, path, check):
        if check or self.name != "colors_matched":
            with suite.open_demo(
                task_id, demo_id, root=self.root, verify=check
            ) as reader:
                yield reader
            return
        # The first open checked the digest and all 50 groups in this shard.
        # Subsequent opens still check the selected training reference.
        import h5py
        from colors.matched_data import MatchedReader

        task = suite.get_demo_task(task_id, demo_id)
        with h5py.File(path, "r") as file:
            group = file[suite.demo_groups(task_id)[demo_id]]
            if group.attrs["episode_id"] != task.episode_id:
                raise ValueError("Training reference changed")
            yield MatchedReader(group, task)

    def __getitem__(self, index):
        task_id, demo_id = self.reference(index)
        suite = _suite(self.name)
        if self._pid != os.getpid():
            self._pid = os.getpid()
            self._verified.clear()
        # A ZIP reader verifies its selected entry inside open_demo.
        path = stamp = None
        if not self._archive:
            path = Path(suite.get_task_demonstration(task_id, root=self.root)).resolve()
            info = path.stat()
            stamp = (
                info.st_dev,
                info.st_ino,
                info.st_size,
                info.st_mtime_ns,
                info.st_ctime_ns,
            )
        check = stamp is None or self._verified.get(path) != stamp
        with self._open(suite, task_id, demo_id, path, check) as reader:
            task = suite.get_demo_task(task_id, demo_id)
            if reader.language != task.language:
                raise ValueError("Recording and training instruction disagree")
            stop = None
            if self.trim_hold:
                from colors import sampling

                if not hasattr(sampling, "grasp_stop"):
                    raise ValueError("Install the current source tree to use trim_hold")
                stop = sampling.grasp_stop(reader)
            item = chunks(
                reader, self.chunk_size, wrist=self.wrist, render=self.render, stop=stop
            )
        if check and stamp is not None:
            self._verified[path] = stamp
        return item


def collate_chunks(items):
    """Combine variable-length demonstrations without extending any episode."""
    import torch

    result = {}
    for key in items[0]:
        if key == "language":
            result[key] = [text for item in items for text in item[key]]
        else:
            result[key] = torch.from_numpy(
                np.concatenate([item[key] for item in items])
            )
    return result


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument(
        "--suite",
        default="colors_matched",
        choices=colors.list_suites(category="benchmark", series="all"),
    )
    p.add_argument("--root", type=Path)
    p.add_argument("--task-id", type=int, default=0)
    p.add_argument("--demo-id", type=int, default=0)
    p.add_argument("--chunk-size", type=int, default=20)
    p.add_argument("--workers", type=int, default=0)
    p.add_argument("--wrist", action=BooleanOptionalAction, default=True)
    p.add_argument(
        "--trim-hold",
        action="store_true",
        help="Cubes-Colors only. Keep the grasp through one second of stable holding.",
    )
    p.add_argument(
        "--render",
        action="store_true",
        help="Reconstruct missing RGB using the sim extra",
    )
    args = p.parse_args()
    from torch.utils.data import DataLoader

    dataset = EpisodeDataset(
        args.suite,
        root=args.root,
        task_ids=[args.task_id],
        demo_ids=[args.demo_id],
        chunk_size=args.chunk_size,
        wrist=args.wrist,
        render=args.render,
        trim_hold=args.trim_hold,
    )
    loader = DataLoader(
        dataset, batch_size=1, collate_fn=collate_chunks, num_workers=args.workers
    )
    for batch in loader:
        print(batch["language"][0])
        for key, value in batch.items():
            if key != "language":
                print(key, tuple(value.shape), value.dtype)
        print("Valid actions", (~batch["action_is_pad"]).sum().item())


if __name__ == "__main__":
    main()
