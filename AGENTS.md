# AGENTS.md

How to work in this repository, for people and for coding agents (Claude Code reads this through
CLAUDE.md; Codex and Cursor read it directly).

## What this is

A query-understanding pipeline for keyword search: it mines synonym candidates from shoppers' query
rewrites, predicts each pair's synonym type, and replays every rule on logged clicks before it ships.
`src/ssp/pipeline` and `src/ssp/engine.py` are the product. `service/` is the Go service that serves
the shipped set. `src/ssp/store` is a simulated store whose true word relations are known.
`src/ssp/lab` runs the designs on the stores and scores them against that truth.

## Fast feedback

```bash
pip install -e ".[dev]"
ruff check src tests && ruff format --check src tests
pytest                                  # under a minute
ssp dev --stores 2                      # a quick study on two dev stores -> results/dev-sample.json
cd service && go vet ./... && go test -race ./...
cd web && pnpm install && pnpm test && pnpm build
```

## Invariants (do not break these)

1. **The pipeline never imports `ssp.store` or `ssp.lab`.** It sees what a search platform logs:
   queries, the results shown, clicks and purchases, with user ids and times. It never sees which
   words truly mean the same thing. `tests/test_invariants.py` enforces it.
2. **Designs share the shoppers.** Every random draw is keyed by (split, store, phase, session, step),
   so two designs face the same shoppers with the same intents. Compare designs paired, by store.
3. **Code decides what ships.** The classifier proposes a type; a rule ships only when the replay's
   lower bound on clicks gained is above zero and the expected gain clears `min_gain_per_1k`.
4. **One engine, two languages.** `src/ssp/engine.py` and `service/internal/synonyms` implement the same
   expansion and ranking. `ssp export` writes parity vectors; the Go test fails if any result differs.
5. **Settings live in config.** Thresholds, priors, review budgets and designs are in `configs/`.
6. **Generated files are generated.** `README.md`, `docs/charts/*`, `results/*.json`,
   `service/testdata/*` and `web/public/data/*` come from `ssp ...`. Edit `docs/README.template.md`.
7. **The held-out stores run once.** `ssp heldout` writes `results/heldout.lock` and refuses to run
   again. Claims in `configs/claims.yml` are committed before it; `docs/HELDOUT_LOG.md` records the run.

## Conventions

- Python 3.11+, type hints, `ruff`, `pytest`. Go 1.24, standard library only, `gofmt`, `go vet`.
- Small modules with one job; comments say why, not what.
- A synonym set is replaced whole or not at all: the Go service validates a file before swapping it in.
- The dashboard (`web/`) is feature-first (`src/features/*`), tokens in `src/shared/theme.css`, and
  every view has loading, error and empty states.
