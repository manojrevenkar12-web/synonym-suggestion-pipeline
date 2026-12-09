"""Today's process: a merchant reads the top suggestions and accepts, retypes or declines them.

The merchant knows their catalog (the true relation) but works from a two-way default, so they
often accept a broad-to-specific pair as two-way and sometimes accept a competitor brand.
"""

from __future__ import annotations

from typing import Any

from ssp.engine import Rule
from ssp.lib.rng import uniform
from ssp.pipeline.features import Row
from ssp.store.catalog import Store


def merchant(store: Store, cfg: dict[str, Any]):
    accept = cfg["review"]["accept"]

    def review(row: Row) -> Rule | None:
        rel = store.relation_of(row.a, row.b)
        kind = rel.kind if rel else "unrelated"
        u = uniform(store.seed, "merchant", store.replicate, row.a, row.b)
        acc = 0.0
        for action, p in accept[kind].items():
            acc += p
            if u < acc:
                if action == "two_way":
                    return Rule("two_way", row.a, row.b)
                if action == "one_way" and rel is not None:
                    return Rule("one_way", rel.a, rel.b)
                return None
        return None

    return review
