"""RGB-only policy path and private, co-registered photometry. No task labels in RGB."""

import cv2
import numpy as np


def resize(image):
    """480x320 -> 224x149 area resize, centered in a 224 square."""
    if image.shape[:2] != (320, 480):
        raise ValueError("Unexpected native resolution")
    resized = cv2.resize(image, (224, 149), interpolation=cv2.INTER_AREA)
    out = np.zeros((224, 224, *image.shape[2:]), dtype=image.dtype)
    out[37:186] = resized
    return out


def observation(env):
    return dict(
        rgb=resize(env.render()), proprio=env.proprio(), language=env.task.language
    )


def masks(env, *, outlines=False):
    """Segmentation and isolated object area at the exact same physics tick."""
    import mujoco as mj

    if env.renderer is None:
        env.render()
    render = env.renderer
    option = mj.MjvOption()
    option.geomgroup[:] = 0
    option.sitegroup[:] = 0

    def seg(group):
        option.geomgroup[group] = 1
        render.update_scene(env.d, camera="desk", scene_option=option)
        result = render.render()
        option.geomgroup[group] = 0
        return np.where(
            result[:, :, 1] == int(mj.mjtObj.mjOBJ_GEOM), result[:, :, 0], -1
        )

    render.enable_segmentation_rendering()
    output = {}
    try:
        full = seg(1)
        for o in env.task.objects:
            geom = env.m.geom(o.name + "_vis")
            old = geom.group.copy()
            try:
                geom.group[:] = 5
                alone = seg(5) == geom.id
            finally:
                geom.group[:] = old
            seen = full == geom.id
            inner = resize(seen.astype(np.float32)) > 0.995
            inner = cv2.erode(inner.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(
                bool
            )
            output[o.name] = dict(
                mask=inner,
                native_pixels=int(seen.sum()),
                pixels=int(inner.sum()),
                visible=float(seen.sum() / max(1, alone.sum())),
            )
            if outlines:
                output[o.name]["outline"] = resize(seen.astype(np.float32)) >= 0.5
    finally:
        render.disable_segmentation_rendering()
    return output


def lab(rgb):
    """sRGB/D65 CIELAB via the OpenCV float conversion. No uint8 Lab rescaling."""
    return cv2.cvtColor(rgb.astype(np.float32) / 255.0, cv2.COLOR_RGB2Lab)


def stats(rgb, mask_info):
    lab_image = lab(rgb)
    result = {}
    for name, m in mask_info.items():
        pixels = lab_image[m["mask"]]
        result[name] = {k: v for k, v in m.items() if k not in ("mask", "outline")}
        result[name]["lab"] = (
            np.median(pixels, axis=0).tolist() if len(pixels) else None
        )
    return result


def compare(measures, task):
    a, b = [measures[n] for n in (task.target, task.distractor)]
    issues = []
    if min(x["pixels"] for x in measures.values()) < 32:
        issues.append("few_pixels")
    if min(x["visible"] for x in measures.values()) < 0.92:
        issues.append("occluded")
    if a["lab"] is None or b["lab"] is None:
        return dict(delta_e76=None, delta_l=None, issues=issues + ["invisible"])
    d = np.array(b["lab"]) - np.array(a["lab"])
    cue = getattr(task, "cue", "darker")
    if cue != "hue" and d[0] * (-1 if cue == "lighter" else 1) < 1.5:
        issues.append("shade_ambiguous")
    if np.linalg.norm(d) < 3:
        issues.append("below_floor")
    return dict(delta_e76=float(np.linalg.norm(d)), delta_l=float(d[0]), issues=issues)
