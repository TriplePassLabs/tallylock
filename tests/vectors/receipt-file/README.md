# Receipt-file conformance vectors

These cases pin the behavior of `tallylock.receipt-file.v1` verifiers. The Python verifier
(`tallylock.receipt.verify_bytes`) is the reference. Any other verifier, such as the browser
page, must reproduce every `expected.json` field exactly from the same bytes.

The cases are written by `tests/vectors/make_receipt_vectors.py`. It uses fixed nonces, fixed
P-256 keys with RFC 6979 signatures, fixed times and no network, so running it again gives
byte-identical files. `tests/test_receipt.py` checks both that and every expected result.

The generator builds records, results, ledger lines and claims with the same Python code the
reference verifies with, and each `expected.json` is the reference's own verdict on its case. So
the vectors pin Python's behavior; they do not show that it is correct. The real cross-check is
the independent JavaScript verifier in `web/verify/`, which shares no code with the Python one and
must reproduce every case (`tests/js/vectors.test.mjs`), plus the differential fuzz
(`tests/js/fuzz_differential.mjs` with `tests/vectors/fuzz_compare.py`).

## Layout

Each case is one folder named for what it tests: `valid-...`, `invalid-...`, `unsupported-...`
or `claim-...`. A folder holds:

- `receipt.tallylock.json`: the file to verify, exact bytes. Some cases are deliberately not
  valid UTF-8 or not valid JSON, so read the bytes, not text.
- or `recipe.json`, for one case too large to commit: `{"base": CASE, "pad_spaces_to": N}`
  means "take the `receipt.tallylock.json` bytes of folder CASE and append ASCII spaces
  (0x20) until the file is exactly N bytes".
- `expected.json`: the result rows.

## expected.json

| Field | Meaning |
|---|---|
| `integrity` | `intact`, `broken` (exit 2 reasons) or `unsupported` (reasons `unsupported` and `too_large`, exit 4) |
| `reason` | the reason code of the first failing predicate, or null when intact |
| `stage` | the number (1 to 21) of that predicate in the ordered table in docs/PROTOCOL.md, or null |
| `exit_code` | 0 intact; 2 broken; 4 unsupported or too_large; 3 intact but the claim row is `mismatch` or `not_a_claim` |
| `claim` | null unless intact; then `match`, `mismatch`, `not_a_claim` or `no_claim` |
| `claim_fields` | for `mismatch`, the claim fields that differ, in the order best, runs, mean, half, completed, failed, unscored, plan, plan_number, ledger; otherwise empty |
| `completeness` | null unless intact; then the exact M-of-N sentence from docs/PROTOCOL.md |
| `attempts_in_file` | M, the number of ledger lines, or null unless intact |
| `max_attempts` | N, the plan's attempt count, or null unless intact |
| `recovered` | the `seq` of every recovered ledger line, in order; empty unless intact |

The Python report also names a `seq`, a `field` and a message for each failure. Those help
people find the problem; they are not compared across verifiers.

Proof rows (RFC 3161 and Bitcoin) are not part of these results. In 1A only `tallylock verify
FILE` checks them. Heads in these files carry a real pending OpenTimestamps proof and a token
from an explicitly synthetic test TSA, so the command reports the time row as rejected
(untrusted root) and the Bitcoin row as pending.

## Notes for an independent verifier

- Duplicate keys are compared after unescaping, so `"a"` and `"\u0061"` in one object are
  duplicates.
- A value's depth counts from the root at 0; object keys sit at the depth of their values.
  64 is accepted and 65 rejected, in the outer file and inside each embedded core.
- `invalid-json-outer-depth-64` passes the lexical stage and fails stage 3 (unknown field);
  `invalid-json-outer-depth-65` fails stage 2.
- Two size limits have no committed case because the files would be too large: an embedded
  plan or result over 8 MiB (stage 5 or 15) and an OTS proof over 16 MiB decoded (which cannot
  fit in a 16 MiB file). The Python tests cover the first.
