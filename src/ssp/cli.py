"""Command line: run the study, check claims, build the README, export a synonym set.

ssp dev [--stores N]       run every design on the dev stores -> results/dev.json
ssp heldout                run once on the held-out stores (refuses a second run)
ssp claims                 check configs/claims.yml against the dev results (practice)
ssp readme                 regenerate README.md and docs/charts
ssp export                 learn on dev store 0, write the shipped synonym set and parity vectors for the Go service
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys

from ssp import config
from ssp.config import repo_path


def _write(name: str, data: object) -> str:
    path = repo_path("results", name)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=1, default=str)
    path.write_text(text)
    return text


def _web_copy(name: str, data: object) -> None:
    out = repo_path("web", "public", "data")
    out.mkdir(parents=True, exist_ok=True)
    (out / name).write_text(json.dumps(data, separators=(",", ":"), default=str))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ssp")
    sub = parser.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dev")
    d.add_argument("--stores", type=int)
    d.add_argument("--workers", type=int)
    h = sub.add_parser("heldout")
    h.add_argument("--workers", type=int)
    sub.add_parser("claims")
    sub.add_parser("readme")
    e = sub.add_parser("export")
    e.add_argument("--out", default="service/testdata")
    args = parser.parse_args(argv)

    if args.cmd == "dev":
        from ssp.lab.study import run_study

        res = run_study("dev", args.stores, workers=args.workers)
        name = "dev.json" if args.stores is None else "dev-sample.json"
        _write(name, res)
        if args.stores is None:
            _web_copy("dev.json", res)
        _print(res)
    elif args.cmd == "heldout":
        lock = repo_path("results", "heldout.lock")
        if lock.exists():
            print("The held-out stores have already been run once; see results/heldout.lock.", file=sys.stderr)
            return 2
        from ssp.lab.claims import as_dicts, evaluate
        from ssp.lab.study import run_study

        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=repo_path()
        ).stdout.strip()
        res = run_study("heldout", workers=args.workers)
        text = _write("heldout.json", res)
        _web_copy("heldout.json", res)
        claims = as_dicts(evaluate(res))
        _write("claims-heldout.json", claims)
        _web_copy("claims-heldout.json", claims)
        digest = hashlib.sha256(text.encode()).hexdigest()[:16]
        lock.write_text(f"claims_commit: {commit}\nresults_sha256_16: {digest}\n")
        _print(res)
        print(f"{sum(c['holds'] for c in claims)} of {len(claims)} claims hold")
    elif args.cmd == "claims":
        from ssp.lab.claims import as_dicts, evaluate

        res = json.loads(repo_path("results", "dev.json").read_text())
        out = as_dicts(evaluate(res))
        _write("claims-dev.json", out)
        for c in out:
            print(f"{'holds' if c['holds'] else 'FAILS'}  {c['id']}: {c['lhs']:.4g} vs {c['rhs']:.4g}")
        return 0 if all(c["holds"] for c in out) else 1
    elif args.cmd == "readme":
        from ssp.lab.readme import build

        build()
        print("README.md and docs/charts written")
    elif args.cmd == "export":
        from ssp.lab.export import export

        print(export(args.out))
    return 0


def _print(res: dict) -> None:
    for d in res["designs"]:
        print(
            f"{d['name']:18s} revenue/1k €{d['revenue_per_1k']['mean']:>9,.0f}  found {d['satisfied']['mean']:.3f}  "
            f"zero {d['zero_results']['mean']:.3f}  wrong {d['wrong']:.0f}"
        )
    print(f"oracle gain captured {res['oracle_gain_captured']['mean']:.2f}")
    _ = config


if __name__ == "__main__":
    raise SystemExit(main())
