"""Color checks are specific to the wording and apply to every object."""

from types import SimpleNamespace

import pytest

from colors.training_design import CORE, CUBES, PAIRS, scenes

pytest.importorskip("h5py")

from scripts.check_classic_visibility import assess, validate
from scripts.audit_classic_archive import ready_shards
from colors.classic_data import groups, shard_name
from colors.station import digest


def photo_for(objects):
    return {
        o.name: dict(
            pixels=60,
            visible=0.98,
            lab=[
                50,
                0,
                0
                if sum(o.rgb) == min(sum(k.rgb) for k in objects if k.shape == o.shape)
                else 12,
            ],
        )
        for o in objects
    }


def test_hue_and_shade_use_different_lightness_tests():
    for name in (PAIRS, CORE):
        objects = scenes(name)[0].prompts()[0].objects
        photo = photo_for(objects)
        row = assess(name, objects, photo)
        assert len(row["distances"]) == 2
        if name == PAIRS:
            assert not row["issues"] and row["signed_lightness"] == []
        else:
            assert row["issues"] == ["shade_ambiguous"]
            for m in photo.values():
                if m["lab"][2]:
                    m["lab"][0] += 3
            assert not assess(name, objects, photo)["issues"]
            # Only the unrequested shape is wrong.
            other = next(
                o for o in objects if o.shape != scenes(name)[0].prompts()[0].cell[1]
            )
            for o in objects:
                if o.shape == other.shape and photo[o.name]["lab"][2]:
                    photo[o.name]["lab"][0] -= 6
            assert assess(name, objects, photo)["issues"] == ["shade_ambiguous"]


def test_cube_compares_all_three_and_checks_interior_pixels():
    objects = scenes(CUBES)[0].prompts()[0].objects
    photo = photo_for(objects)
    for i, m in enumerate(photo.values()):
        m["lab"] = [40, 15 * i, -5]
    assert sorted(assess(CUBES, objects, photo)["distances"]) == [15, 15, 30]
    photo[objects[2].name].update(visible=0.9, pixels=31, lab=[40, 17, -5])
    assert assess(CUBES, objects, photo)["issues"] == [
        "few_pixels",
        "near_hue",
        "occluded",
    ]
    photo[objects[0].name]["lab"][0] = float("nan")
    with pytest.raises(ValueError, match="object color"):
        assess(CUBES, objects, photo)


def test_shard_binds_visual_evidence_to_archived_states_and_pixels():
    name = "colors_order_language"
    group = groups(name, 0)
    manifest = dict(attempts=[0] * len(group), episodes=36, sha256="a" * 64)
    rows, starts = [], []
    for i, scene in enumerate(group):
        objects = scene.prompts()[0].objects
        photo = photo_for(objects)
        for j, m in enumerate(photo.values()):
            m["lab"] = [40, j * 15, 0]
        item = dict(scene=scene.key, state=str(i), desk="d" + str(i))
        starts.append(item)
        rows.append(
            dict(
                **item,
                photo=photo,
                peak=0,
                diff_channels=0,
                **assess(name, objects, photo),
            )
        )
    raw = dict(
        receipt=digest(manifest),
        sha256=manifest["sha256"],
        episodes=36,
        issues={},
        rows=rows,
    )
    assert len(validate(name, 0, raw, manifest, starts)) == len(group)
    starts.reverse()
    with pytest.raises(ValueError, match="disagree"):
        validate(name, 0, raw, manifest, starts)
    starts.reverse()
    rows[0]["visible"] = 1
    with pytest.raises(ValueError, match="disagree"):
        validate(name, 0, raw, manifest, starts)


def test_only_complete_receipts_are_admitted(tmp_path):
    args = SimpleNamespace(
        root=tmp_path / "storage",
        out=tmp_path / "audit",
        suite=CUBES,
        number=0,
        follow=False,
    )
    filename = shard_name(CUBES, 0)
    path = args.root / CUBES / filename
    path.parent.mkdir(parents=True)
    path.touch()
    with pytest.raises(ValueError, match="incomplete"):
        list(ready_shards(args))
    path.with_suffix(".json").touch()
    assert list(ready_shards(args)) == [
        (CUBES, 0, (args.out / CUBES / filename).with_suffix(".json"))
    ]
    (args.out / "pause").touch()
    assert list(ready_shards(args)) == []


def test_window_check_detects_dropped_starts_padding_and_gripper_time_shift():
    import numpy as np
    from scripts.check_classic_windows import check_batch

    controls = np.zeros((200, 7))
    controls[:, 0] = np.arange(200) / 200
    controls[:, -1] = -1
    controls[56:, -1] = 1
    q = np.zeros((201, 18))
    q[:, 7] = 0.04
    q[62:, 7] = 0.02
    ee = np.zeros((201, 6))
    ee[:, 0] = np.arange(201) / 200
    trace = dict(
        obs=dict(proprio=q[:-1], ee_states=ee[:-1], language="Lift"),
        terminal=dict(proprio=q[-1], ee_states=ee[-1]),
        actions=controls,
        time=np.arange(200) / 20,
    )
    end = 107
    ix = np.arange(0, end, 5)
    ids = ix[:, None] + np.arange(20)
    valid = ids < end
    actions = np.zeros((len(ix), 20, 7))
    actions[valid] = controls[ids[valid]]
    batch = dict(
        obs=dict(proprio=q[ix], ee_states=ee[ix], language="Lift"),
        mask=valid,
        time=ix / 20,
        actions=actions,
    )
    result = check_batch(batch, trace, end, hold=True)
    assert result["windows"] == 22
    assert result["closes"] == 1 and result["releases"] == 0
    assert result["min_gripper_motion_mm"] == pytest.approx(20)
    batch["time"][0] = 0.05
    with pytest.raises(ValueError, match="observations"):
        check_batch(batch, trace, end, hold=True)
    batch["time"][0] = 0
    actions[-1, -1, -1] = 1
    with pytest.raises(ValueError, match="padded"):
        check_batch(batch, trace, end, hold=True)
    actions[-1, -1, -1] = 0
    actions[10, 6, 6] = -1
    with pytest.raises(ValueError, match="shifted"):
        check_batch(batch, trace, end, hold=True)
