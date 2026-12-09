from ssp import config
from ssp.engine import Rule
from ssp.lab.claims import evaluate
from ssp.lab.readme import render
from ssp.lab.run import quality, run_store
from ssp.pipeline.classifier import train


def test_quality_grades_rules(learned):
    s = learned.store
    tw = next(r for r in s.relations if r.kind == "two_way")
    ow = next(r for r in s.relations if r.kind == "one_way")
    sub = next(r for r in s.relations if r.kind == "substitute")
    assert quality(Rule("two_way", tw.a, tw.b), s) == "right"
    assert quality(Rule("one_way", ow.a, ow.b), s) == "right"
    assert quality(Rule("one_way", ow.b, ow.a), s) == "wrong"
    assert quality(Rule("two_way", sub.a, sub.b), s) == "wrong"
    assert quality(Rule("alt_correction", sub.a, sub.b), s) == "acceptable"


def test_one_store_end_to_end(learned):
    import numpy as np

    X = np.array([r.x for r in learned.rows])
    model = train(X, learned.labels, config.pipeline(), seed=0)
    res = run_store(learned, model, ["no_synonyms", "platform", "oracle"])
    rev = {k: v.outcome.revenue / v.outcome.sessions for k, v in res.items()}
    assert rev["oracle"] > rev["no_synonyms"]
    assert rev["platform"] > rev["no_synonyms"]
    assert res["platform"].wrong <= 1
    assert res["platform"].decisions, "the proposed design records its decisions"


def _design(name, rev, wrong):
    return {"name": name, "label": name, "revenue_per_1k": {"mean": rev, "lo": rev - 1, "hi": rev + 1}, "wrong": wrong}


def _fake_results():
    d = _design
    return {
        "designs": [d("platform", 100, 0), d("manual_review", 90, 12)],
        "comparisons": {"manual_review": {"revenue_per_1k": {"mean": 10, "lo": 8, "hi": 12}}},
        "oracle_gain_captured": {"mean": 0.9, "lo": 0.85, "hi": 0.95},
    }


def test_claims_evaluate_paths():
    claims = [
        {"id": "a", "text": "beats", "check": "cmp.manual_review.revenue_per_1k.lo > 5"},
        {"id": "b", "text": "fewer wrong", "check": "design.platform.wrong <= design.manual_review.wrong"},
        {"id": "c", "text": "captures", "check": "captured.lo >= 0.9"},
    ]
    out = {c.id: c.holds for c in evaluate(_fake_results(), claims)}
    assert out == {"a": True, "b": True, "c": False}


def test_render_refuses_missing_variables():
    assert render("x {{a}} y", {"a": "1"}) == "x 1 y"
    try:
        render("{{missing}}", {})
    except KeyError:
        return
    raise AssertionError("render filled a missing variable")
