# 3. Replay every rule on logged clicks before it ships

## Context
A wrong synonym loses sales silently: the shopper sees results, just not the ones they wanted.
An online A/B test per rule is too slow for hundreds of candidates a month.

## Decision
For each candidate rule, estimate clicks gained per 1,000 searches offline: run the affected queries
through the engine with and without the rule, and score each result with a position-debiased
attractiveness (Beta prior). A product the rule brings in, never shown for that query, borrows its
attractiveness from products shown for both words, then from rewrite evidence, then from the prior.
Posterior draws and a bootstrap over queries give an interval; a rule ships only if its 90% lower
bound is above zero and its expected gain is at least `min_gain_per_1k`.

## Consequences
The gate is conservative: true synonyms with little traffic are left out (counted as "missed").
The position-bias curve must be measured once per index with a randomised-ranking experiment.
