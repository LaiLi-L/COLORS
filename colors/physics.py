"""Core v0.2, real parallel-finger Posedelta control via robosuite."""

from xml.etree import ElementTree as ET
import mujoco as mj
import numpy as np
from robosuite.environments.manipulation.lift import Lift
from .world import Arena, World, world, numbers
from .station import (
    MARKER,
    PAD,
    BIN,
    INNER,
    PAD_HALF,
    PAD_TOP,
    FLOOR,
    RIM,
    WALL,
    HALF,
    HORIZON,
    destination,
)
from .expert import move


def add_station(root, *, marker=MARKER, platform=PAD, tray=BIN):
    def box(name, xy, z, half, rgb):
        x, y = xy
        hx, hy, hz = half
        ET.SubElement(
            root,
            "geom",
            name=name,
            type="box",
            pos=numbers(world(x, y, z)),
            size=numbers((hy, hx, hz)),
            group="1",
            rgba=rgb + " 1",
            solref=".008 1",
        )

    if marker is not None:
        box("marker", marker, 0.006, (0.023, 0.023, 0.006), ".38 .41 .45")
    box(
        "platform",
        platform,
        PAD_TOP / 2,
        (PAD_HALF, PAD_HALF, PAD_TOP / 2),
        ".44 .46 .51",
    )
    ix, iy = INNER
    box("tray", tray, FLOOR / 2, (ix + WALL, iy + WALL, FLOOR / 2), ".61 .63 .66")
    for sign in (-1, 1):
        x, y = tray
        box(
            f"wall_x{sign}",
            (x + sign * (ix + WALL / 2), y),
            RIM / 2,
            (WALL / 2, iy + WALL, RIM / 2),
            ".35 .39 .43",
        )
        box(
            f"wall_y{sign}",
            (x, y + sign * (iy + WALL / 2)),
            RIM / 2,
            (ix, WALL / 2, RIM / 2),
            ".35 .39 .43",
        )


def add_objects(root, asset, objects):
    from .cubes import Cube
    from .program import BoxFoil

    for name, vertices in {
        "cylinder": [
            (0.02 * np.cos(t), 0.02 * np.sin(t), z)
            for z in (-0.02, 0.02)
            for t in np.arange(24) * np.pi / 12
        ],
        "triangular_prism": [
            (x, y, z)
            for y in (-0.020, 0.020)
            for x, z in ((-0.028, -0.022), (0.028, -0.022), (0, 0.022))
        ],
    }.items():
        ET.SubElement(asset, "mesh", name=name, vertex=numbers(np.ravel(vertices)))
    for o in objects:
        hx, hy, hz = HALF[o.shape]
        if isinstance(o, Cube):
            hx = hy = hz = o.size / 2
        if isinstance(o, BoxFoil):
            hy = hx * o.aspect
        b = ET.SubElement(
            root, "body", name=o.name, pos=numbers(world(*o.xy, hz + 0.0006))
        )
        ET.SubElement(b, "freejoint", name=o.name + "_joint")
        shape = {"cube": "box", "cuboid": "box", "sphere": "sphere"}.get(
            o.shape, "mesh"
        )
        kwargs = (
            {"size": numbers((hy, hx, hz))}
            if shape == "box"
            else {"size": str(hx)}
            if shape == "sphere"
            else {"mesh": o.shape}
        )
        # Separate collision and visual groups so the compiler derives inertia from collision geometry.
        ET.SubElement(
            b,
            "geom",
            name=o.name,
            type=shape,
            group="0",
            mass=".055",
            friction="1.15 .002 .0005",
            condim="6" if shape == "sphere" else "4",
            solref=".007 1",
            solimp=".95 .99 .001",
            **kwargs,
        )
        ET.SubElement(
            b,
            "geom",
            name=o.name + "_vis",
            type=shape,
            group="1",
            contype="0",
            conaffinity="0",
            mass="0",
            rgba=numbers((*o.rgb, 1)),
            **kwargs,
        )


class StationArena(Arena):
    add_fixtures = staticmethod(add_station)

    def _load_model(self):
        Lift._load_model(self)
        self.model.mujoco_objects = []
        root = self.model.worldbody
        root.remove(root.find("body[@name='cube_main']"))
        ET.SubElement(
            root,
            "camera",
            name="desk",
            pos=".59 0 1.51",
            xyaxes="0 1 0 -.77 0 .64",
            fovy="36",
        )
        self.add_fixtures(root)
        add_objects(root, self.model.asset, self.task_spec.objects)


def _cube_orientation(task, name):
    """Choose a vertical grasp for the wider workspace in the editor."""
    from .cubes import BOX, CubeTask

    if isinstance(task, CubeTask) and task.group == "diagnostic":
        cube = task.item(name)
        x, y = cube.xy
        # Reserve 80 mm along the open Panda jaws and 25 mm across them.
        near_lip = (
            abs(x - BOX[0]) <= INNER[0] + WALL + 0.025
            and y - BOX[1] < INNER[1] + WALL + 0.080
        )
        # Use the far face, since the open fingers must clear the whole
        # cube while the wrist settles during the vertical approach.
        if near_lip or y + cube.size / 2 >= 0.090:
            return np.array([[0.0, 1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, -1.0]])
    return None


class StationWorld(World):
    arena_cls = StationArena

    def reset(self):
        self.m.opt.enableflags |= int(mj.mjtEnableBit.mjENBL_MULTICCD)
        super().reset()
        self.env.sim.forward()
        return self.proprio()

    def step(self, action):
        super().step(action)
        self.env.sim.forward()
        return self.proprio()

    def state(self):
        s = super().state()
        s["supports"] = []
        # MuJoCo contact normal points from geom 1 toward geom 2.
        for i, c in enumerate(self.d.contact):
            if c.dist > 0 or abs(c.frame[2]) < 0.75:
                continue
            force = np.zeros(6)
            mj.mj_contactForce(self.m, self.d, i, force)
            if force[0] < 0.01:
                continue
            a, b = (self.m.geom(g).name for g in c.geom)
            pair = [a, b] if c.frame[2] > 0 else [b, a]
            if pair not in s["supports"]:
                s["supports"].append(pair)
        s["speed"] = {
            o.name: [float(np.linalg.norm(v[:3])), float(np.linalg.norm(v[3:]))]
            for o in self.task.objects
            for v in [self.d.joint(o.name + "_joint").qvel]
        }
        return s

    def actions(self, name=None, relation=None):
        name = name or self.task.target
        yield from self.transfer(name, destination(relation or self.task.cell[2]))

    def transfer(self, name, goal, *, timing=None, clearance=0.142):
        from .cubes import Cube

        item = self.task.item(name)
        shape = item.shape
        src = self.d.body(name).xpos.copy()
        x, y, z = goal
        dz = {"sphere": -0.002, "triangular_prism": -0.003}.get(shape, 0)
        src[2] += dz
        half_height = item.size / 2 if isinstance(item, Cube) else HALF[shape][2]
        dst = world(x, y, z + half_height + 0.003 + dz)
        high = np.array([0.0, 0.0, clearance])
        schedule = [
            (src + high, -1, 27),
            (src, -1, 28),
            (src, 1, 13),
            (src + high, 1, 26),
            (dst + high, 1, 36),
            (dst, 1, 28),
            (dst, -1, 14),
            (dst + high, -1, 28),
        ]
        if timing is not None:
            schedule = [
                (p, g, n) for (p, g, _), n in zip(schedule, timing, strict=True)
            ]
        if sum(n for _, _, n in schedule) != HORIZON:
            raise RuntimeError("bad expert duration")
        orientation = _cube_orientation(self.task, name)
        for point, grip, n in schedule:
            yield from move(self.env, point, grip, n, orientation=orientation)


class PadArena(StationArena):
    @staticmethod
    def add_fixtures(root):
        from .sequence import PADS, PAD_HALF

        for role, (x, y, h) in PADS.items():
            ET.SubElement(
                root,
                "geom",
                name="pad" + role,
                type="box",
                pos=numbers(world(x, y, h / 2)),
                size=numbers((PAD_HALF, PAD_HALF, h / 2)),
                group="1",
                rgba=".43 .47 .51 1",
                solref=".008 1",
            )


class SequenceWorld(StationWorld):
    arena_cls = PadArena

    def actions(self, order=None):
        from .sequence import PADS, parity

        order = order or self.task.order
        parity(order)
        for role in order:
            yield from self.transfer(dict(self.task.bindings)[role], PADS[role])


class TwinsWorld(StationWorld):
    def actions(self):
        yield from self.transfer(self.task.target, destination(self.task.cell[2]))
        x, y, z = self.state()["objects"][self.task.target]
        yield from self.transfer(self.task.top, (x, y, z + 0.02))


class CollectionArena(StationArena):
    @staticmethod
    def add_fixtures(root):
        from .program import DROP_XY, DROP_HALF

        ET.SubElement(
            root,
            "geom",
            name="collection",
            type="box",
            pos=numbers(world(*DROP_XY, 0.0001)),
            size=numbers((DROP_HALF, DROP_HALF, 0.0001)),
            rgba=".33 .38 .42 1",
            group="1",
            contype="0",
            conaffinity="0",
            mass="0",
        )


class CubesArena(StationArena):
    @staticmethod
    def add_fixtures(root):
        from .cubes import BOX, PLATFORM

        add_station(root, marker=None, platform=PLATFORM, tray=BOX)

    def _reset_internal(self):
        super()._reset_internal()
        for obj in self.task_spec.objects:
            xyz = world(*obj.xy, obj.size / 2 + 0.0006)
            self.sim.data.set_joint_qpos(
                obj.name + "_joint", np.r_[xyz, 1.0, 0.0, 0.0, 0.0]
            )


class ProgramWorld(StationWorld):
    def __init__(self, task):
        self.arena_cls = {
            "station": StationArena,
            "pads": PadArena,
            "collector": CollectionArena,
            "cubes": CubesArena,
        }[task.arena]
        super().__init__(task)

    def hold(self, name):
        src = self.d.body(name).xpos.copy()
        orientation = _cube_orientation(self.task, name)
        shape = self.task.item(name).shape
        src[2] += {"sphere": -0.002, "triangular_prism": -0.003}.get(shape, 0)
        high = src + np.array([0.0, 0.0, 0.142])
        for p, g, n in (
            (high, -1, 27),
            (src, -1, 28),
            (src, 1, 13),
            (high, 1, HORIZON - 68),
        ):
            yield from move(self.env, p, g, n, orientation=orientation)

    def actions(self):
        from .cubes import DESTINATIONS
        from .program import DROP_XY
        from .sequence import PADS

        for name, rel, anchor in self.task.steps:
            if rel == "hold":
                yield from self.hold(name)
                continue
            if self.task.arena == "cubes":
                dst = DESTINATIONS[rel]
            elif rel == "collect":
                dst = (*DROP_XY, 0.0)
            elif anchor.startswith("pad"):
                dst = PADS[anchor[-1]]
            elif anchor.startswith("obj"):
                x, y, z = self.state()["objects"][anchor]
                dst = (x, y, z + HALF[self.task.item(anchor).shape][2])
            else:
                dst = destination(rel)
            yield from self.transfer(name, dst)
