"""One store: learn from a month of logs, decide a synonym set per design, measure it on fresh traffic."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ssp import config
from ssp.engine import Rule
from ssp.pipeline.classifier import TypeModel
from ssp.pipeline.decide import Decision, decide, rules_of
from ssp.pipeline.features import CLASSES, Row, featurise, label
from ssp.pipeline.mining import mine, word_stats
from ssp.pipeline.replay import Replayer
from ssp.store.catalog import Store, build_store
from ssp.store.merchant import merchant
from ssp.store.shoppers import Outcome, simulate


@dataclass
class Learned:
    store: Store
    events: list[Any]
    rows: list[Row]
    labels: list[str]


@dataclass
class DesignResult:
    design: str
    outcome: Outcome
    rules: list[dict[str, str]]
    right: int
    acceptable: int
    wrong: int
    missed: int
    review_minutes: float
    decisions: list[dict[str, Any]] = field(default_factory=list)


def learn(split: str, replicate: int) -> Learned:
    store = build_store(split, replicate)
    scfg, pcfg = config.store(), config.pipeline()
    events, _ = simulate(store, frozenset(), "learn", int(scfg["traffic"]["learn_sessions"]))
    stats = word_stats(events)
    rows = [featurise(c, stats, store.index, pcfg["confidence"]["prior"]) for c in mine(events, pcfg)]
    labels = [label(store.truth_label(r.a, r.b)) for r in rows]
    return Learned(store, events, rows, labels)


def oracle_rules(store: Store) -> frozenset[Rule]:
    out = set()
    for r in store.relations:
        if r.kind == "two_way":
            out.add(Rule("two_way", r.a, r.b))
        elif r.kind == "one_way":
            out.add(Rule("one_way", r.a, r.b))
    return frozenset(out)


def quality(rule: Rule, store: Store) -> str:
    """right: the true relation; acceptable: helps without hiding anything; wrong: shows what was not asked for."""
    rel = store.relation_of(rule.a, rule.b)
    if rel is None or rel.kind == "substitute":
        return "acceptable" if rule.kind == "alt_correction" else "wrong"
    if rel.kind == "two_way":
        if rule.kind == "two_way":
            return "right"
        return "acceptable"
    # one_way truth: broad a => specific b
    if rule.kind == "one_way" and (rule.a, rule.b) == (rel.a, rel.b):
        return "right"
    return "acceptable" if rule.kind == "alt_correction" else "wrong"


def run_store(learned: Learned, model: TypeModel | None, designs: list[str]) -> dict[str, DesignResult]:
    store, rows = learned.store, learned.rows
    scfg, pcfg = config.store(), config.pipeline()
    X = np.array([r.x for r in rows]) if rows else np.zeros((0, 1))
    proba = model.proba(X) if (model is not None and rows) else np.tile(np.eye(len(CLASSES))[0], (len(rows), 1))
    replayer = Replayer(
        learned.events,
        store.index,
        frozenset(),
        pcfg,
        pcfg["mining"]["session_gap_seconds"],
        seed=store.seed * 1000 + store.replicate,
        page_size=scfg["engine"]["page_size"],
    )
    out: dict[str, DesignResult] = {}
    for name in designs:
        d = config.design(name)
        if d.get("decide") == "oracle":
            rules, decisions = oracle_rules(store), []
        else:
            decisions = decide(d, rows, proba, pcfg, replayer, merchant(store, pcfg))
            rules = rules_of(decisions)
        _, outcome = simulate(store, rules, "eval", int(scfg["traffic"]["eval_sessions"]))
        q = [quality(r, store) for r in rules]
        covered = {frozenset((r.a, r.b)) for r in rules}
        missed = sum(
            1 for rel in store.relations if rel.kind != "substitute" and frozenset((rel.a, rel.b)) not in covered
        )
        reviewed = sum(1 for x in decisions if x.reviewed)
        out[name] = DesignResult(
            design=name,
            outcome=outcome,
            rules=[r.as_dict() for r in sorted(rules)],
            right=q.count("right"),
            acceptable=q.count("acceptable"),
            wrong=q.count("wrong"),
            missed=missed,
            review_minutes=reviewed * pcfg["review"]["minutes_each"],
            decisions=[_decision_row(x, store) for x in decisions] if name == config.pipeline()["proposed"] else [],
        )
    return out


def _decision_row(d: Decision, store: Store) -> dict[str, Any]:
    return {
        "a": d.a,
        "b": d.b,
        "truth": store.truth_label(d.a, d.b),
        "confidence": round(d.confidence, 4),
        "probabilities": {k: round(v, 3) for k, v in d.probabilities.items()},
        "shipped": d.rule.as_dict() if d.rule else None,
        "tried": [
            {
                "rule": v.rule.as_dict(),
                "affected": v.affected_searches,
                "gain_per_1k": round(v.gain_per_1k, 3),
                "lower": round(v.lower, 3),
                "upper": round(v.upper, 3),
                "ships": v.ships,
            }
            for v in d.tried
        ],
    }
