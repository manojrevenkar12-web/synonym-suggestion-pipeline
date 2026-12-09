"""Claims are written before the held-out run, then checked against it exactly once.

A claim is a comparison of two terms. A term is a number, a path into the results (for example
`design.platform.wrong` or `cmp.manual_review.revenue_per_1k.lo`), or a path times a number.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

from ssp import config

_CMP = re.compile(r"^(.+?)\s*(<=|>=|==|<|>)\s*(.+)$")


@dataclass(frozen=True)
class ClaimResult:
    id: str
    text: str
    check: str
    holds: bool
    lhs: float
    rhs: float


def _lookup(results: dict[str, Any], path: str) -> float:
    head, *rest = path.split(".")
    if head == "design":
        node: Any = next(d for d in results["designs"] if d["name"] == rest[0])
        rest = rest[1:]
    elif head == "cmp":
        node = results["comparisons"][rest[0]]
        rest = rest[1:]
    elif head == "captured":
        node = results["oracle_gain_captured"]
    else:
        raise KeyError(f"unknown root {head} in {path}")
    for part in rest:
        node = node[part]
    return float(node)


def _term(results: dict[str, Any], text: str) -> float:
    value = 1.0
    for factor in (f.strip() for f in text.split("*")):
        try:
            value *= float(factor)
        except ValueError:
            value *= _lookup(results, factor)
    return value


def evaluate(results: dict[str, Any], claims: list[dict[str, str]] | None = None) -> list[ClaimResult]:
    claims = claims if claims is not None else config.load("claims")["claims"]
    out = []
    for c in claims:
        m = _CMP.match(c["check"])
        if not m:
            raise ValueError(f"bad check in {c['id']}")
        lhs, op, rhs = _term(results, m.group(1)), m.group(2), _term(results, m.group(3))
        holds = {"<=": lhs <= rhs, ">=": lhs >= rhs, "==": lhs == rhs, "<": lhs < rhs, ">": lhs > rhs}[op]
        out.append(ClaimResult(c["id"], c["text"], c["check"], bool(holds), lhs, rhs))
    return out


def as_dicts(results: list[ClaimResult]) -> list[dict[str, Any]]:
    return [asdict(r) for r in results]
