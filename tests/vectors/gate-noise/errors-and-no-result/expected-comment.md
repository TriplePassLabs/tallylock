### TallyLock: the cost is not known, so the check fails

The cost per finished task could not be compared: the cost before is only a lower bound, because some tasks have no recorded cost.

The human intervention rate went from 5.3% to 8.0%, and this check cannot tell that from noise: with nothing changed, a rise this large shows up as often as 20 times in 100.

The pass rate rose from 85.3% to 86.7%, more than noise explains.

Possibly broken case (1). It passed all 5 runs before and none of the 5 runs now, which chance can do with this many runs:

- `case-002`: only errors or no result now

Case that now always needs a human (1). It needed one in all 5 runs now and in none of the 5 runs before, which chance can do with this many runs:

- `case-005`: no result now

2 cases passed none of the 5 runs before and all 5 runs now: `case-001` (only errors or no result before) and `case-006`.

Passed none of the 5 runs before and none of the 5 runs now: `case-004` and `case-005`.

1 case has no result now. Did you take it out on purpose? Then look first whether anything else got worse, because a new lock would hide that. After that, run your eval once, write a new lock with these commands, and commit it in this pull request:

```sh
pipx install --force 'tallylock==0.0.0'
tallylock lock new --replace --profile 'deepeval-test-run-v1' --cases-from 'RESULTS_FILE' --name 'golden set' --pass-rule 'PASS_RULE_FILE' --cost 'COST_FILE' --interventions 'INTERVENTIONS_FILE' --out 'LOCK_FILE'
```

Put your own values in place of `RESULTS_FILE`, `PASS_RULE_FILE`, `COST_FILE`, `INTERVENTIONS_FILE` and `LOCK_FILE`. The second command says which cases are gone and which are new. Look at those that are gone: after a run that stopped halfway, a new lock would lose the rest. Without pipx, `uv tool install` works as well, or `pip install` in a virtual environment.

A second step follows, and it fits into the same commit: nothing can be compared with the old lock then, so the next check fails until the new lock is accepted. For that, add this line:

```yaml
on-lock-change: accept:DIGEST
```

The second command prints this line with the digest of the new lock in place of `DIGEST`.

A drop of the pass rate of less than 6.7 points can look like noise when it is spread over many cases. A rise of the human intervention rate of less than 10.0 points can look like noise when it is spread over many cases.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | better | 85.3% | 86.7% |
| cost per finished task | unknown | at least 0.001109 | at least 0.001061 |
| human help | unclear | 5.3% | 8.0% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 30 cases each.

7 of 142 results before are errors and count as failed. 8 of 138 results now are errors and count as failed.

1 case had no result in any of the 5 runs before and needed a human in none of the 5 runs now.

Other cases that moved. One case alone can move by chance.

Passed less often:

- `case-003`: 3 of 5 runs before, 0 of 5 now (only errors or no result)

Needed a human more often:

- `case-003`: 0 of 5 runs before, 4 of 5 now (only errors or no result)
- `case-002`: 0 of 5 runs before, 3 of 5 now (only errors or no result)

Needed a human less often:

- `case-001`: 3 of 5 runs before, 0 of 5 now

This check would usually notice if 2 cases broke, out of the 25 that passed all 5 runs before, or if 2 cases needed a human in all 5 runs now, out of the 28 that needed none in the 5 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan d291afba at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
