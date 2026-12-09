"""Builds README.md and docs/charts from the results. Edit docs/README.template.md, not README.md."""

from __future__ import annotations

import json
import re
from typing import Any

from ssp import config
from ssp.config import repo_path
from ssp.lab import charts


def _load(name: str) -> Any:
    p = repo_path("results", name)
    return json.loads(p.read_text()) if p.exists() else None


def eur(v: float) -> str:
    sign = "−" if v < 0 else ""
    return f"{sign}€{abs(v):,.0f}"


def pct(v: float, digits: int = 1) -> str:
    return f"{100 * v:.{digits}f}%"


def pts(v: float) -> str:
    return f"{100 * v:+.1f} points".replace("-", "−")


def interval(iv: dict[str, float], fmt) -> str:
    return f"{fmt(iv['mean'])} (95% interval {fmt(iv['lo'])} to {fmt(iv['hi'])})"


def design_table(r: dict[str, Any], proposed: str) -> str:
    head = (
        "| Design | Revenue per 1,000 sessions | Sessions that found it | Searches with no results | "
        "Rules shipped per store | Right / acceptable / wrong | True pairs left out | Merchant minutes a month |\n"
        "|---|---:|---:|---:|---:|---:|---:|---:|"
    )
    rows = []
    for d in r["designs"]:
        name = f"**{d['label']}**" if d["name"] == proposed else d["label"]
        rows.append(
            f"| {name} | {eur(d['revenue_per_1k']['mean'])} | {pct(d['satisfied']['mean'])} | "
            f"{pct(d['zero_results']['mean'])} | {d['rules']:.1f} | {d['right']:.0f} / {d['acceptable']:.0f} / "
            f"{d['wrong']:.0f} | {d['missed']:.0f} | {d['review_minutes']:.1f} |"
        )
    return "\n".join([head, *rows])


def kind_table(r: dict[str, Any]) -> str:
    labels = {d["name"]: d["label"] for d in r["designs"]}
    by = r["satisfied_by_kind"]
    order = ["no_synonyms", config.pipeline()["baseline"], config.pipeline()["proposed"], "oracle"]
    names = {
        "two_way": "Same thing, different word (sofa / couch)",
        "one_way": "Broad and specific (jacket / parka)",
        "substitute": "Alternatives (nike / adidas)",
    }
    head = "| Shoppers searching for | " + " | ".join(labels[o] for o in order) + " |\n|---|" + "---:|" * len(order)
    rows = [
        f"| {names[k]} | " + " | ".join(pct(by[o].get(k, float("nan"))) for o in order) + " |"
        for k in ("two_way", "one_way", "substitute")
    ]
    return "\n".join([head, *rows])


def _truth(d: dict[str, Any]) -> str:
    t, a, b = d["truth"], d["a"], d["b"]
    if t == "one_way_ab":
        return f"broad ⇒ specific ({a} ⇒ {b})"
    if t == "one_way_ba":
        return f"broad ⇒ specific ({b} ⇒ {a})"
    return {"two_way": "same thing", "substitute": "alternatives", "unrelated": "unrelated"}.get(t, t)


def _guess(name: str, a: str, b: str) -> str:
    return {
        "none": "not a synonym",
        "two_way": "two-way",
        "one_way_ab": f"one-way {a} ⇒ {b}",
        "one_way_ba": f"one-way {b} ⇒ {a}",
    }.get(name, name)


def _rule(r: dict[str, str]) -> str:
    if r["kind"] == "two_way":
        return "two-way"
    if r["kind"] == "one_way":
        return f"one-way {r['a']} ⇒ {r['b']}"
    return "alternative"


def _num(v: float) -> str:
    return f"{v:+.2f}".replace("-", "−")


def decision_table(r: dict[str, Any], per_kind: int = 4) -> str:
    rows = sorted(
        r.get("decisions", []), key=lambda d: (d["truth"].startswith("one_way"), d["truth"], -d["confidence"])
    )
    seen: dict[str, int] = {}
    keep = []
    for d in rows:
        group = "one_way" if d["truth"].startswith("one_way") else d["truth"]
        if seen.get(group, 0) < per_kind:
            keep.append(d)
            seen[group] = seen.get(group, 0) + 1
    head = (
        "| Pair | True relation | Classifier's best guess | Rules replayed: gain (90% low end) | Shipped |\n"
        "|---|---|---|---|---|"
    )
    out = []
    for d in keep:
        guess = max(d["probabilities"], key=d["probabilities"].get)
        tried = "; ".join(f"{_rule(t['rule'])} {_num(t['gain_per_1k'])} ({_num(t['lower'])})" for t in d["tried"])
        shipped = _rule(d["shipped"]) if d["shipped"] else "nothing"
        out.append(
            f"| {d['a']} / {d['b']} | {_truth(d)} | {_guess(guess, d['a'], d['b'])} "
            f"({d['probabilities'][guess]:.2f}) | {tried or 'not replayed'} | {shipped} |"
        )
    return "\n".join([head, *out])


def claims_table(claims: list[dict[str, Any]] | None) -> str:
    if not claims:
        return "_The held-out run has not happened yet._"
    rows = []
    for c in claims:
        op = (re.search(r"(<=|>=|==|<|>)", c["check"]) or [None, "?"])[1].replace("<=", "≤").replace(">=", "≥")
        rows.append(
            f"| {'holds' if c['holds'] else '**fails**'} | {c['text']} | `{c['check']}` | "
            f"{c['lhs']:.4g} {op} {c['rhs']:.4g} |"
        )
    held = sum(c["holds"] for c in claims)
    return "\n".join(
        [
            f"**{held} of {len(claims)} pre-registered claims hold on the held-out stores.**",
            "",
            "| | Claim | Check | Both sides, measured |",
            "|---|---|---|---:|",
            *rows,
        ]
    )


def variables(r: dict[str, Any], dev: dict[str, Any] | None, claims: list[dict[str, Any]] | None) -> dict[str, str]:
    pc = config.pipeline()
    proposed, baseline = pc["proposed"], pc["baseline"]
    ds = {d["name"]: d for d in r["designs"]}
    p, b, n0, o, t = ds[proposed], ds[baseline], ds["no_synonyms"], ds["oracle"], ds["typed"]
    cmp = r["comparisons"]
    sc = config.store()["per_store"]
    v = {
        "split_label": "held-out" if r["split"] == "heldout" else r["split"],
        "stores": str(r["stores"]),
        "sessions": f"{r['sessions_per_store']:,}",
        "pairs": str(sc["two_way"] + sc["one_way"] + sc["substitute"]),
        "n_two_way": str(sc["two_way"]),
        "n_one_way": str(sc["one_way"]),
        "n_substitute": str(sc["substitute"]),
        "design_table": design_table(r, proposed),
        "kind_table": kind_table(r),
        "decision_table": decision_table(r),
        "claims_table": claims_table(claims),
        "p_rev": eur(p["revenue_per_1k"]["mean"]),
        "b_rev": eur(b["revenue_per_1k"]["mean"]),
        "none_rev": eur(n0["revenue_per_1k"]["mean"]),
        "oracle_rev": eur(o["revenue_per_1k"]["mean"]),
        "p_sat": pct(p["satisfied"]["mean"]),
        "none_sat": pct(n0["satisfied"]["mean"]),
        "b_sat": pct(b["satisfied"]["mean"]),
        "p_zero": pct(p["zero_results"]["mean"]),
        "b_zero": pct(b["zero_results"]["mean"]),
        "none_zero": pct(n0["zero_results"]["mean"]),
        "p_wrong": f"{p['wrong']:.0f}",
        "b_wrong": f"{b['wrong']:.0f}",
        "t_wrong": f"{t['wrong']:.0f}",
        "auto_wrong": f"{ds['auto_confidence']['wrong']:.0f}",
        "auto_rev": eur(ds["auto_confidence"]["revenue_per_1k"]["mean"]),
        "b_minutes": f"{b['review_minutes']:.1f}",
        "vs_status_quo_rev": interval(cmp[baseline]["revenue_per_1k"], eur),
        "vs_status_quo_rev_pct": pct(cmp[baseline]["revenue_per_1k"]["mean"] / b["revenue_per_1k"]["mean"]),
        "vs_status_quo_sat": interval(cmp[baseline]["satisfied"], pts),
        "vs_none_rev": interval(cmp["no_synonyms"]["revenue_per_1k"], eur),
        "vs_none_zero": interval(cmp["no_synonyms"]["zero_results"], pts),
        "vs_typed_rev": interval(cmp["typed"]["revenue_per_1k"], eur),
        "vs_typed_sat": interval(cmp["typed"]["satisfied"], pts),
        "vs_two_way_rev": interval(cmp["replay_two_way"]["revenue_per_1k"], eur),
        "vs_typed_irr": pts(cmp["typed"]["top3_irrelevant"]["mean"]),
        "p_one_way": str(sum(x["kind"] == "one_way" for x in r["rules"][proposed])),
        "t_one_way": str(sum(x["kind"] == "one_way" for x in r["rules"]["typed"])),
        "o_one_way": str(sum(x["kind"] == "one_way" for x in r["rules"]["oracle"])),
        "min_gain": f"{pc['replay']['min_gain_per_1k']:g}",
        "captured": interval(r["oracle_gain_captured"], lambda x: f"{100 * x:.0f}%"),
        "train_candidates": str(r["training"]["candidates"]),
        "train_stores": str(r["training"]["stores"]),
    }
    if dev:
        dd = {d["name"]: d for d in dev["designs"]}
        v["dev_table"] = "\n".join(
            [
                "| | Dev | Held-out |",
                "|---|---:|---:|",
                f"| Pipeline revenue per 1,000 sessions | {eur(dd[proposed]['revenue_per_1k']['mean'])} | {eur(p['revenue_per_1k']['mean'])} |",
                f"| Merchant review revenue per 1,000 sessions | {eur(dd[baseline]['revenue_per_1k']['mean'])} | {eur(b['revenue_per_1k']['mean'])} |",
                f"| Pipeline wrong rules, all stores | {dd[proposed]['wrong']:.0f} | {p['wrong']:.0f} |",
                f"| Classifier alone, wrong rules | {dd['typed']['wrong']:.0f} | {t['wrong']:.0f} |",
                f"| Share of the oracle's gain reached | {100 * dev['oracle_gain_captured']['mean']:.0f}% | "
                f"{100 * r['oracle_gain_captured']['mean']:.0f}% |",
            ]
        )
    else:
        v["dev_table"] = ""
    return v


def render(template: str, values: dict[str, str]) -> str:
    def sub(m: re.Match[str]) -> str:
        key = m.group(1)
        if key not in values:
            raise KeyError(f"template variable {key} has no value")
        return values[key]

    return re.sub(r"\{\{(\w+)\}\}", sub, template)


def build() -> str:
    held = _load("heldout.json")
    dev = _load("dev.json")
    r = held or dev
    if r is None:
        raise SystemExit("run `ssp dev` first")
    claims = _load("claims-heldout.json") if held else None
    pc = config.pipeline()
    out = repo_path("docs", "charts")
    out.mkdir(parents=True, exist_ok=True)
    label = "held-out" if held else "dev"
    (out / "revenue.svg").write_text(
        charts.revenue_bars(
            r["designs"], pc["proposed"], pc["baseline"], f"Revenue per 1,000 search sessions, {label} stores"
        )
    )
    (out / "wrong.svg").write_text(
        charts.wrong_vs_revenue(
            r["designs"], pc["proposed"], pc["baseline"], f"Revenue against wrong rules, {label} stores"
        )
    )
    text = render(repo_path("docs", "README.template.md").read_text(), variables(r, dev if held else None, claims))
    repo_path("README.md").write_text(text)
    return text
