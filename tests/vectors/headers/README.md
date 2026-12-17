# Provider (online Bitcoin header) conformance vectors

These cases pin the online check a receipt verifier runs after "Check Bitcoin online" (spec
docs/roadmap/V0.2_STEP1B_PROOFS.md, Part 4 and 8.4): the 16-height and 303-header limits, the serial requests
to the two providers, and the acceptance checks. The Python function `tallylock.receipt.observe_online` (which
calls `tallylock.headers.observe` and `check`) is the reference.

Written by `tests/vectors/make_header_vectors.py` from recorded mainnet replies
(`tests/fixtures/headers/mainnet-replies.json`, `sample-replies.json`) and synthetic edits; it regenerates
byte for byte (`tests/test_vectors_1b.py`). Nothing here touches the network.

## Files per case

- `request.json`: `{heights, blocks_on_top, now}`, plus, only where a case needs test-only parameters,
  `difficulty` (a list of nBits that replaces the bundled table) and `pow_limit_bits` (compact bits whose
  target replaces the mainnet work limit). The page never sets these.
- `replies.json`: a map from full URL to the list of replies for that URL, served in order, one per request.
  A reply is `{"status", "body", "retry_after"}`, or `{"network_error": true}`. A reply may add `"elapsed"`:
  seconds the fake clock moves forward while that request runs. A request with no reply left is a test error.
- `evidence.json` instead of `replies.json`: saved provider evidence (`tallylock.provider-evidence.v1`) to
  check with `headers.check`, not saved mode; no request is made.
- `expected.json`: the result.

The harness clock starts at 0, the deadline is 120 seconds after the first clock read, and sleeping moves the
clock forward by the delay. `now` is the epoch for `observed_at`.

## expected.json

| Field | Meaning |
|---|---|
| `ok` | true when the check passed |
| `kind`, `code` | null and 0 when ok; else the failure kind of spec 7.2 and its exit code |
| `summary` | the provider summary of spec 4.4 A6 when ok, else null |
| `requests` | every requested URL, in order |
| `sleeps` | every retry delay in seconds, in order |
| `note`, `without_retry_after` | only in `retry-after-past-the-deadline`: Python reads `Retry-After` and fails with `wait_too_long`; the page cannot read that header cross-origin (Open question 13), so a browser verifier compares `without_retry_after`, the result with every `retry_after` set to null |

The request limit of spec 4.1 counts the headers of the ranges built with no tip, using the case's
`blocks_on_top` (100 on the page).
