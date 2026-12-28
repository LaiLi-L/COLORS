"""Check control windows, compressed camera blocks and the unpaired terminal state."""

import pytest

from colors.demo_reader import DemoReader, IMAGE, VIEWS
from colors.station import HZ

np = pytest.importorskip("numpy")
h5py = pytest.importorskip("h5py")


def sample(group, n, *, cameras=True):
    group.attrs["language"] = "Move the red cube."
    ticks = np.arange(n + 1)
    group["time"] = ticks[:-1] / HZ
    group["actions"] = np.repeat((ticks[:-1] / n)[:, None], 7, axis=1)
    obs = group.create_group("obs")
    terminal = group.create_group("terminal")
    for key, width in (("proprio", 18), ("ee_states", 6)):
        values = ticks[:, None] + np.arange(width)
        obs[key] = values[:-1].astype(float)
        terminal[key] = values[-1].astype(float)
    if cameras:
        for view, key in enumerate(VIEWS):
            # A distinct RGB marker at every tick, including terminal.
            marker = np.stack((ticks % 256, ticks // 256, ticks * 0 + view), axis=1)
            camera = obs.create_dataset(
                key, (n, *IMAGE), chunks=(50, 16, 16, 3), dtype="u1"
            )
            camera[:, 0, 0, :] = marker[:-1]
            last = terminal.create_dataset(key, IMAGE, dtype="u1")
            last[0, 0, :] = marker[-1]
    return DemoReader(group, n)


@pytest.mark.parametrize("length", [200, 400, 800])
def test_decisions_keep_pre_action_frames_across_tile_boundaries(tmp_path, length):
    with h5py.File(tmp_path / "demo.h5", "w") as f:
        episode = sample(f, length)
        assert episode.dense and episode.camera_steps == tuple(range(length + 1))
        full = episode.trajectory()
        chunks = episode.decisions(wrist=True)
        starts = np.arange(0, length, HZ)
        np.testing.assert_array_equal(chunks["time"], starts / HZ)
        np.testing.assert_array_equal(
            chunks["actions"], full["actions"].reshape(-1, HZ, 7)
        )
        assert chunks["obs"]["language"] == episode.language
        for key in ("proprio", "ee_states"):
            np.testing.assert_array_equal(chunks["obs"][key], full["obs"][key][starts])
            np.testing.assert_array_equal(
                chunks["terminal"][key], full["terminal"][key]
            )
        for view, key in enumerate(("rgb", "wrist_rgb")):
            assert chunks["obs"][key].shape == (len(starts), *IMAGE)
            codes = chunks["obs"][key][:, 0, 0, :].astype(int)
            np.testing.assert_array_equal(codes[:, 0] + 256 * codes[:, 1], starts)
            assert (codes[:, 2] == view).all()
            assert chunks["terminal"][key][0, 0].tolist() == [
                length % 256,
                length // 256,
                view,
            ]
        assert "wrist_rgb" not in episode.decisions()["obs"]
        assert "terminal" not in episode.trajectory(0, 50)
        part = episode.trajectory(length - 1)
        assert len(part["time"]) == 1 and part["terminal"]["proprio"][0] == length
        assert part["time"][0] == (length - 1) / HZ
    for method in (episode.trajectory, episode.decisions):
        with pytest.raises(ValueError, match="closed"):
            method()


def test_camera_free_reads_do_not_access_rgb_and_validate_robot_state(tmp_path):
    with h5py.File(tmp_path / "robot.h5", "w") as f:
        episode = sample(f, 200, cameras=False)
        row = episode.trajectory()
        assert set(row["obs"]) == {"language", "proprio", "ee_states"}
        assert set(row["terminal"]) == {"proprio", "ee_states"}
        assert row["time"][0] == 0
        row["actions"][0, 0] = 99
        assert episode.trajectory(0, 1)["actions"][0, 0] == 0
        for pair in ((0, 0), (True, 10), (-1, 20), (1, 21.0), (0, 201)):
            with pytest.raises(ValueError):
                episode.trajectory(*pair)
        f["terminal/proprio"][0] = np.nan
        assert len(episode.trajectory(10, 20)["actions"]) == 10
        with pytest.raises(ValueError, match="proprioception"):
            episode.trajectory()
        f["terminal/proprio"][0] = 200
        del f["obs/ee_states"]
        f["obs/ee_states"] = np.zeros((200, 7))
        with pytest.raises(ValueError, match="proprioception"):
            episode.trajectory(5, 10)


def test_decisions_never_discard_a_partial_second(tmp_path):
    with h5py.File(tmp_path / "partial.h5", "w") as f:
        episode = sample(f, 201, cameras=False)
        assert len(episode.trajectory()["actions"]) == 201
        with pytest.raises(ValueError, match="whole seconds"):
            episode.decisions()


def test_example_modes(tmp_path, monkeypatch, capsys):
    from contextlib import nullcontext
    from types import SimpleNamespace
    import colors
    from examples.read_demos import main

    with h5py.File(tmp_path / "demonstration.h5", "w") as f:
        episode = sample(f, 200)
        suite = SimpleNamespace(
            name="colors_pairs",
            get_demo_task=lambda *_: episode,
            open_demo=lambda *a, **kw: nullcontext(episode),
        )
        monkeypatch.setattr(colors, "load", lambda *a, **kw: suite)
        main(["--controls-only"])
        text = capsys.readouterr().out
        assert "First close command at step 1 (0.05 s)" in text
        assert "actions (200, 7)" in text and "rgb" not in text
        main(["--decisions", "--wrist"])
        text = capsys.readouterr().out
        assert "wrist_rgb (10, 224, 224, 3)" in text
        assert "actions (10, 20, 7)" in text
        for args in (
            ["--decisions", "--window", "32"],
            ["--decisions", "--render"],
            ["--controls-only", "--wrist"],
            ["--controls-only", "--decisions"],
        ):
            with pytest.raises(SystemExit):
                main(args)
