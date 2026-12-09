import numpy as np

from ssp import config
from ssp.engine import Rule
from ssp.pipeline.classifier import train
from ssp.pipeline.decide import decide, rules_of, to_rule
from ssp.pipeline.features import CLASSES, FEATURES, label
from ssp.pipeline.mining import Rewrite, rewrites
from ssp.pipeline.replay import Replayer
from ssp.store.shoppers import SearchEvent


def ev(user, t, q):
    return SearchEvent(user, t, q, (), (), ())


def test_rewrites_need_one_word_changed_within_the_gap():
    events = [
        ev("u", 0, "grey sofa"),
        ev("u", 10, "grey couch"),  # a rewrite
        ev("u", 200, "red sofa"),
        ev("u", 400, "red couch"),  # too late
        ev("v", 0, "grey sofa"),
        ev("v", 5, "blue settee"),  # two words changed
        ev("w", 0, "sofa"),
        ev("w", 5, "grey couch"),
    ]  # different length
    out = rewrites(events, gap=60)
    assert len(out) == 1 and isinstance(out[0], Rewrite)
    assert (out[0].a, out[0].b) == ("sofa", "couch")


def test_mined_candidates_are_featurised(learned):
    assert learned.rows, "a month of logs should yield candidates"
    for r in learned.rows:
        assert len(r.x) == len(FEATURES) and np.all(np.isfinite(r.x))
        assert 0 <= r.confidence <= 1
    assert set(learned.labels) <= set(CLASSES)
    # most true synonyms in the store are found by mining
    found = {frozenset((r.a, r.b)) for r in learned.rows}
    true = [r for r in learned.store.relations if r.kind == "two_way"]
    assert sum(frozenset((r.a, r.b)) in found for r in true) >= 0.6 * len(true)


def test_label_maps_substitutes_to_none():
    assert label("substitute") == "none" and label("unrelated") == "none"
    assert label("one_way_ab") == "one_way_ab"


def test_classifier_returns_probabilities(learned):
    X = np.array([r.x for r in learned.rows])
    model = train(X, learned.labels, config.pipeline(), seed=0)
    p = model.proba(X)
    assert p.shape == (len(learned.rows), len(CLASSES))
    assert np.allclose(p.sum(axis=1), 1)


def _replayer(learned):
    p = config.pipeline()
    return Replayer(learned.events, learned.store.index, frozenset(), p, p["mining"]["session_gap_seconds"], seed=7)


def test_replay_ships_true_synonyms_and_rejects_substitutes(learned):
    rp = _replayer(learned)
    two_way = [r for r in learned.store.relations if r.kind == "two_way"]
    subs = [r for r in learned.store.relations if r.kind == "substitute"]
    shipped = [rp.evaluate(Rule("two_way", r.a, r.b)).ships for r in two_way]
    assert sum(shipped) >= 0.6 * len(two_way)
    assert not any(rp.evaluate(Rule("two_way", r.a, r.b)).ships for r in subs), "a substitute passed the gate"


def test_replay_interval_is_ordered(learned):
    rp = _replayer(learned)
    r = learned.store.relations[0]
    v = rp.evaluate(Rule("two_way", r.a, r.b))
    assert v.lower <= v.gain_per_1k <= v.upper and v.affected_searches > 0


def test_to_rule_orients_one_way():
    assert to_rule("one_way_ab", "jacket", "parka") == Rule("one_way", "jacket", "parka")
    assert to_rule("one_way_ba", "parka", "jacket") == Rule("one_way", "jacket", "parka")
    assert to_rule("none", "a", "b") is None


def test_decide_designs(learned):
    pc = config.pipeline()
    n = len(learned.rows)
    sure_two_way = np.tile(np.eye(len(CLASSES))[CLASSES.index("two_way")], (n, 1))
    typed = decide(config.design("typed"), learned.rows, sure_two_way, pc)
    assert all(d.rule is not None and d.rule.kind == "two_way" for d in typed)
    none = decide(config.design("no_synonyms"), learned.rows, sure_two_way, pc)
    assert rules_of(none) == frozenset()
    sure_none = np.tile(np.eye(len(CLASSES))[0], (n, 1))
    platform = decide(config.design("platform"), learned.rows, sure_none, pc, _replayer(learned))
    assert rules_of(platform) == frozenset(), "the veto stops replays of pairs the classifier is sure are nothing"


def test_merchant_reviews_only_the_monthly_budget(learned):
    from ssp.store.merchant import merchant

    pc = config.pipeline()
    p = np.tile(np.eye(len(CLASSES))[0], (len(learned.rows), 1))
    out = decide(config.design("manual_review"), learned.rows, p, pc, merchant=merchant(learned.store, pc))
    assert sum(d.reviewed for d in out) == min(pc["review"]["per_month"], len(learned.rows))
