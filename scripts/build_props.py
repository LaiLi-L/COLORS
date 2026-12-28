"""Regenerate the embedded physical prop library with cadquery-ocp-novtk 8.0.1.2.0."""

from base64 import b64encode
from collections import Counter
from math import pi, sin, cos, sqrt, isclose
from pathlib import Path
import re
from struct import pack, unpack_from, iter_unpack
from tempfile import TemporaryDirectory

from colors import station
from colors.catalog import list_suites
from colors.props import RESOURCE, color8, inventory, mm, model_specs
from colors.protocol import require
from colors.station import canonical


def volume(model, size):
    x, y, z = size
    if model == "cylinder":
        return 12 * (x / 2) ** 2 * sin(pi / 12) * z
    if model == "sphere":
        return 4 * pi * (x / 2) ** 3 / 3
    if model == "triangular_prism":
        return x * y * z / 2
    if model == "tray":
        ix, iy = station.INNER
        return x * y * z - mm(2 * ix) * mm(2 * iy) * (z - mm(station.FLOOR))
    return x * y * z


def make_shape(model, size):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace
    from OCP.BRepPrimAPI import (
        BRepPrimAPI_MakeBox,
        BRepPrimAPI_MakePrism,
        BRepPrimAPI_MakeSphere,
    )
    from OCP.gp import gp_Pnt, gp_Vec

    x, y, z = size

    def box(w, d, h, base=0):
        return BRepPrimAPI_MakeBox(gp_Pnt(-w / 2, -d / 2, base), w, d, h).Shape()

    def prism(vertices, vector):
        wire = BRepBuilderAPI_MakePolygon()
        for xyz in vertices:
            wire.Add(gp_Pnt(*xyz))
        wire.Close()
        face = BRepBuilderAPI_MakeFace(wire.Wire()).Face()
        return BRepPrimAPI_MakePrism(face, gp_Vec(*vector)).Shape()

    if model == "cylinder":
        # Reproduce the convex 24-sided collision mesh in the simulator.
        return prism(
            [
                (x / 2 * cos(i * pi / 12), y / 2 * sin(i * pi / 12), 0)
                for i in range(24)
            ],
            (0, 0, z),
        )
    if model == "sphere":
        return BRepPrimAPI_MakeSphere(gp_Pnt(0, 0, z / 2), x / 2).Shape()
    if model == "triangular_prism":
        return prism(
            [(-x / 2, -y / 2, 0), (-x / 2, y / 2, 0), (-x / 2, 0, z)], (x, 0, 0)
        )
    if model == "tray":
        void = box(*(mm(2 * t) for t in station.INNER), z + 1, mm(station.FLOOR))
        return BRepAlgoAPI_Cut(box(x, y, z), void).Shape()
    return box(x, y, z)


def check_solid(shape, model, size):
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer

    exp = TopExp_Explorer(shape, TopAbs_SOLID)
    require(
        exp.More() and BRepCheck_Analyzer(shape).IsValid(), f"Invalid solid {model}"
    )
    exp.Next()
    require(not exp.More(), "Expected one connected solid")
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, box, False, False)
    x, y, z = size
    bounds = [
        v for p in (box.CornerMin(), box.CornerMax()) for v in (p.X(), p.Y(), p.Z())
    ]
    require(
        all(
            abs(a - b) < 1e-5
            for a, b in zip(bounds, (-x / 2, -y / 2, 0, x / 2, y / 2, z), strict=True)
        ),
        f"Wrong STEP extents {model} {bounds}",
    )
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props)
    require(
        isclose(props.Mass(), volume(model, size), rel_tol=1e-8),
        f"Wrong STEP volume {model}",
    )


def save_step(shape, model, size, folder):
    from OCP.STEPControl import STEPControl_Reader, STEPControl_Writer, STEPControl_AsIs
    from OCP.IFSelect import IFSelect_RetDone

    path = folder / (model + ".step")
    writer = STEPControl_Writer()
    require(
        writer.Transfer(shape, STEPControl_AsIs) == IFSelect_RetDone, "STEP transfer"
    )
    require(writer.Write(str(path)) == IFSelect_RetDone, "STEP write")
    data = path.read_text(encoding="ascii")
    # Use reproducible generic part names and a stable export epoch.
    header = (
        "FILE_NAME('"
        + model
        + ".step','2024-01-01T00:00:00',(''),(''),'Open CASCADE','COLORS','');"
    )
    data, n = re.subn(r"FILE_NAME\(.*?\);", header, data, count=1, flags=re.S)
    require(n == 1 and "SI_UNIT(.MILLI.,.METRE.)" in data, "Expected millimetre STEP")
    data = re.sub(
        r"Open CASCADE STEP translator [0-9.]+ [0-9]+", "COLORS " + model, data
    )
    path.write_bytes(data.encode("ascii"))
    reader = STEPControl_Reader()
    require(
        reader.ReadFile(str(path)) == IFSelect_RetDone and reader.TransferRoots() == 1,
        "STEP import",
    )
    check_solid(reader.OneShape(), model, size)
    return path.read_bytes()


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b, strict=True))


def cross(a, b):
    x, y, z = a
    i, j, k = b
    return (y * k - z * j, z * i - x * k, x * j - y * i)


def sphere_mesh(diameter):
    # A common vertex ring at the equator preserves the exact nominal diameter.
    r = diameter / 2

    def ring(i):
        s = pi * (i / 48 - 0.5)
        return [
            (
                r * cos(s) * cos(j * pi / 48),
                r * cos(s) * sin(j * pi / 48),
                r + r * sin(s),
            )
            for j in range(96)
        ]

    for i in range(48):
        lo = ring(i) if i else [(0, 0, 0)] * 96
        hi = ring(i + 1) if i < 47 else [(0, 0, diameter)] * 96
        for j in range(96):
            if i:
                yield lo[j - 1], lo[j], hi[j]
            if i < 47:
                yield lo[j - 1], hi[j], hi[j - 1]


def save_stl(shape, model, size, folder):
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.StlAPI import StlAPI_Writer

    if model == "sphere":
        triangles = list(sphere_mesh(size[0]))
        data = bytearray(pack("<I", len(triangles)))
        for a, b, c in triangles:
            n = cross(sub(b, a), sub(c, a))
            length = sqrt(sum(x * x for x in n))
            data.extend(pack("<12fH", *(x / length for x in n), *a, *b, *c, 0))
    else:
        path = folder / (model + ".stl")
        mesh = BRepMesh_IncrementalMesh(shape, 0.02, False, 0.1, False)
        require(mesh.IsDone(), "Triangulation failed")
        writer = StlAPI_Writer()
        writer.ASCIIMode = False
        require(writer.Write(shape, str(path)), "STL write")
        data = path.read_bytes()[80:]
    raw = ("COLORS " + model + " / mm").encode("ascii").ljust(80, b" ") + data
    check_stl(raw, model, size)
    return raw


def check_stl(raw, model, size):
    count = unpack_from("<I", raw, 80)[0]
    require(len(raw) == 84 + 50 * count and count >= 8, "Invalid binary STL")
    edges = Counter()
    total = 0
    points = set()
    for row in iter_unpack("<12fH", raw[84:]):
        a, b, c = row[3:6], row[6:9], row[9:12]
        n = cross(sub(b, a), sub(c, a))
        require(
            sum(i * j for i, j in zip(n, row[:3], strict=True)) > 0,
            "Degenerate STL triangle",
        )
        edges.update([(a, b), (b, c), (c, a)])
        points.update([a, b, c])
        total += sum(i * j for i, j in zip(a, n, strict=True)) / 6
    require(
        all(v == 1 and edges[b, a] == 1 for (a, b), v in edges.items()),
        f"Non-manifold STL {model}",
    )
    require(
        len(points) - len(edges) // 2 + count == 2,
        "Expected a closed surface without handles",
    )
    for coords, expected in zip(zip(*points), size, strict=True):
        require(abs(max(coords) - min(coords) - expected) < 1e-4, "Wrong mesh size")
    require(abs(min(p[2] for p in points)) < 1e-6, "Wrong build plate height")
    require(
        isclose(
            total, volume(model, size), rel_tol=0.002 if model == "sphere" else 1e-6
        ),
        f"Wrong STL volume {model}",
    )


def main():
    models = model_specs()
    with TemporaryDirectory() as tmp:
        for key, desc in models.items():
            size = desc["size_mm"]
            shape = make_shape(key, size)
            check_solid(shape, key, size)
            for fmt, writer in (("step", save_step), ("stl", save_stl)):
                raw = writer(shape, key, size, Path(tmp))
                desc[fmt] = b64encode(raw).decode("ascii")
    suites = {key: inventory(key) for key in list_suites(series="all")}
    palette = {k: list(color8(v)) for k, v in station.PALETTE.items()}
    payload = dict(suites=suites, models=models, palette=palette)
    RESOURCE.write_bytes((canonical(payload) + "\n").encode("utf8"))
    print(
        "Checked both formats",
        len(models),
        {k: sum(p["qty"] for p in s["parts"]) for k, s in suites.items()},
    )


if __name__ == "__main__":
    main()
