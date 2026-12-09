# SKILLS.md

Repeatable tasks in this repository.

## Add word pairs to the simulated stores
1. Add them to the right pool in `configs/store.yml` (`two_way`, `one_way` as [broad, specific], or `substitute`).
2. Keep every word unique across pools; `tests/test_store.py` checks a word belongs to one pair.
3. Run `ssp dev --stores 2` and check `training.by_label` in the output.

## Add a design or an ablation
1. Add a line under `designs:` in `configs/pipeline.yml` that differs from `platform` in one switch.
2. If it needs new behaviour, read the switch in `src/ssp/pipeline/decide.py`; numbers go in config.
3. Run `ssp dev`; the paired comparison with `platform` appears under `comparisons`.

## Change the replay gate
1. Change `replay:` in `configs/pipeline.yml`.
2. Run `ssp dev` and compare wrong rules and revenue against the last committed `results/dev.json`.
3. Record why in a new ADR. Do not change it after the held-out run.

## Ship a new synonym set to the Go service
1. `ssp export` writes `service/testdata/rules.json`, the catalog and parity vectors.
2. `cd service && go test ./...` — parity must pass.
3. Copy the rules file to the volume the service reads (`QU_RULES`), then `POST /v1/reload` or send SIGHUP.
   A file that fails validation is refused and the current set stays live.

## Onboard a real index
1. Export a month of search logs: user, time, query, result ids shown, clicks with rank, purchases.
2. Map them to `SearchEvent` (`src/ssp/store/shoppers.py` defines the shape the pipeline reads).
3. Measure position bias once with a randomised-ranking experiment and set `replay.examine_decay`.
4. Train the type classifier on the merchant's past accept/reject decisions; start with `manual_review`
   as the live design and run `platform` in shadow until its shipped rules are reviewed.
