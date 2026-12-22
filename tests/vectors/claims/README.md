# Claim and import-row conformance vectors (0.2 step 2, spec 7.2)

These cases pin the import row (spec 5.1) and the three claim types (Part 3) of `tallylock verify FILE`. Python
(`tallylock.receipt.verify_bytes`) is the reference; the browser verifier must reproduce every `expected.json`
field from the same bytes. They are written by `tests/vectors/make_claim_vectors.py` with no clock and no
network, so running it again gives byte-identical files; `tests/test_claims.py` checks that and every case.

Each case folder holds `receipt.tallylock.json` (exact bytes) and `expected.json`.

## expected.json

Every field of `tests/vectors/receipt-file/README.md` (1A and 1B: `integrity`, `reason`, `stage`, `exit_code`,
`claim`, `claim_fields`, `completeness`, `attempts_in_file`, `max_attempts`, `recovered`, `proofs`), plus:

| Field | Meaning |
|---|---|
| `import` | `consistent`, `inconsistent`, `not_an_import_plan`, or null when integrity is not intact |
| `import_reason` | the first failing check's reason: `lock_invalid`, `case_results_missing`, `case_results_malformed`, `case_results_lock`, `case_results_aggregate`, `case_results_unexpected`, `case_results_source`, `case_results_duplicate_source`; else null |
| `import_seq` | the seq of that failure (null for I1 and when consistent) |
| `import_field` | the field of that failure (build note 17): a path inside the lock for I1 (`lock.set.name`, `lock.pass_rule.conditions`), inside the case results for I3 to I8 (`source`, `source.files`, `source.declared.run_ref`), or `score_artifact` for I2 and I7; null when consistent |
| `claim_segments` | one entry per claim segment, in order: `{segment, type, state, fields}`; `type` is `classic`, `pass_rate`, `cost` or `intervention`; `state` is `match`, `mismatch` or `not_checked`; `fields` names the fields that differ, in the order of the grammar's groups |
| `identical_case_results` | spec 5.3: `{seq, same_as}` for each completed attempt whose verdict, cost and interventions columns equal an earlier one's |
| `reimport` | `reimport-...` cases only: `{seq, state}` for each completed attempt when the importer runs again on the export bytes in the file; `state` is `matches`, `differs` or `not_re_derived` (the bytes are not in the file) |
| `reimport_exit_code` | `reimport-...` cases only: the exit code of `tallylock verify FILE --reimport` |

`claim_fields` keeps its 1A meaning (field names) when the claim is one classic line. For any other claim it lists
`{segment, field}` objects, every segment's differing fields in segment order.

## Rules this corpus pins where the spec leaves a choice

- Field names in `fields` are the grammar's group names, each compared on its own: `per` and `pernone`, `worst`
  and `wnone`, and the bound groups `pbound`, `wbound`, `tbound` (present or absent). So a claimed `none` against
  an actual number differs in both `per` and `pernone`.
- `plans` is never compared in a receipt file, so changing it still matches (`claim-*-plans`).
- A new segment on a plan without a lock differs only in `lock` (actual `none`). A cost segment on a lock whose
  `cost` is null differs only in `currency`; an intervention segment on a lock whose `interventions` is null
  differs only in `rule`.
- When the import row is `inconsistent`, the claim row is `not_checked` (every segment `not_checked`, no fields)
  and the exit code is 2. A claim that is one classic line is still checked.
- A claim set that breaks the fixed order (classic, pass rate, cost, intervention) or repeats a type is
  `not_a_claim`. A trailing ` | ` leaves a trailing space, so the claim field itself fails stage 20 (`malformed`).
- An attempt that was started and never recorded (`valid-attempt-never-recorded`, 0.3) is `aborted`, has a recovered
  ledger line, exit code -9, no streams and no files. The import row passes it over, and the classic line counts it as
  failed.
- Missing cases always count as unknown cost, whatever the cost column holds; the import row (I6) already requires
  their interventions to be null.
- I3 requires the case-results bytes to be canonical JSON (RFC 8785) of at most 1 MiB with exactly the fields of
  1.4; `importer` is text of 1 to 200 characters; `source.files[].path` is a nonempty string;
  `source.ignored_keys` is strictly increasing in UTF-8 byte order.
- I6's cost check is the unsigned decimal grammar of 1.3 with an integer part below 10^9, so `0.10` fails.
- I8 compares `source.files` with the attempt's `import-source` inventory entries in UTF-8 byte order of path.
- Text fields of the lock and the case results (`set.name`, `set.tool_ref`, condition `name`, `importer`,
  `source.declared`) follow the 1A text rule with no leading or trailing space. Matcher `key` and `equals` are 1 to
  200 scalar values. These and the rules above are the spec's Build notes (r3.1).
