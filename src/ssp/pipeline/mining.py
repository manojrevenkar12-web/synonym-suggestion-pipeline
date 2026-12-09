"""Mine synonym candidates from search logs: pairs of words shoppers swap when they rewrite a query.

A rewrite is the next search by the same user within `session_gap_seconds` that differs from the
previous one in exactly one word. For every pair of swapped words the miner keeps directional
counts and what happened around the swap (were there results, did they click before or after).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from itertools import pairwise
from typing import Any, Protocol


class Event(Protocol):
    user: str
    t: float
    query: str
    results: tuple[int, ...]
    clicks: tuple[tuple[int, int], ...]
    purchases: tuple[tuple[int, float], ...]


@dataclass
class Rewrite:
    before: Any
    after: Any
    a: str  # the word that was replaced
    b: str  # the word that replaced it


@dataclass
class WordStats:
    searches: int = 0
    zero: int = 0
    clicks: int = 0


@dataclass
class Candidate:
    x: str
    y: str
    rewrites: dict[str, list[Rewrite]] = field(default_factory=lambda: {"xy": [], "yx": []})
    users: set[str] = field(default_factory=set)

    @property
    def n(self) -> int:
        return len(self.rewrites["xy"]) + len(self.rewrites["yx"])


def rewrites(events: list[Event], gap: float) -> list[Rewrite]:
    by_user: dict[str, list[Event]] = defaultdict(list)
    for e in events:
        by_user[e.user].append(e)
    out = []
    for evs in by_user.values():
        evs.sort(key=lambda e: e.t)
        for prev, cur in pairwise(evs):
            if cur.t - prev.t > gap:
                continue
            p, c = prev.query.split(), cur.query.split()
            if len(p) != len(c):
                continue
            diff = [(a, b) for a, b in zip(p, c, strict=True) if a != b]
            if len(diff) == 1:
                a, b = diff[0]
                out.append(Rewrite(prev, cur, a, b))
    return out


def word_stats(events: list[Event]) -> dict[str, WordStats]:
    stats: dict[str, WordStats] = defaultdict(WordStats)
    for e in events:
        for w in set(e.query.split()):
            s = stats[w]
            s.searches += 1
            s.zero += not e.results
            s.clicks += len(e.clicks)
    return stats


def mine(events: list[Event], cfg: dict[str, Any]) -> list[Candidate]:
    m = cfg["mining"]
    cands: dict[tuple[str, str], Candidate] = {}
    for rw in rewrites(events, m["session_gap_seconds"]):
        if SequenceMatcher(None, rw.a, rw.b).ratio() > m["max_edit_similarity"]:
            continue  # a spelling fix, not a synonym
        x, y = sorted((rw.a, rw.b))
        c = cands.setdefault((x, y), Candidate(x, y))
        c.rewrites["xy" if rw.a == x else "yx"].append(rw)
        c.users.add(rw.before.user)
    return [c for c in cands.values() if c.n >= m["min_rewrites"] and len(c.users) >= m["min_users"]]
