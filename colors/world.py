"""robosuite OSC and Panda. Only reset may write initial object poses."""

from xml.etree import ElementTree as ET
import numpy as np
import mujoco as mj
from robosuite.environments.manipulation.lift import Lift
from robosuite.environments.manipulation.manipulation_env import ManipulationEnv
from .benchmark import SIDES
from .expert import move, plan


def world(x, y, z):
    return np.array([-y, x, 0.8 + z])


def numbers(values):
    return " ".join(map(str, values))


class Arena(Lift):
    def __init__(self, task, **kwargs):
        self.task_spec = task
        super().__init__(**kwargs)

    def _load_table(self):
        """Start from the same Panda table and reserve one 32 MiB MuJoCo arena."""
        super()._load_model()
        size = self.model.root.find("size")
        if size is None:
            size = ET.SubElement(self.model.root, "size")
        # robosuite's legacy limits can reserve over 1 GiB per mjData.
        # MuJoCo sizes its contact and solver workspace from memory instead.
        for key in ("nconmax", "njmax", "nstack"):
            size.attrib.pop(key, None)
        size.set("memory", "32M")
        self.model.mujoco_objects = []
        root = self.model.worldbody
        root.remove(root.find("body[@name='cube_main']"))
        return root

    def _load_model(self):
        root = self._load_table()
        ET.SubElement(
            root,
            "camera",
            name="desk",
            pos=".58 0 1.44",
            xyaxes="0 1 0 -.73 0 .68",
            fovy="34",
        )
        vertices = [
            (0.02 * np.cos(t), 0.02 * np.sin(t), z)
            for z in (-0.02, 0.02)
            for t in np.arange(24) * np.pi / 12
        ]
        ET.SubElement(
            self.model.asset, "mesh", name="round", vertex=numbers(np.ravel(vertices))
        )
        for obj in self.task_spec.objects:
            b = ET.SubElement(
                root, "body", name=obj.name, pos=numbers(world(*obj.xy, 0.021))
            )
            ET.SubElement(
                b,
                "inertial",
                pos="0 0 0",
                mass=".055",
                diaginertia=".00001467 .00001467 .00001467"
                if obj.shape == "cube"
                else ".00001283 .00001283 .000011",
            )
            ET.SubElement(b, "freejoint", name=obj.name + "_joint")
            box = obj.shape == "cube"
            geom = ET.SubElement(
                b,
                "geom",
                name=obj.name,
                type="box" if box else "mesh",
                size=".02 .02 .02" if box else ".02 .02",
                group="1",
                rgba=numbers((*obj.rgb, 1)),
                mass=".055",
                friction="1.2 .005 .0001",
            )
            if not box:
                geom.set("mesh", "round")
        for name, x in (
            [("reference", 0)] if len(self.task_spec.steps) == 1 else SIDES.items()
        ):
            ET.SubElement(
                root,
                "geom",
                name=name,
                type="box",
                pos=numbers(world(x, 0.115, 0.014)),
                size=".042 .042 .014",
                group="1",
                rgba=".48 .51 .56 1",
            )

    def _setup_references(self):
        ManipulationEnv._setup_references(self)

    def _reset_internal(self):
        ManipulationEnv._reset_internal(self)

    def reward(self, action=None):
        return 0.0


class World:
    arena_cls = Arena

    def __init__(self, task):
        self.task = task
        e = self.arena_cls(
            task,
            robots="Panda",
            has_renderer=False,
            has_offscreen_renderer=False,
            use_camera_obs=False,
            use_object_obs=False,
            hard_reset=False,
            initialization_noise=None,
            ignore_done=True,
            control_freq=20,
        )
        self.env = e
        self.m, self.d = e.sim.model._model, e.sim.data._data
        self.renderer = None
        self.reset()

    def reset(self):
        self.env.reset()
        for _ in range(8):
            self.env.step([0.0] * 6 + [-1.0])
        return self._finish_control()

    def _finish_control(self):
        # A dropped contact or constraint invalidates the trajectory.
        counts = self.d.warning.number
        if (
            counts[mj.mjtWarning.mjWARN_CONTACTFULL]
            or counts[mj.mjtWarning.mjWARN_CNSTRFULL]
        ):
            raise RuntimeError("MuJoCo contact or constraint workspace exhausted")
        return self.proprio()

    def proprio(self):
        return np.r_[self.d.qpos[:9], self.d.qvel[:9]]

    def step(self, action):
        if (
            np.shape(action) != (7,)
            or not np.isfinite(action).all()
            or np.max(np.abs(action)) > 1
        ):
            raise ValueError("Expected finite normalized OSC_POSE + grip")
        self.env.step(action)
        return self._finish_control()

    def render(self, camera="desk"):
        if self.renderer is None:
            self.renderer = mj.Renderer(self.m, height=320, width=480)
        opt = mj.MjvOption()
        opt.geomgroup[0] = 0
        opt.sitegroup[:] = 0
        self.renderer.update_scene(self.d, camera=camera, scene_option=opt)
        return self.renderer.render()

    def state(self):
        contacts = []
        for c in self.d.contact:
            if c.dist <= 0:
                contacts.append([self.m.geom(j).name for j in c.geom])

        def xyz(p):
            return [float(p[1]), float(-p[0]), float(p[2] - 0.8)]

        return dict(
            t=self.d.time,
            contacts=sorted(set(map(tuple, contacts))),
            ee=xyz(self.d.site("gripper0_right_grip_site").xpos),
            objects={o.name: xyz(self.d.body(o.name).xpos) for o in self.task.objects},
            quat={
                o.name: self.d.body(o.name).xquat.tolist() for o in self.task.objects
            },
            width=float(self.d.qpos[7] - self.d.qpos[8]),
        )

    def actions(self, fixed=False):
        steps = sorted(self.task.steps) if fixed else self.task.steps
        for name, rel, anchor in steps:
            src = self.d.body(name).xpos.copy()
            dst = world(
                SIDES[anchor if rel == "on" else rel],
                0.115,
                0.053 if rel == "on" else 0.025,
            )
            for point, grip, n in plan(src, dst):
                yield from move(self.env, point, grip, n)

    def close(self):
        if self.renderer is not None:
            # In MuJoCo 3.2.3 closing a non-current renderer can delete the
            # active sibling's GL buffers. Close with this renderer current.
            context = getattr(self.renderer, "_gl_context", None)
            if context is not None:
                context.make_current()
            self.renderer.close()
            self.renderer = None
        self.env.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
