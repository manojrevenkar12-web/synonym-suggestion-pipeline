"""Features of a candidate pair, from logs and the catalog only.

The pair is oriented so that `a` is the word shoppers move away from more often. The features
describe behaviour around the swap, never the words themselves, so a model trained on one store's
pairs applies to another store's.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

import numpy as np

from ssp.engine import Index
from ssp.pipeline.mining import Candidate, WordStats

FEATURES = [
    "log_rewrites",
    "asymmetry",
    "log_users",
    "zero_a",
    "zero_b",
    "df_a",
    "df_b",
    "catalog_lacks_a",
    "catalog_lacks_b",
    "share_a",
    "share_b",
    "clicked_before_ab",
    "clicked_after_ab",
    "clicked_before_ba",
    "clicked_after_ba",
    "zero_before_ab",
    "zero_before_ba",
    "cooccur",
    "spelling_similarity",
]

CLASSES = ["none", "two_way", "one_way_ab", "one_way_ba"]


@dataclass
class Row:
    a: str
    b: str
    n_ab: int
    n_ba: int
    users: int
    confidence: float
    x: np.ndarray


def _share(rws: list[Any], pred) -> float:
    return sum(1 for r in rws if pred(r)) / len(rws) if rws else 0.0


def featurise(c: Candidate, stats: dict[str, WordStats], index: Index, prior: float) -> Row:
    xy, yx = c.rewrites["xy"], c.rewrites["yx"]
    a, b, ab, ba = (c.x, c.y, xy, yx) if len(xy) >= len(yx) else (c.y, c.x, yx, xy)
    sa, sb = stats.get(a, WordStats()), stats.get(b, WordStats())
    n = len(ab) + len(ba)
    co = len(index.postings.get(a, set()) & index.postings.get(b, set()))
    values = {
        "log_rewrites": math.log1p(n),
        "asymmetry": (len(ab) - len(ba)) / n,
        "log_users": math.log1p(len(c.users)),
        "zero_a": sa.zero / max(sa.searches, 1),
        "zero_b": sb.zero / max(sb.searches, 1),
        "df_a": math.log1p(index.df(a)),
        "df_b": math.log1p(index.df(b)),
        "catalog_lacks_a": float(index.df(a) == 0),
        "catalog_lacks_b": float(index.df(b) == 0),
        "share_a": len(ab) / max(sa.searches, 1),
        "share_b": len(ba) / max(sb.searches, 1),
        "clicked_before_ab": _share(ab, lambda r: bool(r.before.clicks)),
        "clicked_after_ab": _share(ab, lambda r: bool(r.after.clicks)),
        "clicked_before_ba": _share(ba, lambda r: bool(r.before.clicks)),
        "clicked_after_ba": _share(ba, lambda r: bool(r.after.clicks)),
        "zero_before_ab": _share(ab, lambda r: not r.before.results),
        "zero_before_ba": _share(ba, lambda r: not r.before.results),
        "cooccur": math.log1p(co),
        "spelling_similarity": SequenceMatcher(None, a, b).ratio(),
    }
    confidence = n / (sa.searches + sb.searches + prior)
    return Row(a, b, len(ab), len(ba), len(c.users), confidence, np.array([values[f] for f in FEATURES]))


def label(truth: str) -> str:
    """Map a true relation (from a's side) to the classifier's classes."""
    return truth if truth in CLASSES else "none"
