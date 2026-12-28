import json
import pytest
from colors.protocol import DEFAULT, PERMUTED, split, audit_file, label, audit
from colors.coding import compile_codings, describe


def test_coding_crosscheck_and_repeat(tmp_path):
    summary = compile_codings(tmp_path)
    assert compile_codings(tmp_path) == summary
    assert len(summary["folds"]) == 10
    overlap = summary["test_overlap"]
    assert all(sum(row) == 60 and max(row) < 60 for row in overlap)
    assert list(map(sum, zip(*overlap))) == [60] * 5
    for coding in (DEFAULT, PERMUTED):
        data = json.loads((tmp_path / coding / "fold0.audit.json").read_text())
        assert len(data["test_witnesses"]) == 60
        for key, projection in data["test_witnesses"].items():
            assert list(map(len, projection.values()))[:2] == [6, 3]
            assert len(projection["shape+relation"]) in (3, 4)
            assert all(key not in group for group in projection.values())
        assert audit_file(tmp_path / coding / "fold0.jsonl")["sizes"] == data["sizes"]
    path = tmp_path / PERMUTED / "fold0.jsonl"
    path.write_text(path.read_text() + "\n")
    with pytest.raises(ValueError, match="changed"):
        compile_codings(tmp_path)


def test_coding_gaps_and_invalid_metadata():
    rows = list(split(0, coding=PERMUTED))
    counts = describe(rows)["strata"]
    assert counts["inside"]["sizes"]["test"] == counts["on"]["sizes"]["id"] == 6
    assert counts["planar"]["sizes"]["test"] == 48
    assert counts["all"]["frequencies"]["shape+relation"][
        "tv_id_test"
    ] == pytest.approx(1 / 6)
    assert counts["inside"]["frequencies"]["color+shape"]["tv_id_test"] == 1
    rows[0].pop("coding")
    with pytest.raises(ValueError, match="mixed encodings"):
        audit(rows)
    for r in rows:
        r.pop("coding", None)
    with pytest.raises(ValueError, match="wrong partition"):
        audit(rows)
    for bad in [(), ("red", "cube"), ("red", "cube", "on", "extra"), None]:
        with pytest.raises(ValueError):
            label(bad)
    with pytest.raises(ValueError, match="fold"):
        list(split(True))
