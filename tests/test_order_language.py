from copy import deepcopy
from itertools import permutations
import pytest
from colors import load
from colors.order_language import plan, parse, summarize
from colors.sequence import partner, language


def test_only_sentence_determines_order():
    for a in permutations("ABCD"):
        key = "".join(a)
        direct = language(key, "direct")
        reversed_text = language(key, "reversed-mention")
        assert parse(direct) == parse(reversed_text) == parse(direct, "mention") == key
        assert parse(reversed_text, "mention") == partner(key)
    for sentence in (
        "",
        direct + direct,
        direct + " again",
        language("ABCD", "partial"),
        language("ABCD", "all"),
    ):
        with pytest.raises(ValueError):
            parse(sentence)


def test_parity_views_and_separate_training_layouts():
    for fold in range(2):
        train = load("colors_order_language", fold=fold, split="train")
        val = load("colors_order_language", fold=fold, split="val")
        seen = load("colors_order_language", fold=fold, split="id")
        other = load(
            "colors_order_language",
            fold=fold,
            split="test",
            template="reversed-mention",
        )
        assert len(train) == len(val) == 12 and len(seen) == len(other) == 36
        assert (
            {t.order for t in train}
            == {t.order for t in val}
            == {t.order for t in seen}
        )
        assert {partner(t.order) for t in train} == {t.order for t in other}
        assert {t.family for t in seen} == {t.family for t in other}
        assert not ({t.family for t in seen} & {t.family for t in (*train, *val)})
    for kwargs in (
        dict(split="bad"),
        dict(split="val", template="reversed-mention"),
        dict(fold=True),
        dict(fold=2),
    ):
        with pytest.raises(ValueError):
            load("colors_order_language", **kwargs)
    with pytest.raises(ValueError):
        load("colors_sequence", fold=1)


def trial_rows():
    rows = []
    for group, (pol, tasks) in plan().items():
        for t in tasks:
            pick = parse(t.language, pol)
            strict = pick == t.order
            rows.append(
                dict(
                    group=group,
                    episode_id=t.episode_id,
                    policy=pol,
                    language=t.language,
                    order=t.order,
                    split=t.split,
                    family=t.family,
                    template=t.template,
                    selected=pick,
                    done=pick,
                    reset=t.family,
                    first_image=t.family,
                    trace=pick,
                    end_image=t.family,
                    first_correct=strict,
                    strict=strict,
                    process=strict,
                    final=True,
                    masked=not strict,
                    prefix=int(strict),
                    valid_fraction=int(strict),
                )
            )
    return rows


def test_p3_never_gives_credit_for_final_only_or_partial_pairs():
    rows = trial_rows()
    summary = summarize(rows)
    assert summary["physical_runs"] == 336 and summary["actions"] == 268800
    assert summary["groups"]["mention-reversed-mention"]["masked"] == 72
    assert summary["groups"]["mention-reversed-mention"]["paired_strict"] == 0
    assert summary["groups"]["syntax-reversed-mention"]["paired_strict"] == 36
    assert summary["paraphrase_pairs"]["mention"]["both_strict"] == 0
    assert summary["paraphrase_pairs"]["syntax"]["same_motion"] == 72
    with pytest.raises(ValueError, match="Missing"):
        summarize(rows[:-1])
    for edit in (
        dict(reset="wrong"),
        dict(first_image="wrong"),
        dict(selected="AB"),
        dict(masked=False),
    ):
        bad = deepcopy(rows)
        bad[-1].update(edit)
        with pytest.raises(ValueError):
            summarize(bad)
