# 4. Serve the set from a small Go service, held to the Python engine by parity tests

## Context
The pipeline is a batch job; query expansion is on the hot path of every search.

## Decision
A Go service (standard library only) loads the exported rule file, validates it whole, and swaps it in
atomically on reload. It exposes `/v1/expand`, `/v1/search` (with a catalog), `/v1/synonyms`,
`/v1/reload`, `/healthz` and Prometheus `/metrics`. `ssp export` writes queries with the Python engine's
results; `go test` fails if the Go engine returns anything different.

## Consequences
Any change to expansion or ranking semantics is made in both engines in one commit, or CI fails.
