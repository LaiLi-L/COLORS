import numpy as np
from scipy.spatial.transform import Rotation


def move(env, goal, grip, count, *, orientation=None):
    robot = env.robots[0]
    site = robot.eef_site_id["right"]
    target = np.diag([1.0, -1.0, -1.0]) if orientation is None else orientation
    for _ in range(count):
        data = env.sim.data
        xyz = data.site_xpos[site]
        mat = data.site_xmat[site].reshape(3, 3)
        rot = Rotation.from_matrix(target @ mat.T).as_rotvec()
        action = np.clip(np.r_[(goal - xyz) * 20, rot * 2, grip], -1, 1)
        yield action


def plan(src, dst):
    high = np.array([0.0, 0.0, 0.15])
    for point, grip, n in [
        (src + high, -1, 25),
        (src, -1, 25),
        (src, 1, 14),
        (src + high, 1, 25),
        (dst + high, 1, 30),
        (dst, 1, 26),
        (dst, -1, 14),
        (dst + high, -1, 24),
    ]:
        yield point, grip, n
