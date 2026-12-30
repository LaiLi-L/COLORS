"""Observe robot contacts inside each physics step of a single-target demonstration."""

from contextlib import contextmanager

from .protocol import require
from .station import HZ


@contextmanager
def watch(world, controls):
    """Record unwanted contacts without changing geometry, controls or the solver."""
    import numpy as np

    env, sim = world.env, world.env.sim
    dt = float(world.m.opt.timestep)
    repeat = round(1 / HZ / dt)
    require(
        repeat > 0 and abs(repeat * dt * HZ - 1) < 1e-9, "Unexpected simulation clock"
    )
    names = [world.m.geom(i).name for i in range(world.m.ngeom)]
    fixtures = {
        "table_collision",
        "tray",
        "platform",
        "wall_x-1",
        "wall_x1",
        "wall_y-1",
        "wall_y1",
    }
    if "marker" in names:
        fixtures.add("marker")
    objects = {o.name for o in world.task.objects}
    require(
        fixtures | objects <= set(names)
        and world.task.target in objects
        and "gripper0_right_hand_collision" in names,
        "Unknown single-target collision geometry",
    )
    robot = [i for i, name in enumerate(names) if name.startswith(("robot", "gripper"))]
    forbidden = fixtures | (objects - {world.task.target})
    avoid = [i for i, name in enumerate(names) if name in forbidden]
    pairs = np.zeros((len(names), len(names)), dtype=bool)
    pairs[np.ix_(robot, avoid)] = True
    pairs[np.ix_(avoid, robot)] = True
    result = dict(steps=0, dt=dt, touching=0, first=None)
    # robosuite's split step computes contacts in step1. A regular step does
    # the same collision pass internally. No extra calls to forward or step.
    method = "step1" if env.lite_physics else "step"
    previous = getattr(sim, method)
    local = method in vars(sim)

    def checked(*args, **kwargs):
        value = previous(*args, **kwargs)
        contacts = world.d.contact
        ids = contacts.geom
        bad = pairs[ids[:, 0], ids[:, 1]] & (contacts.dist <= 0)
        if bad.any():
            if result["first"] is None:
                i = np.flatnonzero(bad)[0]
                result["first"] = dict(
                    step=result["steps"],
                    pair=[names[k] for k in ids[i]],
                )
            result["touching"] += 1
        result["steps"] += 1
        return value

    setattr(sim, method, checked)
    try:
        yield result
        require(
            result["steps"] == controls * repeat, "Incomplete collision observation"
        )
    finally:
        if local:
            setattr(sim, method, previous)
        else:
            delattr(sim, method)


def clean(record, controls):
    """A complete contact record for the pinned 500 Hz station."""
    return (
        record["dt"] == 0.002
        and record["steps"] == controls * 25
        and record["touching"] == 0
        and record["first"] is None
    )
