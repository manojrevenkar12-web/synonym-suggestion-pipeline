# Held-out log

The held-out stores (seed 977, 12 stores) are run once, after the claims in `configs/claims.yml` are
committed. This file records that run.

## 2026-12-09

- Claims committed in `6f5a6e5` before the run; `results/heldout.lock` records that commit and a hash of
  `results/heldout.json`.
- Command: `ssp heldout --workers 2`. Nothing in `configs/` or `src/` changed between the commit and the run.
- **10 of 11 claims hold.**
- **`no-wrong-rules` fails**: the pipeline shipped 3 wrong rules across the 12 held-out stores; the claim
  allowed at most 2. On dev it shipped none. Merchant review shipped 19 and the classifier alone 14 on the
  same stores, so the gate still removes most wrong rules, but not all. The summary keeps rules for store 0
  only, which has none of the three, so they are not identified here. Finding them means re-running
  held-out stores, which would turn them into dev stores; the next study needs new held-out seeds.
- Revenue per 1,000 sessions against merchant review: +€6,713 (95% interval +€5,265 to +€8,232), lower
  than dev's +€9,517 but above the pre-registered +€2,000.
- Share of the oracle's gain reached: 97% (89% to 105%), against 100% on dev.
- One-way rules: the pipeline again ships none as one-way on store 0 (11 two-way, 14 alternative); see the
  weak spot in the README.

No claim, threshold or setting is changed after this run.
