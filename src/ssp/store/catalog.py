"""A simulated store: which word pairs it carries, how they truly relate, and its catalog."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ssp import config
from ssp.engine import Index, Product
from ssp.lib.rng import stream


@dataclass(frozen=True)
class Relation:
    kind: str  # two_way | one_way | substitute
    a: str  # two_way: the catalog's word; one_way: the broad word; substitute: either
    b: str  # two_way: the shoppers' other word; one_way: the specific word


@dataclass
class Store:
    split: str
    replicate: int
    seed: int
    relations: list[Relation]
    index: Index
    product_term: dict[int, str]  # product -> the word it is sold under
    product_colour: dict[int, str]
    words: list[str] = field(default_factory=list)
    habits: dict[str, float] = field(default_factory=dict)  # this store's shopper behaviour

    def relation_of(self, x: str, y: str) -> Relation | None:
        for r in self.relations:
            if {r.a, r.b} == {x, y}:
                return r
        return None

    def truth_label(self, x: str, y: str) -> str:
        """The relation from x's side: two_way, one_way_xy (x => y), one_way_yx, substitute, unrelated."""
        r = self.relation_of(x, y)
        if r is None:
            return "unrelated"
        if r.kind == "one_way":
            return "one_way_ab" if r.a == x else "one_way_ba"
        return r.kind


def build_store(split: str, replicate: int) -> Store:
    cfg = config.store()
    seed = int(cfg["splits"][split]["seed"])
    rng = stream(seed, "store", replicate)
    used: set[str] = set()
    relations: list[Relation] = []
    for kind in ("two_way", "one_way", "substitute"):
        pool = [tuple(p) for p in cfg["relations"][kind]]
        order = rng.permutation(len(pool))
        taken = 0
        for i in order:
            x, y = pool[int(i)]
            if x in used or y in used:
                continue
            if kind == "substitute" and rng.random() < 0.5:
                x, y = y, x
            relations.append(Relation(kind, x, y))
            used |= {x, y}
            taken += 1
            if taken == cfg["per_store"][kind]:
                break

    cat = cfg["catalog"]
    lo, hi = cat["products_per_term"]
    products: list[Product] = []
    term_of: dict[int, str] = {}
    colour_of: dict[int, str] = {}
    pid = 0

    def add(term: str, extra_tokens: tuple[str, ...] = ()) -> None:
        nonlocal pid
        r = stream(seed, "product", replicate, pid)
        colour = cat["colours"][int(r.integers(len(cat["colours"])))]
        extra = cat["extras"][int(r.integers(len(cat["extras"])))]
        tokens = frozenset({colour, extra, term, *extra_tokens})
        title = " ".join([extra, colour, *extra_tokens, term])
        pmin, pmax = cat["price"]
        products.append(Product(pid, tokens, title, float(r.lognormal(0, 1)), round(float(r.uniform(pmin, pmax)), 2)))
        term_of[pid] = term
        colour_of[pid] = colour
        pid += 1

    for rel in relations:
        r = stream(seed, "counts", replicate, rel.a, rel.b)
        if rel.kind == "two_way":
            # The catalog mostly uses its own word; some titles also carry the shoppers' word.
            share = float(r.uniform(*cat["other_word_in_title"]))
            for _ in range(int(r.integers(lo, hi + 1))):
                add(rel.a, (rel.b,) if r.random() < share else ())
        elif rel.kind == "one_way":
            for _ in range(int(r.integers(lo, hi + 1))):
                add(rel.a)
            for _ in range(int(r.integers(lo, hi + 1))):
                broad = r.random() < cat["broad_word_in_specific_title"]
                add(rel.b, (rel.a,) if broad else ())
        else:
            for w in (rel.a, rel.b):
                for _ in range(int(r.integers(lo, hi + 1))):
                    add(w)
    words = sorted({w for rel in relations for w in (rel.a, rel.b)})
    hr = stream(seed, "habits", replicate)
    habits = {k: float(hr.uniform(lo_, hi_)) for k, (lo_, hi_) in cfg["store_variation"].items()}
    return Store(split, replicate, seed, relations, Index(products), term_of, colour_of, words, habits)


def describe(store: Store) -> dict[str, Any]:
    return {
        "relations": [r.__dict__ for r in store.relations],
        "products": len(store.index.products),
    }
