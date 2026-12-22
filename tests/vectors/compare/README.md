# Comparison vectors (0.2 step 2, spec 7.3)

Python only: `tallylock compare BASELINE CANDIDATE --claims` (Part 4, `tallylock.claim-compare.v1`), the comparison
step 3's release check will call. Written by `tests/vectors/make_compare_vectors.py` with no clock and no network;
`tests/test_claims.py` checks every case and byte-identical regeneration. Since 0.3 this rule is asked for with
`--rule exact`; the vectors of the noise rule are in `tests/vectors/compare-noise/`.

Each case folder holds `baseline.tallylock.json`, `candidate.tallylock.json` and `expected.json`:

| Field | Meaning |
|---|---|
| `pass_rate`, `cost`, `interventions` | `worse`, `not_worse`, `unknown` or `not_comparable`; null when the lock does not enable that claim |
| `reason` | null, or the first failing precondition: `not_valid`, `no_lock`, `different_lock` |
| `tests` | per claim, the two tests of Part 4: `mean`/`worst` (pass rate), `per`/`worst` (cost), `rate`/`worst` (interventions) |

Choices this corpus pins: when a precondition fails, all three claims are `not_comparable`; a side whose import row
is inconsistent, whose integrity is not intact, or whose proofs mismatch is `not_valid`; a plan without a lock is
`no_lock`. The command exits 0 when every claim is `not_worse` and 3 otherwise.
