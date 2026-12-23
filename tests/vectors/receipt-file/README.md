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

## Proof rows (1B)

Since release 1B every `expected.json` also has `proofs`: the proof rows of `tallylock verify FILE`
offline (spec docs/roadmap/V0.2_STEP1B_PROOFS.md, Part 1 and 8.1). Heads in the 1A cases carry a real
pending OpenTimestamps proof and a token from an explicitly synthetic test TSA, so with the pinned roots
the time row is `not_verified` (the token is rejected as `untrusted`) and the Bitcoin row `pending`.

| Field of `proofs` | Meaning |
|---|---|
| `code` | the exit code with proofs checked (Part 1 and its precedence rule) |
| `time` | `{state, seq, tokens}`; `seq` is null unless the state names a head; `tokens` lists `{seq, state, time, signer, root_sha256, reason}` for every token checked, in head and array order (empty when not checked) |
| `bitcoin` | `{state, seq, checked_against, heads, providers}`; `heads` lists `{seq, state, height, confirmations, time}` per proof verified; `providers` is the online summary or null |
| `proof_mismatch_kind`, `proof_mismatch_seq` | `tsr_imprint`, `ots_digest` or `ots_unreadable` and the head, or null |
| `artifacts` | the report's artifacts row, or null when integrity failed |

Row texts are never compared. Optional files in a case folder:

- `roots/`: replaces the pinned TSA roots, as in `tests/vectors/rfc3161/README.md` (`roots/ROOTS` holds
  the count, then `1.der` and so on).
- `request.json` (`{"now": EPOCH}`) and `replies.json` (the format of `tests/vectors/headers/README.md`):
  the case is also checked online, with blocks on top 100, the recorded replies served in order and a fake
  clock. The result is `proofs_online`. `replies.json` may be `{}`: then any request is an error, which is
  how `budget-ots-ops-exceeded` shows that a budget stop sends nothing.

1B cases are named `proofs-...`, `budget-...` and `outputs-...`. Since 1B the `artifacts` row has
`other_checked`, and stage 18 checks `outputs` (PROTOCOL.md): `invalid-outputs-not-null` is now
`artifact_mismatch` at stage 18, not `unsupported`.
`proofs-sample-real` is the README sample receipt (`tests/fixtures/receipts/de3de50a.tallylock.json`, the
0.2.0a1 board build) with the provider replies recorded on 2026-12-16
(`tests/fixtures/headers/sample-replies.json`).

Since 0.3.2 an online check that would need too many blocks leaves older heads out (PROTOCOL.md, "The online Bitcoin
check"). `proofs-ots-walk-...` are the five heads of that sample without their RFC 3161 tokens. Made-up blocks stand beside
the real ones in some proofs. They are above the recorded tip, so they count against the limits and nothing asks for them,
and a real proof still decides its head. `replies.json` is `{}` where the check fails or stops before the first request.

Since 0.3 a token that is damaged or not genuine makes `code` at least 3, also beside a good one:
`proofs-time-malformed-beside-a-good-token`, `proofs-time-digest-beside-a-good-token` and the two older
cases with a broken signature. `untrusted` and `unsupported` do not count
(`proofs-time-untrusted-beside-a-good-token`).

The budget cases are large on purpose. `budget-time-signature-exceeded` holds 130 tokens on 17 heads;
each token's pool is its own signer and 31 CA certificates named as the signer's issuer that did not sign
it, so each token costs 32 counted checks and the budget stops at the 126th. `budget-ots-bytes-*` hold one
proof of 65 branches whose ops each read 4,096 bytes (16,384 ops read exactly 64 MiB at the limit).
`budget-ots-ops-*` hold 11 proofs of 91,000 cheap ops (the last 90,000 at the limit, 1,000,000 in all);
the spec's "100,000 ops each" cannot fit the 100,000-item limit per proof.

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
