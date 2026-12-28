"""Build and validate semantic task manifests."""

from collections import Counter
from itertools import product, permutations, combinations
from pathlib import Path
import json

AXES = (
    ("red", "orange", "yellow", "green", "blue", "purple"),
    ("cube", "cuboid", "cylinder", "sphere", "triangular_prism"),
    (
        "left",
        "right",
        "front",
        "behind",
        "front_left",
        "front_right",
        "back_left",
        "back_right",
        "on",
        "inside",
    ),
)


# Frozen before use. Keep the vocabulary and every physical convention unchanged.
DEFAULT = "standard"
PERMUTED = "permuted-v1"
PERMUTATIONS = ((2, 0, 4, 1, 5, 3), (3, 0, 4, 2, 1), (7, 3, 8, 0, 4, 2, 6, 9, 1, 5))
CODINGS = {
    DEFAULT: AXES,
    PERMUTED: tuple(
        tuple(axis[i] for i in order) for axis, order in zip(AXES, PERMUTATIONS)
    ),
}


def label(cell, *, coding=DEFAULT):
    if coding not in CODINGS or not isinstance(cell, (tuple, list)) or len(cell) != 3:
        raise ValueError("Unknown coding or invalid P2 triple")
    return sum(axis.index(x) for axis, x in zip(CODINGS[coding], cell)) % 5


def split(k, *, coding=DEFAULT):
    if type(k) is not int or k not in range(5):
        raise ValueError("fold must be 0..4")
    for cell in product(*AXES):
        offset = (label(cell, coding=coding) - k) % 5
        for role in (("test",), ("val",), ("train", "id"), ("train",), ("train",))[
            offset
        ]:
            yield dict(
                fold=k,
                split=role,
                cell=cell,
                steps=[cell],
                family=f"{role}-" + "/".join(cell),
                kind="semantic-plan",
                **({"coding": coding} if coding != DEFAULT else {}),
            )


def require(ok, message):
    if not ok:
        raise ValueError(message)


def audit(rows):
    rows = list(rows)
    require(bool(rows), "empty manifest")
    k = rows[0]["fold"]
    require(type(k) is int and k in range(5), "bad fold")
    coding = rows[0].get("coding", DEFAULT)
    require(coding in CODINGS, "unknown coding")
    sets = {r: set() for r in ("train", "val", "test", "id")}
    owners = {}
    universe = set(product(*AXES))
    for row in rows:
        role = row["split"]
        cell = tuple(row["cell"])
        require(row.get("coding", DEFAULT) == coding, "mixed encodings")
        require(
            type(row["fold"]) is int
            and row["fold"] == k
            and role in sets
            and cell in universe,
            "unknown key",
        )
        require(cell not in sets[role], "duplicate cell")
        sets[role].add(cell)
        family = row["family"]
        require(family and owners.setdefault(family, role) == role, "shared family")
        require(row["steps"] and tuple(row["steps"][0]) == cell, "missing primary goal")
    for row in rows:
        for step in row["steps"]:
            require(tuple(step) in sets[row["split"]], "forbidden substep")
    counts = {}
    for i, j in combinations(range(3), 2):
        pairs = Counter((c[i], c[j]) for c in sets["train"])
        require(set(pairs) == set(product(AXES[i], AXES[j])), "missing binary coverage")
        counts[f"{i}{j}"] = {"/".join(pair): pairs[pair] for pair in sorted(pairs)}
    for role, offsets in dict(train=[2, 3, 4], val=[1], test=[0], id=[2]).items():
        require(
            sets[role]
            == {c for c in universe if (label(c, coding=coding) - k) % 5 in offsets},
            "wrong partition",
        )
    for i in range(3):
        require(
            Counter(c[i] for c in sets["id"]) == Counter(c[i] for c in sets["test"]),
            "marginal mismatch",
        )
    return dict(
        fold=k,
        sizes={r: len(v) for r, v in sets.items()},
        pairs=counts,
        **({"coding": coding} if coding != DEFAULT else {}),
    )


def order_split():
    groups = [[], []]
    for p in permutations("ABCD"):
        groups[sum(x > y for x, y in combinations(p, 2)) % 2].append("".join(p))
    for group in groups:
        pos = Counter((i, x) for p in group for i, x in enumerate(p))
        adj = Counter(pair for p in group for pair in zip(p, p[1:]))
        require(
            len(group) == 12
            and len(pos) == 16
            and len(adj) == 12
            and set(pos.values()) == set(adj.values()) == {3},
            "bad order coverage",
        )
    return groups


def audit_file(path):
    return audit(json.loads(line) for line in Path(path).read_text().splitlines())


def compile_core(folder):
    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    for k in range(5):
        path = root / f"fold{k}.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in split(k)))
        cert = audit_file(path)
        path.with_suffix(".audit.json").write_text(json.dumps(cert, indent=2))
        print(k, cert["sizes"])
    (root / "orders.json").write_text(json.dumps(order_split(), indent=2))
