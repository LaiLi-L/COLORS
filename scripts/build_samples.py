"""Create small, verified single-episode downloads for the project site."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

import colors
from scripts.build_recordings import SELECTION, DOCS, MATCHED, pack
from scripts.check_storage import check


def compare(source, copy):
    """Verify every dataset and attribute, including both terminal images."""
    import h5py
    import numpy as np

    def walk(a, b):
        if set(a.attrs) != set(b.attrs) or any(
            not np.array_equal(a.attrs[k], b.attrs[k]) for k in a.attrs
        ):
            raise ValueError("Changed metadata in " + a.name)
        if isinstance(a, h5py.Group):
            if set(a) != set(b):
                raise ValueError("Changed dataset list in " + a.name)
            for key in a:
                walk(a[key], b[key])
        else:
            if a.dtype != b.dtype or a.shape != b.shape:
                raise ValueError("Changed shape or dtype in " + a.name)
            if a.ndim == 0:
                np.testing.assert_array_equal(a[()], b[()])
            else:
                for i in range(0, a.shape[0], 50):
                    np.testing.assert_array_equal(a[i : i + 50], b[i : i + 50])

    walk(source, copy)


def episode(name, root):
    import h5py

    suite = colors.load(name, split="train")
    ref = colors.task_reference(name, 0, demo_id=0)
    source = Path(suite.get_task_demonstration(0, root=root))
    buf = BytesIO()
    with suite.open_demo(0, 0, root=root) as checked:
        if checked.language != suite.get_demo_task(0, 0).language:
            raise ValueError("Wrong source episode")
        n = len(checked)
    with h5py.File(source, "r") as h:
        original = h[suite.demo_groups(0)[0]]
        if original.attrs["episode_id"] != ref["episode_id"]:
            raise ValueError("Unexpected training ID")
        with h5py.File(buf, "w") as out:
            data = out.create_group("data")
            data.attrs.update(
                dict(
                    dataset="colors-single-episode-1",
                    suite=name,
                    source="scripted",
                    split="train",
                    hz=20,
                    observation_order="pre_action",
                    image_orientation="upright",
                    num_demos=1,
                    total=n,
                    source_file=source.name,
                )
            )
            h.copy(original, data, name="demo_0")
        with h5py.File(buf, "r") as out:
            compare(original, out["data/demo_0"])
    return buf.getvalue(), ref, n


def package(name, root, dest):
    data, ref, n = episode(name, root)
    title = colors.describe(name).title
    instructions = f"""# COLORS Benchmark · {title}

Training task 0, demonstration 0 · {n} actions at 20 Hz · desk and wrist RGB

Unzip this folder. Install the two dependencies and run the reader from a terminal.
解压后在此目录打开终端，安装依赖并运行读取示例。

    python -m pip install h5py numpy
    python read_demo.py

This sample contains one complete training episode from {title}.
The original arrays and episode attributes are preserved in /data/demo_0.
At index i, obs precedes actions[i]. The separate terminal group stores the final observation.
Import task.json into COLORS Studio to inspect the initial layout and instruction.

本示例取自 {title} 训练集第 0 题的第 0 条示教。完整保留原始数组和回合属性。
/data/demo_0 中 obs[i] 是动作 actions[i] 执行前的观测，terminal 为最终观测。
将 task.json 导入 COLORS Studio 可以查看对应的布局与英文指令。

[COLORS Benchmark](https://github.com/LaiLi-L/COLORS) · [Studio](https://laili-l.github.io/COLORS/downloads/COLORS-Studio-Web.html)

Data © 2026 LaiLi-L · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The reader uses the MIT license.
"""
    parts = {
        "demo.hdf5": data,
        "task.json": (json.dumps(ref, indent=2) + "\n").encode(),
        "README.md": instructions.encode(),
        "read_demo.py": (DOCS.parent / "examples/read_demo.py")
        .read_text(encoding="utf8")
        .encode(),
        **{
            key: (DOCS.parent / key).read_text(encoding="utf8").encode()
            for key in ("DATA-LICENSE.md", "LICENSE")
        },
    }
    return write_sample(parts, dest / (name + "-sample.zip"))


def write_sample(parts, path):
    """Write a checked, reproducible ZIP for one episode or a full training scene."""
    parts = dict(parts)
    parts["SHA256SUMS.txt"] = "".join(
        f"{sha256(raw).hexdigest()}  {k}\n" for k, raw in sorted(parts.items())
    ).encode()
    with TemporaryDirectory(dir=path.parent) as tmp:
        tmpfile = Path(tmp) / path.name
        with ZipFile(tmpfile, "w") as z:
            for key, raw in parts.items():
                item = ZipInfo(key, (2026, 1, 1, 0, 0, 0))
                item.create_system = 3
                item.external_attr = 0o100644 << 16
                z.writestr(item, raw)
        with ZipFile(tmpfile) as z:
            if any(z.read(key) != raw for key, raw in parts.items()):
                raise ValueError("Corrupt sample archive")
        tmpfile.replace(path)
    return pack(path)


def build(root, dest, *, matched_root=None):
    check(120_000_000, destination=dest)
    dest.mkdir(exist_ok=True, parents=True)
    result = {}
    for name in SELECTION:
        source = (matched_root or root) if name == MATCHED else root
        result[name] = package(name, source, dest)
        print(name, result[name]["bytes"], flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--matched-root", type=Path)
    parser.add_argument("--dest", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, default=DOCS / "samples.js")
    args = parser.parse_args()
    manifest = build(args.root, args.dest, matched_root=args.matched_root)
    args.manifest.write_text(
        "const SAMPLES = " + json.dumps(manifest, indent=2) + ";\n",
        encoding="utf8",
        newline="\n",
    )
