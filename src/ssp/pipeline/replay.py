"""Replay a candidate synonym on last month's searches before it ships.

For every logged search the rule would change, re-run the search with the rule and estimate the
clicks the new page would get. A product's chance of being clicked for a query (its attractiveness)
comes from the logs, corrected for position bias:
1. if it was shown for that query, from its own impressions and clicks;
2. if not, from how it did under the other word, scaled by how well attractiveness carries over
   between the two words on products shown for both (true synonyms carry over; brands do not);
3. if the words share no products, from shoppers who searched the query, rewrote and then saw it,
   weighted by the share of searches that rewrite that way (comparison shoppers are a minority);
4. otherwise a Beta prior.
Uncertainty comes from posterior draws of every attractiveness and a bootstrap over searches; a rule
ships only if the lower end of the interval on clicks gained is above zero.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any

import numpy as np

from ssp.engine import Engine, Index, Rule
from ssp.pipeline.mining import Event, rewrites


@dataclass(frozen=True)
class Verdict:
    rule: Rule
    affected_searches: int
    gain_per_1k: float  # expected clicks gained per 1,000 searches
    lower: float
    upper: float
    ships: bool


class ClickModel:
    def __init__(self, events: list[Event], cfg: dict[str, Any], gap: float) -> None:
        r = cfg["replay"]
        self.exam = np.array([r["examine_decay"] ** k for k in range(10)])
        self.alpha, self.beta = r["prior_attractiveness"]
        self.imp: dict[tuple[str, int], float] = defaultdict(float)
        self.clk: dict[tuple[str, int], float] = defaultdict(float)
        self.rimp: dict[tuple[str, int], float] = defaultdict(float)
        self.rclk: dict[tuple[str, int], float] = defaultdict(float)
        for e in events:
            clicked = {d for _, d in e.clicks}
            for rank, d in enumerate(e.results):
                self.imp[(e.query, d)] += self.exam[rank]
                self.clk[(e.query, d)] += d in clicked
        self.rewrite_count: dict[tuple[str, str], int] = defaultdict(int)
        for rw in rewrites(events, gap):
            self.rewrite_count[(rw.before.query, rw.after.query)] += 1
            clicked = {d for _, d in rw.after.clicks}
            for rank, d in enumerate(rw.after.results):
                self.rimp[(rw.before.query, d)] += self.exam[rank]
                self.rclk[(rw.before.query, d)] += d in clicked

    def direct(self, query: str, doc: int) -> tuple[float, float] | None:
        imp = self.imp.get((query, doc), 0.0)
        if imp <= 0:
            return None
        return min(self.clk[(query, doc)], imp), imp

    def mean(self, query: str, doc: int) -> float:
        d = self.direct(query, doc)
        clk, imp = d if d else (0.0, 0.0)
        return (self.alpha + clk) / (self.alpha + self.beta + imp)


def affected_words(rule: Rule) -> set[str]:
    return {rule.a} if rule.kind == "one_way" else {rule.a, rule.b}


def swap(query: str, rule: Rule) -> str:
    """The query with the rule's word replaced by its partner."""
    words = query.split()
    out = [rule.b if w == rule.a else rule.a if w == rule.b else w for w in words]
    return " ".join(out)


class Replayer:
    def __init__(
        self,
        events: list[Event],
        index: Index,
        base: frozenset[Rule],
        cfg: dict[str, Any],
        gap: float,
        seed: int,
        page_size: int = 10,
    ) -> None:
        self.cfg = cfg["replay"]
        self.model = ClickModel(events, cfg, gap)
        self.index = index
        self.base = Engine(index, base, page_size)
        self.base_rules = base
        self.page_size = page_size
        self.total = len(events)
        self.queries = Counter(e.query for e in events)
        self.by_word: dict[str, set[str]] = defaultdict(set)
        for q in self.queries:
            for w in q.split():
                self.by_word[w].add(q)
        self.rng = np.random.default_rng(seed)

    def carry_over(self, rule: Rule) -> float | None:
        """How a product's attractiveness under one word predicts it under the other, from products
        shown for both. None when the two words share too little to say."""
        t = self.cfg["transfer"]
        num = den = weight = 0.0
        for w in (rule.a, rule.b):
            for q in self.by_word.get(w, ()):
                q2 = swap(q, rule)
                if q2 not in self.queries:
                    continue
                for d in set(self.base.search(q)) & set(self.base.search(q2)):
                    d1, d2 = self.model.direct(q, d), self.model.direct(q2, d)
                    if not d1 or not d2:
                        continue
                    wgt = min(d1[1], d2[1])
                    num += wgt * self.model.mean(q, d)
                    den += wgt * self.model.mean(q2, d)
                    weight += wgt
        if weight < t["min_overlap"]:
            return None
        ratio = num / max(den, 1e-9)
        k0 = t["prior_weight"]
        return float(min(1.2, (ratio * weight + t["prior"] * k0) / (weight + k0)))

    def params(self, q: str, q2: str, doc: int, kappa: float | None) -> tuple[float, float]:
        a0, b0 = self.model.alpha, self.model.beta
        direct = self.model.direct(q, doc)
        if direct:
            clk, imp = direct
            return a0 + clk, b0 + imp - clk
        t = self.cfg["transfer"]
        cap = t["max_strength"]
        source = self.model.direct(q2, doc)
        if kappa is not None and source:
            m, n = min(0.99, kappa * self.model.mean(q2, doc)), min(source[1], cap)
            return a0 + m * n, b0 + (1 - m) * n
        rimp = self.model.rimp.get((q, doc), 0.0)
        if rimp > 0:
            share = self.model.rewrite_count.get((q, q2), 0) / max(self.queries[q], 1)
            m = share * min(self.model.rclk[(q, doc)], rimp) / rimp
            n = min(rimp, cap)
            return a0 + m * n, b0 + (1 - m) * n
        if source:
            m, n = t["prior"] * self.model.mean(q2, doc), min(source[1], cap)
            return a0 + m * n, b0 + (1 - m) * n
        return a0, b0

    def evaluate(self, rule: Rule) -> Verdict:
        new = Engine(self.index, self.base_rules | {rule}, self.page_size)
        qs = sorted(set().union(*(self.by_word.get(w, set()) for w in affected_words(rule))))
        qs = [q for q in qs if new.search(q) != self.base.search(q)]
        n_aff = sum(self.queries[q] for q in qs)
        if not qs:
            return Verdict(rule, 0, 0.0, 0.0, 0.0, False)
        kappa = self.carry_over(rule)
        draws = int(self.cfg["bootstrap"])
        exam = self.model.exam
        diffs = np.zeros((draws, len(qs)))
        means = np.zeros(len(qs))
        for j, q in enumerate(qs):
            old, nw = self.base.search(q), new.search(q)
            docs = sorted(set(old) | set(nw))
            q2 = swap(q, rule)
            ab = np.array([self.params(q, q2, d, kappa) for d in docs])
            theta = self.rng.beta(ab[:, 0], ab[:, 1], size=(draws, len(docs)))
            mean = ab[:, 0] / ab.sum(axis=1)
            pos = {d: i for i, d in enumerate(docs)}
            io, inew = [pos[d] for d in old], [pos[d] for d in nw]
            diffs[:, j] = theta[:, inew] @ exam[: len(inew)] - theta[:, io] @ exam[: len(io)]
            means[j] = mean[inew] @ exam[: len(inew)] - mean[io] @ exam[: len(io)]
        counts = np.array([self.queries[q] for q in qs], dtype=float)
        resampled = self.rng.multinomial(n_aff, counts / counts.sum(), size=draws)
        per_1k = 1000.0 / self.total
        totals = (resampled * diffs).sum(axis=1) * per_1k
        gain = float((counts * means).sum() * per_1k)
        a = float(self.cfg["alpha"])
        lo, hi = float(np.quantile(totals, a / 2)), float(np.quantile(totals, 1 - a / 2))
        ships = lo > 0 and gain >= float(self.cfg["min_gain_per_1k"])
        return Verdict(rule, n_aff, gain, lo, hi, ships)
