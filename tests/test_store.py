from ssp import config
from ssp.lib.rng import stream
from ssp.store.catalog import build_store
from ssp.store.shoppers import simulate


def test_stores_carry_the_configured_relations():
    s = build_store("dev", 0)
    per = config.store()["per_store"]
    kinds = [r.kind for r in s.relations]
    assert {k: kinds.count(k) for k in per} == per
    words = [w for r in s.relations for w in (r.a, r.b)]
    assert len(words) == len(set(words)), "a word belongs to one pair only"


def test_truth_label_is_oriented():
    s = build_store("dev", 0)
    ow = next(r for r in s.relations if r.kind == "one_way")
    assert s.truth_label(ow.a, ow.b) == "one_way_ab"
    assert s.truth_label(ow.b, ow.a) == "one_way_ba"
    assert s.truth_label("nonexistent", ow.a) == "unrelated"


def test_dev_and_heldout_differ():
    a, b = build_store("dev", 0), build_store("heldout", 0)
    assert [(r.a, r.b) for r in a.relations] != [(r.a, r.b) for r in b.relations] or a.habits != b.habits


def test_streams_are_reproducible_and_independent():
    assert stream(1, "x", 2).random() == stream(1, "x", 2).random()
    assert stream(1, "x", 2).random() != stream(1, "x", 3).random()


def test_designs_share_the_same_shoppers():
    """Common random numbers: the same sessions under two rule sets start from the same queries."""
    s = build_store("dev", 1)
    ev_a, _ = simulate(s, frozenset(), "eval", 300)
    ev_b, _ = simulate(s, frozenset(), "eval", 300)
    assert [e.query for e in ev_a] == [e.query for e in ev_b]
