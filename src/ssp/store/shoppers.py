"""Shoppers searching a store: what they type, what they click, when they rewrite, what they buy.

Every draw is keyed by (store, phase, session, step), so a session plays out identically under two
synonym sets until the results it sees differ. That makes designs comparable session by session.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ssp import config
from ssp.engine import Engine, Rule
from ssp.lib.rng import stream
from ssp.store.catalog import Relation, Store

MAX_STEPS = 3


@dataclass(frozen=True)
class SearchEvent:
    """One logged search: all a search platform records."""

    user: str
    t: float
    query: str
    results: tuple[int, ...]
    clicks: tuple[tuple[int, int], ...]  # (rank, product)
    purchases: tuple[tuple[int, float], ...]  # (product, price)


@dataclass
class Outcome:
    sessions: int = 0
    searches: int = 0
    zero_results: int = 0
    satisfied: int = 0  # a relevant click anywhere in the session
    first_query_satisfied: int = 0  # found it without rewriting
    purchases: int = 0
    revenue: float = 0.0
    top3_shown: int = 0
    top3_irrelevant: int = 0  # results shown in the top 3 that do not match what was asked for
    by_kind: dict[str, dict[str, float]] = field(default_factory=dict)

    def add_kind(self, kind: str, satisfied: bool, revenue: float) -> None:
        k = self.by_kind.setdefault(kind, {"sessions": 0, "satisfied": 0, "revenue": 0.0})
        k["sessions"] += 1
        k["satisfied"] += int(satisfied)
        k["revenue"] += revenue

    def as_dict(self) -> dict[str, Any]:
        d = dict(self.__dict__)
        d["revenue"] = round(self.revenue, 2)
        return d


def demand(store: Store) -> tuple[list[Relation], np.ndarray]:
    rng = stream(store.seed, "demand", store.replicate)
    weights = rng.lognormal(0, 0.8, len(store.relations))
    return store.relations, weights / weights.sum()


def simulate(store: Store, rules: frozenset[Rule], phase: str, sessions: int) -> tuple[list[SearchEvent], Outcome]:
    cfg = config.store()
    sh = {**cfg["shoppers"], **store.habits}
    colours = cfg["catalog"]["colours"]
    engine = Engine(store.index, rules, cfg["engine"]["page_size"])
    relations, weights = demand(store)
    cum = np.cumsum(weights)
    term_of, colour_of = store.product_term, store.product_colour
    products = store.index.products
    events: list[SearchEvent] = []
    out = Outcome()
    exam = np.array([sh["examine_decay"] ** r for r in range(cfg["engine"]["page_size"])])

    for i in range(sessions):
        r0 = stream(store.seed, phase, store.replicate, i)
        rel = relations[int(np.searchsorted(cum, r0.random()))]
        colour = colours[int(r0.integers(len(colours)))] if r0.random() < sh["modifier_rate"] else None
        if rel.kind == "two_way":
            word = rel.a if r0.random() < sh["catalog_word_share"] else rel.b
            wanted = {rel.a}
            other = rel.b if word == rel.a else rel.a
        elif rel.kind == "one_way":
            specific = r0.random() < sh["specific_intent_share"]
            word, wanted, other = (rel.b, {rel.b}, rel.a) if specific else (rel.a, {rel.a, rel.b}, rel.b)
        else:
            word = rel.a if r0.random() < 0.5 else rel.b
            wanted = {word}
            other = rel.b if word == rel.a else rel.a
        user = f"u{phase[0]}{i}"
        t = float(i) * 400.0
        satisfied = False
        first_ok = False
        revenue = 0.0
        out.sessions += 1
        for step in range(MAX_STEPS):
            rs = stream(store.seed, phase, store.replicate, i, step)
            u_exam, u_click, u_buy = rs.random(len(exam)), rs.random(len(exam)), rs.random(len(exam))
            u_next, u_noise = rs.random(), rs.random()
            query = f"{colour} {word}" if colour else word
            results = engine.search(query)
            out.searches += 1
            if not results:
                out.zero_results += 1

            def relevant(pid: int, wanted: set[str] = wanted, colour: str | None = colour) -> bool:
                return term_of[pid] in wanted and (colour is None or colour_of[pid] == colour)

            for pid in results[:3]:
                out.top3_shown += 1
                out.top3_irrelevant += not relevant(pid)
            clicks, buys = [], []
            ok = False
            for rank, pid in enumerate(results):
                if u_exam[rank] >= exam[rank]:
                    continue
                rel_here = relevant(pid)
                if u_click[rank] < (sh["click_relevant"] if rel_here else sh["click_irrelevant"]):
                    clicks.append((rank, pid))
                    if rel_here:
                        ok = True
                        if u_buy[rank] < sh["purchase_after_relevant_click"]:
                            buys.append((pid, products[pid].price))
            events.append(SearchEvent(user, t, query, results, tuple(clicks), tuple(buys)))
            satisfied |= ok
            if step == 0:
                first_ok = ok
            for _, price in buys:
                out.purchases += 1
                revenue += price
            # What the shopper does next.
            lo, hi = sh["rewrite_seconds"]
            t += lo + (hi - lo) * rs.random()
            if u_noise < sh["random_rewrite"]:
                word = store.words[int(rs.integers(len(store.words)))]
                continue
            if not ok and u_next < sh["rewrite_when_unhappy"]:
                word, other = other, word
                continue
            if ok and rel.kind == "substitute" and u_next < sh["comparison_rewrite"]:
                # Comparing: now they want to see the alternative.
                word, other = other, word
                wanted = {word}
                continue
            break
        out.satisfied += int(satisfied)
        out.first_query_satisfied += int(first_ok)
        out.revenue += revenue
        out.add_kind(rel.kind, satisfied, revenue)
    return events, out
