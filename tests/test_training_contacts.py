"""Substep contacts matter even when control-boundary states look clear."""

from types import SimpleNamespace

import pytest

from colors.cube_contacts import clean, watch

np = pytest.importorskip("numpy")


def fake_world(lite, events):
    names = (
        "gripper0_right_hand_collision",
        "table_collision",
        "tray",
        "platform",
        "wall_x-1",
        "wall_x1",
        "wall_y-1",
        "wall_y1",
        "obj0",
        "obj1",
        "obj2",
        "robot0_link5_collision",
        "marker",
    )
    contacts = SimpleNamespace()
    steps = []

    class Sim:
        def step1(self):
            entries = events.get(len(steps), [(0, 8, -0.001), (1, 9, 0.0)])
            contacts.geom = np.array(
                [(i, j) for i, j, _ in entries], dtype=int
            ).reshape(-1, 2)
            contacts.dist = np.array([d for _, _, d in entries])
            steps.append(len(steps))
            return len(steps)

        def step(self):
            return self.step1()

    return SimpleNamespace(
        m=SimpleNamespace(
            opt=SimpleNamespace(timestep=0.002),
            ngeom=len(names),
            geom=lambda j: SimpleNamespace(name=names[j]),
        ),
        d=SimpleNamespace(contact=contacts),
        task=SimpleNamespace(
            objects=[SimpleNamespace(name=x) for x in names[8:11]],
            target="obj0",
        ),
        env=SimpleNamespace(sim=Sim(), lite_physics=lite),
    )


@pytest.mark.parametrize("lite", (True, False))
def test_only_step_between_actions_has_robot_contact(lite):
    events = {
        8: [(7, 0, -0.0001)],
        9: [(8, 0, -0.0001)],
        20: [(0, 10, 0.0)],
        22: [(11, 2, 0.0)],
    }
    w = fake_world(lite, events)
    sim = w.env.sim
    name = "step1" if lite else "step"
    with watch(w, 1) as row:
        for i in range(25):
            assert getattr(sim, name)() == i + 1
    assert row["steps"] == 25 and row["touching"] == 3
    assert row["first"] == dict(
        step=8, pair=["wall_y1", "gripper0_right_hand_collision"]
    )
    assert not clean(row, 1) and name not in vars(sim)
    assert getattr(sim, name)() == 26 and row["steps"] == 25


def test_grasp_and_static_contacts_do_not_reject_a_valid_move():
    w = fake_world(True, {5: [], 24: [(0, 7, 0.001)]})
    with watch(w, 1) as row:
        for _ in range(25):
            w.env.sim.step1()
    assert clean(row, 1) and not clean(row, 2)
    assert not clean(dict(row, dt=0.001), 1)


def test_missing_substeps_or_geometry_are_detected_and_hook_is_removed():
    w = fake_world(True, {})
    with pytest.raises(ValueError, match="Incomplete collision"):
        with watch(w, 1):
            w.env.sim.step1()
    assert "step1" not in vars(w.env.sim)
    w.m.ngeom = 9
    with pytest.raises(ValueError, match="geometry"):
        with watch(w, 1):
            pass


def test_fingertip_cannot_touch_the_marker():
    w = fake_world(True, {9: [(12, 0, -0.0001)]})
    with watch(w, 1) as row:
        for _ in range(25):
            w.env.sim.step1()
    assert not clean(row, 1)
    assert row["first"]["step"] == 9 and "marker" in row["first"]["pair"]


@pytest.mark.parametrize("name", ("CUBES-COLORS", "colors_pairs", "colors_core"))
def test_single_target_rows_require_complete_contact_check(name):
    pytest.importorskip("h5py")
    from colors.training_design import scenes, CUBES, VERSION
    from scripts.pack_classic import accept_record

    scene = scenes(name)[0]
    base = dict(steps=5000, dt=0.002, touching=0, first=None)
    rows = [dict(task_id=i, demo_id=j, n=200, contacts=base) for i, j in scene.refs]
    record = dict(
        scene=scene.key,
        version=VERSION,
        slow=False,
        attempt=0,
        rows=rows,
        digest="a" * 64,
    )
    assert len(accept_record(record, scene)) == 64
    if name == CUBES:
        with pytest.raises(ValueError, match="layout"):
            accept_record(dict(record, attempt=1), scene)
    rows[0]["contacts"] = dict(base, touching=1)
    with pytest.raises(ValueError, match="contact"):
        accept_record(record, scene)
    del rows[0]["contacts"]
    with pytest.raises(ValueError, match="contact"):
        accept_record(record, scene)


def test_pose_scan_binds_all_controls_and_terminal_to_the_file():
    pytest.importorskip("h5py")
    from colors.station import digest
    from scripts.check_classic_fixtures import validate

    manifest = dict(sha256="b" * 64, steps=400, episodes=2)
    row = dict(
        receipt=digest(manifest),
        sha256=manifest["sha256"],
        samples=402,
        episodes=2,
        affected=[],
        max_error_m=4e-8,
    )
    validate(row, manifest)
    for change in (
        dict(samples=400),
        dict(sha256="c" * 64),
        dict(max_error_m=1e-6),
        dict(receipt="e" * 64),
        dict(episodes=3),
    ):
        with pytest.raises(ValueError, match="fixture"):
            validate(dict(row, **change), manifest)
