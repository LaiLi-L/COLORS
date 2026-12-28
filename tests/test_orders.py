import pytest
from colors.sequence import (
    ROLES,
    orders,
    parity,
    partner,
    edges,
    check_graph,
    ordered_progress,
    four,
)
from colors import load
from colors.evaluate import horizon


def test_parity_full_split_and_relabelling():
    refs = {t.order: t for t in orders()}
    assert len(refs) == 24
    for fold in [0, 1]:
        train = list(orders(fold=fold, partition="train"))
        val = list(orders(fold=fold, partition="val"))
        external = list(orders(fold=fold, partition="eval"))
        assert len({train[0].family, val[0].family, external[0].family}) == 3
        assert len(train) == len(val) == 12
        assert (
            {t.order for t in train}
            == {t.order for t in val}
            == {t.order for t in external if t.split == "id"}
        )
        assert {partner(t.order) for t in train} == {
            t.order for t in external if t.split == "test"
        }
        for t in external:
            assert t.objects == refs[t.order].objects
            assert t.bindings == refs[t.order].bindings
            assert parity(t.order) == parity(t.order[::-1])
            assert parity(t.order) != parity(partner(t.order))
            assert horizon(t) == 800
    assert len(load("colors_sequence")) == 24
    with pytest.raises(ValueError):
        four("AAAB")
    with pytest.raises(ValueError):
        check_graph("AB", (("A", "B"), ("B", "A")))
    with pytest.raises(ValueError):
        check_graph("AB", (("B", "C"),))


def scored(actual, template="direct", ticks=None):
    bindings = {k: "n" + k for k in ROLES}
    events = [
        dict(
            event="stable_place",
            object="n" + role,
            relation="pad" + role,
            frame=i if ticks is None else ticks[i],
        )
        for i, role in enumerate(actual)
    ]
    return ordered_progress(events, bindings, edges("ABCD", template))


def test_order_leaks():
    assert scored("ABCD")["process"]
    assert not scored("BACD")["process"]
    assert not scored("BABCD")["process"]
    assert scored("BABCD")["first_error"] == dict(role="B", missing=["A"], frame=0)
    assert scored("ABDC")["prefix"] == 0.5
    assert not scored("ABCD", ticks=[1, 1, 2, 3])["process"]
    assert scored("DCBA", "all")["process"]
    assert scored("BADC", "partial")["process"]
    assert not scored("CADB", "partial")["process"]
    assert scored("CADB", "partial")["valid_fraction"] == 0.5
    assert four("ABCD").language != four("ABCD", template="reversed-mention").language
    assert edges("ABCD", "reversed-mention") == edges("ABCD", "direct")


def test_suite_bounds():
    s = load("colors_questions")
    assert len(s) == s.n_tasks == 40
    with pytest.raises(IndexError):
        s.get_task(-1)
    with pytest.raises(ValueError):
        load("colors_tiny", split="id")
    assert len(load("colors_core")) == 1080
    with pytest.raises(ValueError):
        load("colors_core", split="diagnostic")
    with pytest.raises(ValueError):
        load("invalid")
