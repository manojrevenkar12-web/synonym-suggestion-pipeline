"""A keyword search engine with synonym rules, the same semantics the Go service serves.

Every query word must match (AND). A word matches its own postings and those of its synonyms:
- two_way a <=> b: searching either matches both, as an exact match;
- one_way a => b: searching a also matches b, as an exact match; searching b does not match a;
- alt_correction a <-> b: either matches the other, but as a non-exact match, so those results rank
  after every result that matches exactly.
Results rank by the number of exactly matched words, then by popularity.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

RULE_KINDS = ("two_way", "one_way", "alt_correction")


@dataclass(frozen=True, order=True)
class Rule:
    kind: str
    a: str
    b: str

    def __post_init__(self) -> None:
        if self.kind not in RULE_KINDS:
            raise ValueError(f"unknown rule kind {self.kind}")
        if self.a == self.b:
            raise ValueError("a synonym needs two different words")

    def as_dict(self) -> dict[str, str]:
        return {"kind": self.kind, "a": self.a, "b": self.b}


@dataclass(frozen=True)
class Product:
    id: int
    tokens: frozenset[str]
    title: str
    popularity: float
    price: float


def expansions(rules: frozenset[Rule] | tuple[Rule, ...]) -> dict[str, list[tuple[str, bool]]]:
    """word -> [(word it also matches, exact?)]."""
    out: dict[str, list[tuple[str, bool]]] = defaultdict(list)
    for r in rules:
        if r.kind == "two_way":
            out[r.a].append((r.b, True))
            out[r.b].append((r.a, True))
        elif r.kind == "one_way":
            out[r.a].append((r.b, True))
        else:
            out[r.a].append((r.b, False))
            out[r.b].append((r.a, False))
    return dict(out)


class Index:
    def __init__(self, products: list[Product]) -> None:
        self.products = {p.id: p for p in products}
        self.postings: dict[str, set[int]] = defaultdict(set)
        for p in products:
            for t in p.tokens:
                self.postings[t].add(p.id)
        self.vocabulary = set(self.postings)

    def df(self, word: str) -> int:
        return len(self.postings.get(word, ()))


class Engine:
    """Search with one fixed rule set; results are cached per query string."""

    def __init__(self, index: Index, rules: frozenset[Rule] = frozenset(), page_size: int = 10) -> None:
        self.index = index
        self.rules = frozenset(rules)
        self.page_size = page_size
        self.expand = expansions(self.rules)
        self._cache: dict[str, tuple[int, ...]] = {}

    def search(self, query: str) -> tuple[int, ...]:
        hit = self._cache.get(query)
        if hit is not None:
            return hit
        words = query.split()
        exact_count: dict[int, int] = defaultdict(int)
        matched: set[int] | None = None
        for w in words:
            exact = set(self.index.postings.get(w, ()))
            alt: set[int] = set()
            for other, is_exact in self.expand.get(w, ()):
                docs = self.index.postings.get(other, set())
                if is_exact:
                    exact |= docs
                else:
                    alt |= docs
            alt -= exact
            here = exact | alt
            matched = here if matched is None else matched & here
            for d in exact:
                exact_count[d] += 1
            if not matched:
                break
        if not matched:
            self._cache[query] = ()
            return ()
        products = self.index.products
        ranked = sorted(matched, key=lambda d: (-exact_count[d], -products[d].popularity, d))
        result = tuple(ranked[: self.page_size])
        self._cache[query] = result
        return result
