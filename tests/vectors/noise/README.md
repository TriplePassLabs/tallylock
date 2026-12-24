# Noise rule vectors (0.3, spec Part 1 and 2.1)

The rule alone: per-run results in, one claim of `tallylock.claim-compare.v2` with all its evidence out. No receipt files. A second implementation can be checked against these files and nothing else. Written by `tests/vectors/make_noise_vectors.py` with fixed seeds, no clock and no network, so running it again gives byte-identical files; `tests/test_gate_noise.py` checks that. `tests/test_noise.py` checks the same rule against a brute-force reference that shares no code with it.

`tests/vectors/compare-noise/` has two receipt files for each case, and in `expected.json` the comparison of them. `tallylock compare --claims` adds what it knows of failed runs, and says nothing of the claims when a side gave mostly errors.

Each file is a JSON array of cases `{name, baseline, candidate, ..., expected}`. `expected` is the whole claim object, apart from `random.json`. Every key is always present.

| File | `baseline` and `candidate` | Other inputs |
|---|---|---|
| `pass_rate.json` | one string per completed run, one character per case: `1` the case passed, `0` it did not (failed, error or missing) | `case_ids` in the same order, `tolerance`, `min_detectable` |
| `interventions.json` | the same, with `1` for a case that needed a human or is missing | `cases`, `case_ids`, `tolerance`, `min_detectable` |
| `cost.json` | one object per completed run: `cost_usd` (decimal string, the known cost), `finished` (tasks), `unknown` (tasks with unknown cost, missing ones included) | `tolerance`, a share of the baseline |
| `score.json` | one exact fraction per scored run | `direction`, `tolerance`, `min_detectable` |
| `random.json` | 400 small random tables, many with bad baseline runs: the same strings, and `claim` says which of the two claims they are. `expected` holds only `state`, `better`, `p`, `run_guard`, `half_width`, `half_width_4x`, `would_notice`, the number of `broken` cases and `runs_disagree` | `tolerance`, `min_detectable` |
| `constants.json` | not cases: the levels, `z` at 2.5% and 0.5%, the t table, the work bound and the other fixed numbers | |

## Values

- A fraction is text in lowest terms: `17/20`, or `1` when it is whole. `tolerance` and `min_detectable` are echoed as given.
- `runs` counts completed runs (scored runs for `score`). `observed` is the headline of each side: the mean over the runs, or for a cost the known total over all finished tasks. `worse_by` is how far the candidate moved the wrong way; it is negative when it improved. `worst` is the worst single run; a cost is `unbounded` when a run finished nothing. A value that does not exist is null.
- `state` is `worse`, `unclear`, `not_worse` or `unknown`. `reason` is null unless the state is `unknown`: then `too_few_runs` (N-2, N-7, N-8a, C-3) or `cost_unknown` (unknown costs leave the claim unknown, N-7).
- `better` is A-6. It is true only when the state is `not_worse`.
- `causes` (pass rate and interventions, only when `worse`): `drop` when test D is significant and its guard agrees, `broken_cases` when test B is significant.
- `broken` holds test B and up to 50 case IDs in UTF-8 byte order, with the rest counted in `left_out`. `steady` is the number of cases that were good in every baseline run, the ones that could break. For the interventions a broken case needed a human in no baseline run and in every candidate run. `fixed` is the other way round and has no p.
- `fell` holds the cases that were good in a smaller share of the runs than before, without the broken ones: `count`, up to 50 of them in `cases` as `{case, baseline, candidate}`, and `left_out`. The largest fall of the share comes first, then UTF-8 byte order. `baseline` and `candidate` count the runs in which the case passed, or for the interventions those in which it needed a human. It decides nothing. It is null when a side has no runs.
- `rose` is the same for the cases that were good in a larger share of the runs, without the fixed ones, the largest rise first.
- `compared_runs` of a cost counts the runs that the Welch test compares: the usable ones, and for a candidate whose cost is a lower bound every run that finished a task.

`test` of `pass_rate` and `interventions` is test D: `level`, `p`, `significant` (the tail alone, without the guard), `method` (`exact` or `normal`), `informative_cases`, `run_guard` (`agrees`, also when it does so only without some of the candidate's lowest runs, at most half of them, `disagrees`, or `not_possible` under 3 runs on a side), `half_width`, `half_width_4x` and `would_notice`, the `c` of N-6a, or null.

`half_width` there is the smallest drop of the rate that test D calls more than chance when it is spread as thin as it can be: `d` cases that were good in every run lose one candidate run each. `d` is the smallest whole number with `E = d * nA / n > 1/2` and `(E - 1/2)^2 >= z^2 * (V0 + d * nA * nB / n^2)`, where `V0` is the variance of test D for the given runs, and the number is `d / (nB * k)` for `k` cases, 6 decimals, rounded up, or null when no `d` up to `nB * k` will do. The normal form is used also where the test counts exactly. `half_width_4x` is the same with `4 * V0`, `4 * nA` and `4 * nB`. Both are null under 3 runs on a side, and neither decides anything.

`runs_disagree` of `pass_rate` and `interventions` is null or the object behind the warning of that name. `{side: "candidate", runs: []}` is N-8b: the state is `unclear`, `test.significant` is true and `test.run_guard` is `disagrees`. `{side: "baseline", runs}` is N-8c: without these baseline runs the candidate would be worse. Here `runs` holds the places in `baseline`, counted from 1, in rising order. In the results for receipt files (`compare-noise/`, `gate-noise/`) they are attempt numbers.

`test` of `cost` and `score` is the Welch test: `level`, `p`, `significant`, `method` (`welch`), `df` (the table row used) and `half_width` (t times the standard error, 6 decimals, rounded up). The one of `score` also has `half_width_4x`, half of `half_width`, rounded up at the same decimal. With no variance on either side `p` and `df` are null, `half_width` is `0.000000` and any move the wrong way is significant. It is null when a side has fewer than 2 values.

`p` is the exact tail, rounded up to 4 decimals and never shown under `0.0001`. For the Welch test it is the tail of Student's t at the table row `df`. It is null for the normal form.

## Order of the decision

1. Fewer than 3 completed (scored) runs on a side: `unknown`, `too_few_runs`. The tests are still shown when both sides have a run.
2. Costs only. The baseline finished nothing or has unknown costs: `unknown`, `cost_unknown`. The candidate finished nothing: `worse`. Fewer than 3 usable baseline runs: `unknown`, `too_few_runs`. The candidate has unknown costs: every run that finished a task counts with its known cost; `worse` when at least 3 such runs are significantly dearer and the headline is beyond tolerance, else `unknown`, `cost_unknown`. Fewer than 3 usable candidate runs: `unknown`, `too_few_runs`.
3. A test is significant (test D only when its guard agrees) and the move is beyond tolerance: `worse`.
4. Pass rate and interventions only: baseline runs far below the others hide that the claim would be `worse` (N-8c): `unclear`, not `better`, with `runs_disagree`. This does not apply when step 6 would say `unknown`.
5. Better by A-6: `not_worse`, `better`.
6. The power floor is not met: `unknown`, `too_few_runs`. For the pass rate and the interventions that is `would_notice` null or over `ceil(k * max(min_detectable, tolerance))`, in whole cases and exact fractions (N-8a). For a cost it is a half width over `max(1/4, tolerance)` of the baseline headline, for a score one over the larger of the tolerance and `min_detectable` times the largest absolute score of the baseline (C-3).
7. The move is beyond tolerance: `unclear`, with `runs_disagree` when test D is significant. Otherwise `not_worse`.

## Choices these files pin

- `would_notice` is the smallest `c` from 1 to the number of cases for which test B, at the level of the claim, is significant with `c` broken cases among `J0 + c`. One more broken case never raises p, so the search may halve.
- For "better" the sides are swapped as a whole, in tests D, B and Welch. The guard may then leave out the baseline's lowest runs.
- The guard tries every number of left out runs from 0 to `floor(nB / 2)`, the lowest totals first. One of them is enough. `guard-leaves-out-one-of-six-only`, `guard-leaves-out-two-of-six-only` and `guard-leaves-out-no-more-than-half` pin this.
- The guard is at 2.5% in both claims.
- N-8c looks at the lowest baseline runs first, equal totals in the given order, and stops at the first number of runs that will do. A run stands apart at 0.5% in both claims. The claim's own levels decide whether the candidate would be worse, and two baseline runs are enough for that.
- The power floor of a cost is skipped when the baseline headline is 0. The power floor of a score is a share of the largest absolute score of the baseline, so a candidate cannot widen it. When every baseline score is 0 it is the tolerance.
- When the least common denominator of all scores of both sides has more than 8,192 bits, the claim is only `{"state": "not_comparable"}`: the exact mean may be too long to write down.
- The table holds 2.1098156 for 17 degrees of freedom at 2.5%. The 0.2 table holds 2.1098155, one last digit that was cut and not rounded. The 0.2 table is unchanged.
