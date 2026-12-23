# Comparison vectors for the noise rule (0.3, spec Part 1)

`tallylock compare BASELINE CANDIDATE --claims` with the default `--rule noise`. Written by `tests/vectors/make_noise_vectors.py`; `tests/test_gate_noise.py` checks every case and byte-identical regeneration. The 0.2 rule keeps its own vectors in `tests/vectors/compare/`.

Each case folder holds `baseline.tallylock.json`, `candidate.tallylock.json` and `expected.json`, the whole `tallylock.claim-compare.v2` result:

| Field | Meaning |
|---|---|
| `reason` | null, or the first failing precondition: `not_valid`, `no_lock`, `different_lock`, `forked_ledger` (both files hold the same plan and the baseline's ledger is not the start of the candidate's). The gate adds `different_command`, `different_setup`, `setup_unreadable` and `scores_too_long` for plain scores |
| `same_plan` | both files hold the same plan, so the candidate's runs are only those after the baseline's last ledger line (N-1) |
| `baseline`, `candidate` | runs, completed and failed in the whole file; `compared` is the number of completed candidate runs that count |
| `min_detectable` | the power floor that was used (N-8a) |
| `pass_rate`, `cost`, `interventions` | the claim objects of `tests/vectors/noise/README.md`; null when the lock does not enable the claim; `{state: not_comparable}` when a precondition failed |
| `runs_disagree` in a claim | as there, but `runs` holds attempt numbers: `baseline-run-far-below-after-a-failed-run` names attempt 3, the second completed run |
| `no_result` in `pass_rate` and `interventions` | only when some cases have a result in at least one baseline run and in no candidate run: `count` of them, `broken`, how many are among the broken cases, and `cases`, those that `broken`, `fell`, `rose` or `fixed` name. The texts of the gate and of `compare --claims` mark these names |
| `errored` in `pass_rate` and `interventions` | the same for cases with an error in some candidate runs and no result in the others, if there are any. A case that no baseline run answered either is not counted |
| `errored` in `fixed` | the same as `no_result` there, for cases with an error in some baseline runs and no result in the others, if there are any |
| `dataset_changed` | only when both plans recorded the digest of a dataset file and the two differ: `true`. It changes no answer |
| `error_results` | only when a compared run holds an error: for `baseline` and `candidate` the number of `errors` among the `results`, missing ones left out |
| `no_result` in `fixed` | only when no baseline run has a result for some of the fixed cases: `count` of them, and `cases`, those that `fixed` names. The texts list them apart |
| `score`, `setup` | null here; the gate fills them for plans without a lock |

The command exits 3 when a claim is `worse`, `unknown` or `not_comparable`, else 0.
