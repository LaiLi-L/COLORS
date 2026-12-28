"""Constrained diagnostic authoring. No simulator imports and no benchmark resampling."""

from dataclasses import dataclass, asdict
from itertools import permutations, product
from math import atan2, degrees, radians, tan
from pathlib import Path
from random import Random
import json
from .difficulty import coefficient, manipulated_objects, score
from .author import finite, material, write_program, load_program
from .protocol import require
from .program import (
    TaskProgram,
    Selector,
    Relation,
    Step,
    ObjectSpec,
    order_edges,
    place,
    local_sector,
)
from .station import (
    BLENDS,
    COLORS,
    MARKER,
    ANGLE,
    seed_for,
    digest,
    canonical,
)

VERSION = "sampler-0.3.1"
GEOMETRY_VERSION = "sampler-0.3"
DRAW_VERSION = "sampler-0.2"
SUPPORTED = (VERSION, GEOMETRY_VERSION, DRAW_VERSION)
# Provisional ordinal task content. There is no claim of monotonic model accuracy.
SHAPE_RIVAL = {1: None, 2: "sphere", 3: "triangular_prism", 4: "cylinder", 5: "cuboid"}
BOUNDARY_DEG = {1: None, 2: 13, 3: 10, 4: 6, 5: 3}
OPERATION = {1: "hold", 2: "planar", 3: "on", 4: "inside", 5: "tower"}
SEQUENCE = {1: (1, "SEQ"), 2: (2, "ALL"), 3: (2, "SEQ"), 4: (3, "SEQ"), 5: (4, "SEQ")}
ORDINAL = ("shape", "space", "operation", "sequence")


def interval(value, label):
    """Accept a point, two bounds or the CLI notation lo..hi."""
    if isinstance(value, str):
        parts = value.split("..")
        try:
            value = [(int if label in ORDINAL else float)(p) for p in parts]
        except (ValueError, OverflowError) as exc:
            raise ValueError(f"Use a number or low..high for {label}") from exc
    if finite(value):
        value = (value, value)
    require(
        isinstance(value, (tuple, list)) and len(value) in (1, 2),
        f"Expected a value or two bounds for {label}",
    )
    lo, hi = value[0], value[-1]
    lower, upper = {"total": (5, 25), "color": (0, 1)}.get(label, (1, 5))
    require(
        finite(lo) and finite(hi) and lower <= lo <= hi <= upper,
        f"{label} must be in [{lower},{upper}]",
    )
    if label in ORDINAL:
        require(type(lo) is int and type(hi) is int, f"{label} must be integral")
    else:
        lo, hi = float(lo), float(hi)
    return lo, hi


@dataclass(frozen=True)
class Request:
    color: tuple = (0.0, 1.0)
    shape: tuple = (1, 5)
    space: tuple = (1, 5)
    operation: tuple = (1, 5)
    sequence: tuple = (1, 5)
    total: tuple = (5.0, 25.0)
    seed: int = 43
    hue: str | None = None
    goal: str | None = None

    def __post_init__(self):
        for k in ("color", *ORDINAL, "total"):
            object.__setattr__(self, k, interval(getattr(self, k), k))
        require(
            type(self.seed) is int and 0 <= self.seed < 2**63,
            "Seed must be a non-negative 63-bit integer",
        )
        require(self.hue is None or self.hue in COLORS, "Invalid target hue")
        require(
            self.goal is None or self.goal in (*ANGLE, "hold", "inside", "on"),
            "Invalid first destination",
        )


def valid_goals(operation, sequence):
    n, mode = SEQUENCE[sequence]
    if operation == 1:
        return ("hold",) if n == 1 else ()
    if operation == 5 and (n < 2 or mode == "ALL"):
        return ()
    if operation in (2, 5):
        return tuple(ANGLE)
    return (OPERATION[operation],)


def domain(request):
    """Enumerate feasible ordinal cells, then intersect each cell's continuous color interval."""
    choices = []
    for cell in product(
        *(range(getattr(request, k)[0], getattr(request, k)[1] + 1) for k in ORDINAL)
    ):
        goals = valid_goals(*cell[2:])
        if not goals or request.goal and request.goal not in goals:
            continue
        # Total is for authoring only. Keep the exact factorization in every output row.
        start = sum(cell) + 1
        lower = max(request.color[0], (request.total[0] - start) / 4)
        upper = min(request.color[1], (request.total[1] - start) / 4)
        if lower <= upper + 1e-12:
            choices.append((cell, lower, max(lower, upper)))
    require(
        choices,
        "No feasible task. PICK is terminal, a tower needs at least two ordered moves, and the first goal must match the operation. Check total and axis ranges.",
    )
    return tuple(choices)


def initial_slots(seed, space, version=VERSION):
    rng = Random(seed)

    def jitter(x):
        return round(x + rng.uniform(-0.0012, 0.0012), 6)

    if space == 1:
        pts = [(jitter(x), jitter(-0.116)) for x in (-0.180, -0.060, 0.060, 0.180)]
        rng.shuffle(pts)
        return tuple(pts)
    # A, D and B share a front diagonal sector. C is an identical copy of A
    # outside that sector. Removing the source condition makes A ambiguous.
    side = rng.choice((-1, 1))
    d = jitter(0.168)
    # Layout coordinates are part of the sampler version for deterministic resets.
    far_y, rival_x, rival_y = (
        (-0.143, 0.169, -0.021) if version == DRAW_VERSION else (-0.153, 0.205, -0.055)
    )
    return (
        (
            round(side * d * tan(radians(22.5 + BOUNDARY_DEG[space])), 6),
            round(MARKER[1] - d, 6),
        ),
        (jitter(side * 0.224), jitter(far_y)),
        (jitter(side * rival_x), jitter(rival_y)),
        (jitter(-side * 0.026), jitter(-0.141)),
    )


def plan_relations(first, avoid, rng):
    if first in ANGLE:
        start = list(ANGLE).index(first)
        rest = [list(ANGLE)[(start + k) % 8] for k in (2, 4, 6)]
    else:
        rest = ["left", "behind", "right", "front"]
    valid = [
        seq
        for seq in permutations(rest, len(avoid) - 1)
        if all(goal != old for goal, old in zip(seq, avoid[1:]))
    ]
    require(first != avoid[0] and valid, "A move must change the initial sector")
    return [first, *rng.choice(valid)]


@dataclass(frozen=True)
class Sample:
    task: TaskProgram
    axes: dict
    target: str
    foil: str
    rival: str | None
    twin: str | None
    mix: float
    source_margin_deg: float | None

    @property
    def total(self):
        return score(**self.axes)

    @property
    def object_count(self):
        return manipulated_objects(self.task.steps)

    @property
    def difficulty_coefficient(self):
        return coefficient(**self.axes, objects=self.object_count)

    def record(self):
        return dict(
            task_digest=digest(self.task.record()),
            episode_id=self.task.episode_id,
            axes=self.axes,
            total=self.total,
            target=self.target,
            foil=self.foil,
            rival=self.rival,
            twin=self.twin,
            mix=self.mix,
            source_margin_deg=self.source_margin_deg,
            language=self.task.language,
        )


def generate(request, index=0, *, _domain=None, _version=VERSION):
    """Uniform ordinal cell draw followed by a uniform conditional color draw."""
    require(type(index) is int and index >= 0, "Invalid sample index")
    require(_version in SUPPORTED, "Invalid sampler version")
    random_seed = seed_for(DRAW_VERSION, request.seed, index)
    uniform = Random(random_seed)
    cell, lo, hi = uniform.choice(_domain or domain(request))
    shape, space, operation, sequence = cell
    color = min(1.0, max(0.0, uniform.uniform(lo, hi)))
    axes = dict(
        color=color, shape=shape, space=space, operation=operation, sequence=sequence
    )
    layout_seed = seed_for("layout", random_seed)
    appearance_seed = seed_for("appearance", random_seed)
    style = Random(appearance_seed)
    positions = initial_slots(layout_seed, space, _version)
    count, mode = SEQUENCE[sequence]
    goals_rng = Random(seed_for("goal", random_seed))
    # Always consume the default draws, so pinning an already sampled choice
    # cannot silently alter later destinations or non-target hues.
    default_goal = (
        goals_rng.choice(valid_goals(operation, sequence))
        if (_version == VERSION or not request.goal)
        else None
    )
    first = request.goal or default_goal
    if local_sector(positions[0], MARKER) == first:
        if space > 1:
            positions = tuple((-x, y) for x, y in positions)
        else:
            available = list(positions)
            i = next(
                j for j, p in enumerate(available) if local_sector(p, MARKER) != first
            )
            available[0], available[i] = available[i], available[0]
            positions = tuple(available)
    names = [f"obj{k}" for k in range(4)]
    Random(seed_for("identity", random_seed)).shuffle(names)
    default_hue = (
        style.choice(COLORS) if _version == VERSION or not request.hue else None
    )
    hue = request.hue or default_hue
    extra = style.sample([c for c in COLORS if c != hue], 2)
    far, mid, near = BLENDS[hue]
    mix = round(
        far + (mid - far) * (2 * color)
        if color <= 0.5
        else mid + (near - mid) * (2 * color - 1),
        7,
    )
    rival = SHAPE_RIVAL[shape]
    specs = (
        (hue, "cube", 0),
        (hue, "cube", mix),
        (hue if rival else extra[0], rival or "cube", 0),
        (hue if space > 1 else extra[1], "cube", 0),
    )
    objects = tuple(
        sorted(
            (
                ObjectSpec(n, c, s, material(c, v), p)
                for n, p, (c, s, v) in zip(names, positions, specs)
            ),
            key=lambda o: o.name,
        )
    )
    source = margin = None
    if space > 1:
        x, y = positions[0]
        source = Relation(local_sector((x, y), MARKER), "marker")
        margin = abs(degrees(atan2(x, MARKER[1] - y))) - 22.5
        require(
            source.kind in ("front_left", "front_right")
            and abs(margin - BOUNDARY_DEG[space]) < 0.002,
            "Invalid angular probe",
        )
    selectors = dict(
        base=Selector(hue, "cube", "darker", source),
        light=Selector(hue, "cube", "lighter", source),
        other=Selector(specs[2][0], specs[2][1]),
        copy=Selector(
            specs[3][0],
            "cube",
            source_relation=Relation("front", "marker") if source else None,
        ),
    )
    order = (
        ("base", "light", "other", "copy")
        if operation == 5
        else ("base", "other", "copy", "light")
    )
    sectors = dict(
        zip(
            ("base", "light", "other", "copy"),
            (local_sector(p, MARKER) for p in positions),
        )
    )
    avoid = [
        sectors[key] if operation != 5 or key != "light" else None
        for key in order[:count]
    ]
    destinations = plan_relations(first, avoid, goals_rng)
    nodes = tuple(
        Step(key, "STACK", selectors[key], Relation("on", "base"))
        if key == "light" and operation == 5
        else place(key, selectors[key], dest)
        for key, dest in zip(order, destinations)
    )
    family = "generated-" + digest((layout_seed, positions))[:14]
    identity = (_version, random_seed, axes, hue, first)
    if _version == VERSION:
        identity += ([asdict(o) for o in objects], [asdict(n) for n in nodes], mode)
    episode_id = "q-" + digest(identity)[:16]
    task = TaskProgram(
        episode_id,
        family,
        objects,
        nodes,
        order_edges(nodes) if mode == "SEQ" else (),
        "station",
        "generator",
        "diagnostic",
        layout_seed,
        appearance_seed,
    )
    require(task.target == names[0], "Target binding changed")
    result = Sample(
        task,
        axes,
        names[0],
        names[1],
        names[2] if rival else None,
        names[3] if space > 1 else None,
        mix,
        margin,
    )
    require(
        request.total[0] - 1e-9 <= result.total <= request.total[1] + 1e-9,
        "Total out of range",
    )
    return result


def sample(*, index=0, **options):
    """Example: sample(seed=43, total=(17,19), space=4).task.make_env()."""
    return generate(Request(**options), index)


def batch(request, count, *, start=0, _version=VERSION):
    require(
        type(count) is int and 1 <= count <= 10000, "Choose 1 to 10,000 tasks per batch"
    )
    require(type(start) is int and 0 <= start < 2**31, "Invalid starting index")
    choices = domain(request)
    samples = [
        generate(request, i, _domain=choices, _version=_version)
        for i in range(start, start + count)
    ]
    require(len({s.task.episode_id for s in samples}) == count, "Duplicate program ID")
    return samples


def _lock(path, text):
    if path.exists():
        require(
            path.read_text(encoding="utf8") == text,
            f"Different generated batch at {path}",
        )
    else:
        with path.open("x", encoding="utf8", newline="\n") as f:
            f.write(text)


def freeze(request, count, out, *, start=0, version=VERSION):
    """Save verified, independently playable programs and a non-benchmark ledger."""
    out = Path(out)
    samples = batch(request, count, start=start, _version=version)
    text = "".join(canonical(s.record()) + "\n" for s in samples)
    config = dict(
        version=version,
        purpose="diagnostic_only",
        request=asdict(request),
        count=count,
        feasible_cells=len(domain(request)),
        manifest_digest=digest(text),
        sampling="uniform feasible ordinal cells then conditional uniform color",
        score="1 + 4 * color + shape + space + operation + sequence",
    )
    if start:
        config["start"] = start
    out.mkdir(parents=True, exist_ok=True)
    _lock(out / "request.json", canonical(config) + "\n")
    for s in samples:
        write_program(s.task, out / "programs" / (s.task.episode_id + ".json"))
    _lock(out / "manifest.jsonl", text)
    return samples


def check(out):
    out = Path(out)
    config = json.loads((out / "request.json").read_text(encoding="utf8"))
    require(
        config["version"] in SUPPORTED and config["purpose"] == "diagnostic_only",
        "Unknown generator version",
    )
    text = (out / "manifest.jsonl").read_text(encoding="utf8")
    require(digest(text) == config["manifest_digest"], "Generator manifest changed")
    request = Request(**config["request"])
    samples = batch(
        request,
        config["count"],
        start=config.get("start", 0),
        _version=config["version"],
    )
    require(
        len(domain(request)) == config["feasible_cells"]
        and text == "".join(canonical(s.record()) + "\n" for s in samples),
        "Sampler or constraints changed",
    )
    for s in samples:
        require(
            s.task == load_program(out / "programs" / (s.task.episode_id + ".json")),
            "Derived program mismatch",
        )
    return samples
