# 2. Predict the synonym type, not just a confidence

## Context
Search platforms today suggest synonyms from query rewrites with a single confidence score and leave
the type to the merchant. A two-way rule for "jacket ⇒ parka" shows jackets to someone who asked for a
parka; a two-way rule for "nike / adidas" hides the brand the shopper typed.

## Decision
A gradient-boosted classifier predicts none, two-way, or one-way in either direction from rewrite
asymmetry, click behaviour before and after the rewrite, catalog co-occurrence and spelling similarity.
It is trained on other stores' past merchant decisions, with label noise to match real review quality.

## Consequences
The `replay_two_way` ablation measures what typing is worth. The classifier alone (`typed`) still ships
wrong rules, which is why the replay gate exists (ADR 3).
