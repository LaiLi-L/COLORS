import pytest
from colors.contrast import challenge
from colors.corpus import reference_tasks, distribution
from colors.station import LEVELS
from colors.statistics import summarize_contrast


def pools():
    tasks = list(challenge(layouts=1))
    result = {p: [t.record() for t in tasks if t.group == p] for p in ("id", "test")}
    result.update(
        {p: [t.record() for t in reference_tasks(p)] for p in ("train", "val")}
    )
    return result


def test_exposure():
    data = pools()
    meta = distribution(data)
    assert meta["unique_cells"] == dict(train=180, val=60, id=60, test=60)
    assert sum(meta["exposure"]["visible"].values()) == 720
    assert len(meta["witnesses"]["01"]) == 30
    assert len(meta["witnesses"]["02"]) == 60
    assert len(meta["witnesses"]["12"]) == 50


def test_disguised_scene():
    data = pools()
    a, b = data["train"][0], data["test"][0]
    for train, test in zip(a["objects"], reversed(b["objects"])):
        train["xy"] = test["xy"]
    with pytest.raises(ValueError, match="Shared layout"):
        distribution(data)


def test_excluded_subgoal_and_missing_pair():
    data = pools()
    import copy

    a = copy.deepcopy(data["test"][0])
    a["steps"] = a["steps"] + (data["test"][0]["steps"][0],)
    a["group"] = "train"
    data["train"].insert(0, a)
    with pytest.raises(ValueError, match="Forbidden"):
        distribution({"train": data["train"]})
    data = pools()
    data["train"] = [t for t in data["train"] if t["cell"][:2] != ("red", "cube")]
    with pytest.raises(ValueError, match="witness"):
        distribution(data)


def test_known_interaction_and_family_integrity():
    pytest.importorskip("numpy")
    tasks = [t.record() for t in challenge(layouts=2)]
    rows = []
    for t in tasks:
        success = t["group"] == "id" or t["level"] != "near"
        rows.append(
            dict(
                episode_id=t["episode_id"],
                cell=t["cell"],
                family=t["family"],
                level=t["level"],
                first_correct=success,
                first=t["target"],
                strict=success,
                final=success,
                process=success,
                masked=False,
                recovered=False,
                failure=None if success else "wrong_object",
                issues=[],
                initial_physics=t["family"],
                delta_e76=(26, 14, 7)[LEVELS.index(t["level"])],
                destination_error_mm=1,
            )
        )
    report = summarize_contrast(tasks, rows, 100)
    assert report["contrasts"]["strict"]["interaction"]["value"] == 1
    assert report["test"]["families_passed_all_levels"] == 0
    rows[1]["initial_physics"] = "different"
    with pytest.raises(ValueError, match="physics"):
        summarize_contrast(tasks, rows, 100)
    with pytest.raises(ValueError, match="Incomplete"):
        summarize_contrast(tasks, rows[1:], 100)
