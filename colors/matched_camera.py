"""Reconstruct a station camera at an exact recorded MuJoCo control boundary."""

from contextlib import contextmanager
import numpy as np
import mujoco as mj

from .physics import StationArena, StationWorld
from .protocol import require
from .vision import resize
from .openpi import WRIST


class MatchedArena(StationArena):
    def _load_model(self):
        super()._load_model()
        size = self.model.root.find("size")
        for key in ("nconmax", "njmax"):
            size.attrib.pop(key, None)
        size.set("memory", "32M")


class MatchedWorld(StationWorld):
    arena_cls = MatchedArena

    def actions(self, name=None, relation=None, *, settled=None):
        from .matched import motion_profile
        from .station import destination

        yield from self.transfer(
            name or self.task.target,
            destination(relation or self.task.cell[2]),
            **motion_profile(self.task, settled=settled),
        )


def restore(w, state):
    """Restore the recorded state at a single control boundary for rendering."""
    q = 1 + w.m.nq
    require(
        state.shape == (q + w.m.nv,) and np.isfinite(state).all(),
        "Invalid simulator state",
    )
    w.d.time = state[0]
    w.d.qpos[:] = state[1:q]
    w.d.qvel[:] = state[q:]
    mj.mj_forward(w.m, w.d)


@contextmanager
def cameras(task):
    """An isolated renderer. The live policy environment is never mutated."""
    with MatchedWorld(task) as w:

        def read(state, wrist=True):
            restore(w, state)
            return [
                resize(w.render(cam))
                for cam in (("desk", WRIST) if wrist else ("desk",))
            ]

        yield read
