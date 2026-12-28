"""Check observation time, padding and source identity without a simulator."""

from contextlib import contextmanager
from types import SimpleNamespace

import colors

import pytest

np = pytest.importorskip("numpy")
from examples.action_chunks import EpisodeDataset, chunks  # noqa: E402


class Reader:
    """Each coordinate and color channel encodes the pre-action control step."""

    language = "Place the blue cube on the raised platform."

    def __init__(self, n):
        self.n = n
        self.calls = []
        self.controls = np.repeat(np.arange(n)[:, None], 7, axis=1).astype(np.float64)
        self.controls[:, -1] = np.where(np.arange(n) < 55, -1.0, 1.0)

    def __len__(self):
        return self.n

    def read(self, a, b, wrist=True):
        self.calls.append((a, b))
        times = np.arange(a, b)
        rgb = np.broadcast_to(times[:, None, None, None], (len(times), 3, 4, 3))
        obs = dict(
            rgb=rgb.astype("uint8"), proprio=np.repeat(times[:, None], 18, axis=1)
        )
        if wrist:
            obs["wrist_rgb"] = (rgb + 1).astype("uint8")
        return dict(
            obs=obs, actions=self.controls[a:b], terminal={"rgb": np.array([255])}
        )

    def windows(self, size, *, wrist):
        for a in range(0, len(self), size):
            yield self.read(a, min(a + size, len(self)), wrist)


class Sparse(Reader):
    dense = False

    def trajectory(self):
        return {"actions": self.controls}

    def decisions(self, *, wrist):
        sample = self.read(0, len(self), wrist)
        return {
            "actions": self.controls.reshape(-1, 20, 7),
            "obs": {key: value[::20] for key, value in sample["obs"].items()},
        }


@pytest.mark.parametrize(
    "cls, width, render",
    [
        (Reader, 32, False),
        (Reader, 61, False),
        (Reader, 130, False),
        (Reader, 200, False),
        (Reader, 1, False),
        (Sparse, 20, False),
        (Sparse, 60, False),
        (Sparse, 250, False),
        (Sparse, 32, True),
    ],
)
def test_actions_and_preceding_images(cls, width, render):
    reader = cls(200)
    row = chunks(reader, width, render=render)
    starts = np.arange(0, 200, width)
    pad = row["action_is_pad"]
    assert set(row) == {
        "observation.images.desk",
        "observation.images.wrist",
        "observation.state",
        "action",
        "action_is_pad",
        "language",
    }
    assert row["language"] == [reader.language] * len(starts)
    assert pad.dtype == bool and pad.shape == (len(starts), width)
    assert not pad[:-1].any() and not pad[:, 0].any()
    np.testing.assert_array_equal(pad.ravel(), np.arange(pad.size) >= 200)
    np.testing.assert_array_equal(row["action"][~pad], reader.controls)
    assert not row["action"][pad].any()
    assert row["action"].dtype == reader.controls.dtype
    np.testing.assert_array_equal(row["observation.state"][:, 0], starts)
    for view, delta in (("desk", 0), ("wrist", 1)):
        frames = row[f"observation.images.{view}"]
        assert frames.shape == (len(starts), 3, 3, 4) and frames.flags.c_contiguous
        np.testing.assert_array_equal(frames[:, 0, 0, 0], starts + delta)
    if render:
        assert reader.calls == [(t, t + 1) for t in starts]


def test_sparse_clock_requires_opt_in_and_can_read_one_view():
    reader = Sparse(200)
    with pytest.raises(ValueError, match="multiple of 20"):
        chunks(reader, 32)
    assert not reader.calls
    assert "observation.images.wrist" not in chunks(reader, 20, wrist=False)
    for size in (0, -1, True, 3.5):
        with pytest.raises(ValueError):
            chunks(reader, size)


def test_every_training_episode_is_indexed_once():
    counts = {}
    for name in colors.list_suites(category="benchmark", series="all"):
        dataset = EpisodeDataset(name)
        ids = {dataset.reference(i) for i in range(len(dataset))}
        assert len(ids) == len(dataset)
        counts[name] = len(ids)
        assert len(dataset) == colors.describe(name).demonstrations
    assert len(counts) == 6 and sum(counts.values()) == 7640
    assert counts["colors_matched"] == 6000


@pytest.mark.parametrize("width", [1, 20, 32, 40, 61, 200])
def test_prefix_keeps_grasp_and_masks_only_padding(width):
    reader = Reader(200)
    output = chunks(reader, width, wrist=False, stop=117)
    assert reader.calls == [(0, 50), (50, 100), (100, 117)]
    np.testing.assert_array_equal(
        output["observation.state"][:, 0], np.arange(0, 117, width)
    )
    pad = output["action_is_pad"]
    valid = output["action"][~pad]
    np.testing.assert_array_equal(valid, reader.controls[:117])
    assert not output["action"][pad].any()
    assert np.flatnonzero(valid[:, -1] > 0)[0] == 55


def test_prefix_cannot_change_other_suites_or_cut_at_an_invalid_tick():
    with pytest.raises(ValueError, match="Cubes-Colors"):
        EpisodeDataset("colors_matched", trim_hold=True)
    with pytest.raises(ValueError, match="boolean"):
        EpisodeDataset("CUBES-COLORS", trim_hold=1)
    with pytest.raises(ValueError, match="dense cameras"):
        chunks(Sparse(200), stop=110)
    for invalid in (0, 201, -1, False, 55.5):
        with pytest.raises(ValueError, match="stop"):
            chunks(Reader(200), stop=invalid)


def test_trim_hold_uses_the_one_second_sampling_rule(monkeypatch, tmp_path):
    from colors.sampling import grasp_stop

    reader = Reader(200)
    with pytest.raises(ValueError, match="Cubes-Colors"):
        grasp_stop(reader)
    reader.language = colors.load("CUBES-COLORS", split="train")[0].language
    pose = np.zeros((200, 6))
    pose[97:, 2] = 0.1
    proprio = np.zeros((200, 18))
    proprio[:, 7:9] = [0.02, -0.02]
    reader.trajectory = lambda: {
        "actions": reader.controls,
        "obs": {"proprio": proprio, "ee_states": pose},
    }
    assert grasp_stop(reader) == 117
    path = tmp_path / "one.hdf5"
    path.write_bytes(b"fixture")
    suite = SimpleNamespace(
        get_task_demonstration=lambda *a, **kw: path,
        get_demo_task=lambda *a, **kw: reader,
    )
    dataset = EpisodeDataset("CUBES-COLORS", task_ids=[0], demo_ids=[0], trim_hold=True)

    @contextmanager
    def opened(*args):
        yield reader

    monkeypatch.setattr("examples.action_chunks._suite", lambda name: suite)
    monkeypatch.setattr(dataset, "_open", opened)
    assert (~dataset[0]["action_is_pad"]).sum() == 117
    proprio[:, 7:9] = 0
    assert (~dataset[0]["action_is_pad"]).sum() == 200


def test_invalid_inputs_and_duplicate_references():
    with pytest.raises(ValueError):
        EpisodeDataset("colors_questions")
    for bad in ([4, 4], [-1], [False], [50], []):
        with pytest.raises(ValueError):
            EpisodeDataset("colors_matched", demo_ids=bad)
    dataset = EpisodeDataset("colors_matched", task_ids=[4, 44], demo_ids=[26, 27])
    assert [dataset.reference(i) for i in range(4)] == [
        (4, 26),
        (4, 27),
        (44, 26),
        (44, 27),
    ]
    for bad in (-1, 4):
        with pytest.raises(IndexError):
            dataset.reference(bad)
    with pytest.raises(TypeError):
        dataset.reference(True)


def test_verification_per_worker_and_file_change(monkeypatch, tmp_path):
    path = tmp_path / "sample.hdf5"
    path.write_bytes(b"fixture")
    checks = []
    dataset = EpisodeDataset("colors_length", task_ids=[4], demo_ids=[0])

    @contextmanager
    def opened(t, d, *, root, verify):
        checks.append(verify)
        yield Sparse(200)

    suite = SimpleNamespace(
        get_task_demonstration=lambda *a, **kw: path,
        open_demo=opened,
        get_demo_task=lambda *a: SimpleNamespace(language=Reader.language),
    )
    monkeypatch.setattr("examples.action_chunks._suite", lambda _: suite)
    dataset[0]
    dataset[0]
    path.write_bytes(b"larger fixture")
    dataset[0]
    dataset._pid = -1
    dataset[0]
    assert checks == [True, False, True, True]


def test_window_example_supports_recorded_and_rendered_camera_clocks(
    monkeypatch, capsys
):
    from examples.read_demos import main

    class Paired(Sparse):
        def decisions(self, *, wrist):
            batch = super().decisions(wrist=wrist)
            batch["terminal"] = {"rgb": np.zeros((3, 4, 3), dtype=np.uint8)}
            return batch

    reader = Paired(200)

    @contextmanager
    def opened(*args, **kwargs):
        yield reader

    def load(name, *, split):
        assert name == "colors_matched" and split == "train"
        return SimpleNamespace(
            name=name, open_demo=opened, get_demo_task=lambda *_: reader
        )

    monkeypatch.setattr(colors, "load", load)
    args = ["--suite", "colors_matched", "--demo-id", "1"]
    main(args)
    text = capsys.readouterr().out
    assert "actions (10, 20, 7)" in text and "200 control steps" in text
    assert "wrist_rgb" not in text
    with pytest.raises(SystemExit):
        main(args + ["--window", "32"])
    assert "--render" in capsys.readouterr().err
    main(args + ["--render", "--window", "32", "--wrist"])
    text = capsys.readouterr().out
    assert "actions (32, 7)" in text and "wrist_rgb" in text
    assert reader.calls[-1] == (192, 200)
