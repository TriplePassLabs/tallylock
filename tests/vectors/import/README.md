# Importer conformance vectors

These cases pin the importers of `tallylock.imports` (the reference). The browser code runs them too, with importers
of its own, those of the last four profiles. The five profiles of 0.2 are in the step 2 spec (7.1), the three of 0.3
(`cases-jsonl-v1`, `inspect-log-v1` and `promptfoo-results-v1`) in `docs/roadmap/V0.3_IMPORT_PROFILES.md`, and
`deepeval-test-run-v2` in `docs/PROTOCOL.md`. One folder per profile, one folder per case:
`tests/vectors/import/<profile>/<case>/`.

They are written by `tests/vectors/make_import_vectors.py` from the case lists in
`tests/vectors/import_cases/<profile module>.py`, with no clock and no network, so running it again gives
byte-identical files. `tests/test_imports.py` checks that, every expected result, and determinism under
`PYTHONHASHSEED` 0 and 1.

## A case folder

| File | Meaning |
|---|---|
| `lock.json` | the lock, canonical JSON (for `lock-refused-...` cases a lock that fails the lock table) |
| `1-export.json` | the first input file, exact bytes (some cases are deliberately not valid JSON or UTF-8) |
| `2-spans.json`, `2-feedback.json`, `2-logs.json` | the optional second file of Phoenix, LangSmith and OpenTelemetry |
| `prior.json` | optional: the plan's earlier completed attempts, for the replay checks of R-11 |
| `recipe.json` | optional: expands one input file at test time, for cases too large to commit |
| `expected.json` | the result |
| `case-results.json` | for completed cases: the exact `tallylock.case-results.v1` bytes |

Input file names never reach `case-results.json`: its `source.files` paths are always `import/1-export.json`
and `import/2-...json` (spec 1.8).

### expected.json

| Field | Meaning |
|---|---|
| `outcome` | `completed`, `failed` (the import fails: a failed attempt), or `lock_refused` (the lock fails the lock table or its profile's Supports line; `lock new` exits 2) |
| `reason` | the reason code of spec 1.10 for `failed`, `lock_invalid` for `lock_refused`, else null |
| `case_results_sha256` | the SHA-256 of `case-results.json` for `completed`, else null |
| `field` | `lock_refused` only: the path of the first failing lock field (Python's wording; not compared) |

### prior.json

`{"files": [sha256, ...], "normalized": [sha256, ...], "run_refs": [text, ...]}`, each list optional, item k
standing for earlier completed attempt k + 1. `files` are the SHA-256 of each earlier attempt's first input file
(check 3). `normalized` are the SHA-256 of the normalized form of each earlier first file (check 12): the
command computes these by reading the earlier exports again from their receipts, so a vector states them
directly. `run_refs` are the earlier `source.declared.run_ref` values (check 12, for LangSmith, Braintrust, Inspect AI
and promptfoo only). A browser build that does not run checks 3 and 12 skips the cases whose expected reason is
`import_duplicate_export`.

### recipe.json

`{"file": NAME, "pad_spaces_to": N}` appends ASCII spaces to that input file until it is N bytes (a file over
64 MiB). `{"file": NAME, "expand": [MARKER, CHAR, COUNT]}` replaces MARKER in that file with COUNT copies of CHAR,
which may be more than one character (a line at or over 1 MiB, or more than a million lines).

## Case names

`pos-...` complete, `neg-...` fail with a reason code, `replay-...` exercise R-11, `paths-...` the fixed paths,
`lock-refused-...` the lock table. `pos-real-...` cases import the files under `tests/fixtures/imports/`; the
LangSmith and Braintrust ones are provisional (hand-built to the pinned schemas, not recorded). `cases-jsonl-v1` has no
tool behind it and so no `pos-real-...` case.

## Choices the step 2 spec leaves open (Python's reading)

- Check order 5 and 6: the top-level kind is checked first (an array, or an object), then the version markers,
  then every other shape rule, because another version's rows lack this version's required fields.
- Rows plus spans (check 7) counts every record, run, feedback entry, event, test case, span and log record.
- `ignored_keys` lists unknown top-level keys of rows only (Phoenix records, LangSmith root runs, Braintrust root
  events, DeepEval test cases, OpenTelemetry root spans), against each tool's own field list.
- Depth: every value has a depth, the root is 0, and a value at depth 129 fails check 4.
- Phoenix reads an AnyValue from its single non-null member; a member of the wrong JSON type is check 5.
- Phoenix `task_and_eval` cost adds each distinct trace named by an annotation; annotations with a null
  `trace_id` (human reviews) add nothing.
- LangSmith label value is `value` as written: null drops the item, any other non-string is `label_missing`.
- DeepEval `dataset_ref` is `datasetAlias@datasetVersion`, with an empty side when one is absent.
- A declared value (`run_ref`, `dataset_ref`) that is not text of 1 to 256 characters fails `import_bad_value`.
- A cost sum of 10^9 or more for one case fails `import_bad_cost`, like a single value.
- The five profiles of 0.2 write a decimal rounded to 28 significant digits, half to even (`...-31-digits` and the
  like; the three of 0.3 write every digit). TallyLock 0.2.0 gives the same result for every case of those five.
- More than 1,000,000 interventions on one case fails `import_too_large`, after check 11.
