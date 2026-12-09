"""Turn candidates into a synonym set, one way per design in configs/pipeline.yml."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

from ssp.engine import Rule
from ssp.pipeline.features import CLASSES, Row
from ssp.pipeline.replay import Replayer, Verdict


@dataclass
class Decision:
    a: str
    b: str
    confidence: float
    probabilities: dict[str, float]
    rule: Rule | None
    tried: list[Verdict]
    reviewed: bool = False


def to_rule(kind: str, a: str, b: str) -> Rule | None:
    if kind == "two_way":
        return Rule("two_way", a, b)
    if kind == "one_way_ab":
        return Rule("one_way", a, b)
    if kind == "one_way_ba":
        return Rule("one_way", b, a)
    if kind == "alt_correction":
        return Rule("alt_correction", a, b)
    return None


def decide(
    design: dict[str, Any],
    rows: list[Row],
    proba: np.ndarray,
    cfg: dict[str, Any],
    replayer: Replayer | None = None,
    merchant: Callable[[Row], Rule | None] | None = None,
) -> list[Decision]:
    mode = design.get("decide")
    decisions = [
        Decision(r.a, r.b, r.confidence, dict(zip(CLASSES, map(float, p), strict=True)), None, [])
        for r, p in zip(rows, proba, strict=True)
    ]
    if mode is None:
        return decisions
    if mode == "merchant":
        assert merchant is not None
        order = sorted(range(len(rows)), key=lambda i: -rows[i].confidence)[: cfg["review"]["per_month"]]
        for i in order:
            decisions[i].reviewed = True
            decisions[i].rule = merchant(rows[i])
        return decisions
    if mode == "threshold":
        for d in decisions:
            if d.confidence >= design["threshold"]:
                d.rule = Rule("two_way", d.a, d.b)
        return decisions
    c = cfg["classifier"]
    for d in decisions:
        p = d.probabilities
        typed = max((k for k in CLASSES if k != "none"), key=lambda k: p[k])
        if mode == "classifier":
            if p[typed] >= c["min_probability"] and p[typed] > p["none"]:
                d.rule = to_rule(typed, d.a, d.b)
            continue
        assert mode == "replay" and replayer is not None
        allowed = design["types"]
        if allowed == ["two_way"]:
            order = ["two_way"]
        else:
            if p["none"] >= c["veto_none"]:
                continue
            # The classifier's type first, then any other exact type it finds plausible, then the
            # safe fallback that only fills pages after every exact match.
            others = sorted(
                (k for k in CLASSES if k not in ("none", typed) and p[k] >= c["second_choice"]), key=lambda k: -p[k]
            )
            order = [typed, *others, "alt_correction"]
        for kind in order:
            rule = to_rule(kind, d.a, d.b)
            if rule is None:
                continue
            verdict = replayer.evaluate(rule)
            d.tried.append(verdict)
            if verdict.ships:
                d.rule = rule
                break
    return decisions


def rules_of(decisions: list[Decision]) -> frozenset[Rule]:
    return frozenset(d.rule for d in decisions if d.rule is not None)
