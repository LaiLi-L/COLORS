from collections import Counter
import pytest
from colors import load
from colors.protocol import split, audit, order_split
from colors.scoring import judge


@pytest.mark.parametrize("k", range(5))
def test_split(k):
    cert = audit(split(k))
    assert cert["sizes"] == dict(train=180, val=60, test=60, id=60)
    for key, cap in [("01", (30, 6, 6)), ("02", (60, 3, 3)), ("12", (50, 3, 4))]:
        counts = cert["pairs"][key].values()
        assert (len(counts), min(counts), max(counts)) == cap


def test_tamper():
    rows = list(split(0))
    train = next(r for r in rows if r["split"] == "train")
    test = next(r for r in rows if r["split"] == "test")
    train["steps"].append(test["cell"])
    with pytest.raises(ValueError, match="forbidden"):
        audit(rows)
    train["steps"].pop()
    test["family"] = train["family"]
    with pytest.raises(ValueError, match="shared"):
        audit(rows)
    with pytest.raises(ValueError, match="binary"):
        audit(
            r
            for r in split(0)
            if r["split"] != "train" or r["cell"][:2] != ("red", "cube")
        )


def test_order():
    even, odd = order_split()
    assert (
        len(set(even + odd)) == 24
        and "ABCD" in even
        and "BACD" in odd
        and "DCBA" in even
    )


def test_twins():
    tasks = load().tasks
    assert len(tasks) == 32 and set(Counter(t.cell for t in tasks).values()) == {4}
    for a, b in zip(tasks[::2], tasks[1::2]):
        assert a.steps == b.steps and a.language == b.language
        assert [o.xy for o in a.objects] == [o.xy for o in b.objects]
        changed = [o for o, x in zip(a.objects, b.objects) if x != o]
        assert len(changed) == 1 and changed[0].name != a.steps[0][0]


def trace(order):
    frames = []
    pos = {"obj0": [-0.13, -0.055, 0.02], "obj1": [0.13, -0.055, 0.02]}
    contacts = []

    def add(n, width):
        for _ in range(n):
            frames.append(
                dict(
                    t=len(frames) * 0.05,
                    ee=[0, 0, 0.2],
                    width=width,
                    objects=pos.copy(),
                    contacts=contacts.copy(),
                )
            )

    add(1, 0.08)
    for j in order:
        name = "obj" + j
        pos[name] = [0, 0, 0.12]
        contacts.extend([(name, "finger1"), (name, "finger2")])
        add(4, 0.04)
        contacts.pop()
        contacts.pop()
        anchor, x = ("left", -0.12) if j == "0" else ("right", 0.12)
        contacts.append((name, anchor))
        pos[name] = [x, 0.115, 0.048]
        add(7, 0.08)
    return frames


def test_order_and_fall():
    a, b = load("colors_towers").tasks
    frames = trace("01")
    assert judge(a.record(), frames)["strict"]
    r = judge(b.record(), frames)
    assert r["masked"] and not r["strict"] and not r["first_correct"]
    frames[-1]["objects"]["obj0"] = [0, 0, 0.02]
    r = judge(a.record(), frames)
    assert r["process"] and not r["final"]


def test_hover_and_timeout():
    task = load("colors_towers").get_task(0).record()
    f = trace("01")
    assert not judge(task, f[:5])["final"]
    assert not judge(task, trace("01")[:3])["first_correct"]
    with pytest.raises(ValueError):
        judge(task, f[:3] + f[4:])
