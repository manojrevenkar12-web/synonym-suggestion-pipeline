"""Writes what the Go service needs from Python: one store's catalog, the shipped synonym set and parity vectors.

The vectors are queries with the Python engine's results under a rule set that uses all three rule kinds,
so the Go tests can prove both engines return the same products in the same order.
"""

from __future__ import annotations

import json
from pathlib import Path

from ssp import config
from ssp.config import repo_path
from ssp.engine import Engine, Rule
from ssp.lab.run import oracle_rules
from ssp.store.catalog import Store, build_store


def _shipped(store: Store) -> list[dict[str, str]]:
    """The pipeline's set for dev store 0 when the study has run; the true set otherwise."""
    dev = repo_path("results", "dev.json")
    if dev.exists():
        rules = json.loads(dev.read_text())["rules"].get(config.pipeline()["proposed"])
        if rules is not None:
            return rules
    return [r.as_dict() for r in sorted(oracle_rules(store))]


def _parity_rules(store: Store) -> frozenset[Rule]:
    rules = set(oracle_rules(store))
    for rel in store.relations:
        if rel.kind == "substitute":
            rules.add(Rule("alt_correction", rel.a, rel.b))
    return frozenset(rules)


def _queries(store: Store) -> list[str]:
    qs: list[str] = []
    colours = sorted(set(store.product_colour.values()))
    for i, rel in enumerate(store.relations):
        for w in (rel.a, rel.b):
            qs.append(w)
            qs.append(f"{colours[i % len(colours)]} {w}")
    qs += ["", "zzznothing", f"{store.relations[0].a} {store.relations[1].a}"]
    return qs


def export(out: str = "service/testdata") -> str:
    store = build_store("dev", 0)
    page = int(config.store()["engine"]["page_size"])
    target = Path(out) if Path(out).is_absolute() else repo_path(out)
    target.mkdir(parents=True, exist_ok=True)
    products = [
        {"id": p.id, "title": p.title, "tokens": sorted(p.tokens), "popularity": round(p.popularity, 6)}
        for p in sorted(store.index.products.values(), key=lambda p: p.id)
    ]
    # Rounded popularity is what both engines rank on, so ties break the same way.
    for p in products:
        store.index.products[p["id"]] = store.index.products[p["id"]].__class__(
            p["id"], frozenset(p["tokens"]), p["title"], p["popularity"], store.index.products[p["id"]].price
        )
    rules = _parity_rules(store)
    engine = Engine(store.index, rules, page)
    vectors = [{"query": q, "results": list(engine.search(q))} for q in _queries(store)]
    (target / "catalog.json").write_text(json.dumps({"page_size": page, "products": products}, indent=0))
    (target / "rules.json").write_text(json.dumps({"store": "dev-0", "rules": _shipped(store)}, indent=1))
    (target / "parity.json").write_text(
        json.dumps({"rules": [r.as_dict() for r in sorted(rules)], "vectors": vectors}, indent=0)
    )
    return f"{len(products)} products, {len(vectors)} parity queries -> {target}"
