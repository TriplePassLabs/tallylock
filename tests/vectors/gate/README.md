# Release gate vectors (0.2 step 3, spec 9.1)

Python only: `tallylock gate` (Part 5, `tallylock.release-gate.v1`), the release policy around the unchanged Part 4
comparison. Written by `tests/vectors/make_gate_vectors.py` with no clock and no network, so running it again gives
byte-identical files; `tests/test_gate.py` checks that and every case through the real command line.

These are the 0.2 cases. Since 0.3 the noise rule is the default, so every case here runs with `--rule exact` added to
its `args.json`. The cases of the noise rule are in `tests/vectors/gate-noise/`.

Each case folder holds:

| File | Meaning |
|---|---|
| `candidate.tallylock.json` | the candidate receipt file (exact bytes) |
| `baseline.tallylock.json` | the baseline receipt file; absent in the no-baseline and record-only cases |
| `anchor.tallylock.json` | the anchor receipt file of the `anchor-*` cases (G-17) |
| `args.json` | the arguments after `tallylock gate`, in order; a value that starts with `./` names a file of the case folder |
| `context.json` | the declared `--context` object (R-T2) |
| `releases.json` | the `--releases` list of B-1, newest first |
| `earlier-plans.json` | the `--earlier-plans` list of 6.1 step 6 |
| `store/` | the restored ledger store passed as `--store`: `.tallylock/plans/<plan_id>/` with `gates/` reports |
| `expected.json` | see below |
| `expected-summary.md` | when `args.json` asks for `--summary-md`: the exact summary bytes (G-S1 to G-S3) |

`roots/` holds the synthetic RFC 3161 root of these vectors. Every case runs with it in place of the pinned roots,
so the candidate tokens give the time row `checked` (G-4). The real 0.2.0b1 receipt of the
`baseline-written-by-0.2.0b1` case is `tests/fixtures/receipts/deepeval-0.2.0b1.tallylock.json`.

## expected.json

| Field | Meaning |
|---|---|
| `verdict` | `pass`, `blocked` or `recorded` |
| `code` | the exit code: 0 pass or recorded, 3 blocked |
| `reasons` | every reason in report order (G order), each `{code, severity, claim}`; `severity` is `block`, `warn` or `note`; `claim` is null or `pass_rate`, `cost`, `interventions` |
| `claims` | `pass_rate`, `cost`, `interventions`: `worse`, `not_worse`, `unknown`, `not_comparable`, `not_compared` or `disabled` |
| `no_baseline` | present when G-8 ran: `first_adoption`, `not_found` or `not_requested` |
| `earlier_plans` | present when G-18 listed plans: `{count, blocked, lock_differs}`, `lock_differs` one flag per plan in list order |
| `anchor_claims` | present when an anchor was given: the claim states of the anchor comparison |

The reason sentences (`detail`) are fixed English and are not part of `expected.json`, except through the summary
cases.

## Choices this corpus pins

- A claim state is `not_compared` whenever G-11 did not give it (record mode, no baseline, a failed G-1 or G-9, a
  lock change), and `disabled` when the candidate's lock does not enable the claim.
- `identical_case_results` from the candidate's own report is added once, in the baseline comparison (G-15), not
  again for the anchor.
- With the same plan on both sides (`same_plan`), attempt k of the candidate is the same attempt as attempt k of the
  baseline, so it is neither a replayed export (G-14) nor an identical attempt (G-15).
- The anchor blocks with `anchor_wrong_commit` unless both `--anchor-commit` equals the anchor plan's head and
  `--anchor-ancestor` says the caller checked that the anchor commit is an ancestor of the candidate commit.
- An earlier plan (G-18) counts as blocked only when one of its recomputed claims is `worse` or its newest stored
  gate report says `blocked`; a plan under another lock only by its stored report.
