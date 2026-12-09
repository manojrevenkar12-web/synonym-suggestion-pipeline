# 1. Measure on simulated stores whose synonyms are known

## Context
Whether a synonym is right depends on the store: "pants" means trousers in one catalog and underwear in
another. Real logs never say which rewrites were true synonyms, so a pipeline tuned on them cannot be
scored on rules it got wrong.

## Decision
Build stores from pools of two-way synonyms, one-way (broad ⇒ specific) pairs and substitutes. Shoppers
search with either word, click by position and relevance, and rewrite when unhappy; they also compare
substitutes, which produces rewrites that are not synonyms. Every design is scored on fresh traffic and
on each shipped rule against the truth (right, acceptable, wrong).

## Consequences
Numbers are only as real as the simulated shoppers. The README states this; the held-out stores use the
same pools with new seeds, so they test generalisation across stores, not across languages or verticals.
