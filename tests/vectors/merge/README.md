# merge-ledger vectors (0.2 step 3, spec 9.1)

Python only: `tallylock merge-ledger [--check] [--redact] --from DIR --into DIR` (S-3, S-7), the append-only merge
the release action uses to restore and to write its ledger store. Written by `tests/vectors/make_merge_vectors.py`
with no clock and no network, so running it again gives byte-identical files; `tests/test_ledger_store.py` checks
that and every case through the real command line.

Each case folder holds `from/` and `into/`, each a folder with `.tallylock/plans/<plan_id>/` as a work tree or a
ledger store branch holds it (`into/EMPTY` marks an empty one), `args.json` and `expected.json`. The runner merges
`from/` into a copy of `into/`, so the committed `into/` never changes.

## args.json

| Field | Meaning |
|---|---|
| `check` | pass `--check`: write nothing, and require every plan and file of `into/` to still be in `from/` |
| `redact` | pass `--redact`: store every newly stored attempt redacted |
| `check_after` | when true, the runner then runs `merge-ledger --check --from <merged copy> --into into/` |

## expected.json

| Field | Meaning |
|---|---|
| `code` | 0, or 3 for a conflict |
| `reason` | null, or `ledger_conflict` |
| `plans` | on success, one entry per plan of `from/`: `{plan_id, state, attempts_added, redacted}`; `state` is `added`, `appended` or `unchanged` |
| `into_after` | on success, the SHA-256 of every file of the merged copy by relative path |
| `kind`, `plan_id`, `path` | on a conflict: what failed (`from_invalid`, `into_invalid`, `ledger_not_prefix`, `manifest_changed`, `file_changed`, `file_missing`, `file_unexpected`, `plan_removed`, `redacted_into_full`, `unexpected_entry`), the plan, and the path inside the plan folder or null |
| `check_after` | the exit code of the follow-up check |

## Choices this corpus pins

- A redacted store attempt holds `manifest.json`, `result.json`, `records.jsonl`, its score file and
  `attempts/<id>/redacted.json` (`{format: "tallylock.redacted.v1", attempt_id, paths}`, the left-out paths sorted by
  UTF-8 bytes). It is written once, when the attempt is first stored.
- New attempts are stored redacted with `--redact`, or when the plan in `into/` already has a redacted attempt, so a
  full plan merged into a redacted store stays redacted.
- A redacted plan is refused only where `into/` holds the same plan in full; a redacted plan new to `into/` is copied
  as it is, which is how a work tree restores a redacted store.
- A changed manifest, a reordered ledger and a changed or deleted attempt file fail the ledger check of `from/`
  (`from_invalid`) before any comparison, because each one breaks the plan's own hashes.
- The plan's `run.lock` and each attempt's `.prove/` folder are local state: never copied and never compared.
  `.tallylock/staging` is outside the plans and never read.
