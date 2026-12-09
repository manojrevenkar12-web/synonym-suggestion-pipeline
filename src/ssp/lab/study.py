"""Run every design on every store of a split, then summarise and compare them.

Stores are independent (different word pairs, catalogs and shopper habits). Designs within a store
share every shopper draw, so differences are paired by store. On dev, each store's type classifier is
trained on the other dev stores; on held-out, it is trained on all dev stores.
"""

from __future__ import annotations

import os
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from typing import Any

import numpy as np

from ssp import config
from ssp.lab.run import DesignResult, learn, run_store
from ssp.lib.stats import bootstrap_mean
from ssp.pipeline.classifier import TypeModel, train


def _rows(args: tuple[str, int]) -> tuple[np.ndarray, list[str]]:
    split, rep = args
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    learned = learn(split, rep)
    X = np.array([r.x for r in learned.rows])
    return X, learned.labels


def _store(args: tuple[str, int, TypeModel, list[str]]) -> dict[str, DesignResult]:
    split, rep, model, designs = args
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    return run_store(learn(split, rep), model, designs)


def _pool(workers: int):
    return ProcessPoolExecutor(max_workers=workers) if workers > 1 else None


def _map(fn, tasks, workers):
    pool = _pool(workers)
    if pool is None:
        return [fn(t) for t in tasks]
    with pool:
        return list(pool.map(fn, tasks))


def run_study(split: str, stores: int | None = None, workers: int | None = None) -> dict[str, Any]:
    scfg, pcfg = config.store(), config.pipeline()
    n = stores or int(scfg["splits"][split]["stores"])
    workers = workers or max(1, min(os.cpu_count() or 1, n))
    names = list(pcfg["designs"])
    n_dev = int(scfg["splits"]["dev"]["stores"]) if split != "dev" else n
    dev_rows = _map(_rows, [("dev", i) for i in range(n_dev)], workers)
    models: list[TypeModel] = []
    for i in range(n):
        parts = [r for j, r in enumerate(dev_rows) if j != i] if split == "dev" else dev_rows
        X = np.vstack([p[0] for p in parts if len(p[0])])
        y = [lab for p in parts for lab in p[1]]
        models.append(train(X, y, pcfg, seed=i))
    results = _map(_store, [(split, i, models[i], names) for i in range(n)], workers)
    return summarise(split, results, names, dev_rows)


def _metrics(r: DesignResult) -> dict[str, float]:
    o = r.outcome
    return {
        "satisfied": o.satisfied / o.sessions,
        "first_query": o.first_query_satisfied / o.sessions,
        "zero_results": o.zero_results / o.searches,
        "conversion": o.purchases / o.sessions,
        "revenue_per_1k": 1000 * o.revenue / o.sessions,
        "searches_per_session": o.searches / o.sessions,
        "top3_irrelevant": o.top3_irrelevant / max(o.top3_shown, 1),
        "rules": len(r.rules),
        "right": r.right,
        "acceptable": r.acceptable,
        "wrong": r.wrong,
        "missed": r.missed,
        "review_minutes": r.review_minutes,
    }


def summarise(
    split: str, results: list[dict[str, DesignResult]], names: list[str], dev_rows: list[tuple[np.ndarray, list[str]]]
) -> dict[str, Any]:
    pcfg = config.pipeline()
    proposed, baseline = pcfg["proposed"], pcfg["baseline"]
    per = {d: [_metrics(res[d]) for res in results] for d in names}
    designs = []
    for d in names:
        rows = per[d]
        keys = rows[0].keys()
        summary: dict[str, Any] = {"name": d, "label": pcfg["designs"][d]["label"], "stores": len(rows)}
        for k in keys:
            vals = np.array([r[k] for r in rows], dtype=float)
            summary[k] = (
                bootstrap_mean(vals).as_dict()
                if k in ("revenue_per_1k", "satisfied", "zero_results")
                else float(vals.sum() if k in ("right", "acceptable", "wrong", "missed") else vals.mean())
            )
        designs.append(summary)

    comparisons = {}
    for d in names:
        if d == proposed:
            continue
        a, b = per[proposed], per[d]
        comparisons[d] = {
            k: bootstrap_mean(np.array([x[k] - y[k] for x, y in zip(a, b, strict=True)])).as_dict()
            for k in ("revenue_per_1k", "satisfied", "first_query", "zero_results", "top3_irrelevant", "wrong")
        }

    none, oracle = per["no_synonyms"], per["oracle"]
    captured = np.array(
        [
            (p["revenue_per_1k"] - n0["revenue_per_1k"]) / max(o["revenue_per_1k"] - n0["revenue_per_1k"], 1e-9)
            for p, n0, o in zip(per[proposed], none, oracle, strict=True)
        ]
    )
    by_kind: dict[str, dict[str, float]] = {}
    for d in (baseline, proposed, "no_synonyms", "oracle"):
        acc: dict[str, list[float]] = defaultdict(list)
        for res in results:
            for kind, k in res[d].outcome.by_kind.items():
                acc[kind].append(k["satisfied"] / max(k["sessions"], 1))
        by_kind[d] = {k: float(np.mean(v)) for k, v in acc.items()}

    first = results[0]
    training = {
        "stores": len(dev_rows),
        "candidates": int(sum(len(r[1]) for r in dev_rows)),
        "by_label": {
            lab: int(sum(r[1].count(lab) for r in dev_rows)) for lab in sorted({x for r in dev_rows for x in r[1]})
        },
    }
    return {
        "split": split,
        "seed": int(config.store()["splits"][split]["seed"]),
        "stores": len(results),
        "sessions_per_store": int(config.store()["traffic"]["eval_sessions"]),
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "designs": designs,
        "comparisons": comparisons,
        "oracle_gain_captured": bootstrap_mean(captured).as_dict(),
        "satisfied_by_kind": by_kind,
        "training": training,
        "decisions": first[proposed].decisions,
        "rules": {d: first[d].rules for d in (baseline, proposed, "typed", "oracle")},
    }
