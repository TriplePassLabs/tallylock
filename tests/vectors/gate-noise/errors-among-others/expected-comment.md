### TallyLock: worse, so the check fails

Warning: 18 of 145 results now are errors: the eval got no answer or no score there. They count as failed. Check the key, the service and its limits before you look at the cases.

The pass rate fell from 94.7% to 74.7%. That is more than noise: with nothing changed, a drop this large shows up at most 1 time in 10,000.

The cost per finished task rose from 0.001056 to at least 0.001294 USD. That is more than noise: with nothing changed, a rise this large shows up about 1 time in 10,000.

The human intervention rate rose from 2.7% to 8.7%. That is more than noise: with nothing changed, a rise this large shows up at most 49 times in 10,000.

Broken cases (5). They passed all 5 runs before and none of the 5 runs now:

- `case-001`: only errors or no result now
- `case-003`
- `case-004`
- `case-005`
- `case-009`: no result now

2 other cases passed less often than before.

Cases that now always need a human (2). They needed one in all 5 runs now and in none of the 5 runs before:

- `case-001`: only errors or no result now
- `case-009`: no result now

1 other case needed a human more often than before.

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

Passed none of the 5 runs before and none of the 5 runs now: `case-007`.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | worse | 94.7% | 74.7% |
| cost per finished task | worse | 0.001056 | at least 0.001294 |
| human help | worse | 2.7% | 8.7% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 30 cases each.

5 of 150 results before are errors and count as failed.

Other cases that moved. One case alone can move by chance.

Passed less often:

- `case-002`: 3 of 5 runs before, 0 of 5 now (only errors or no result)
- `case-006`: 4 of 5 runs before, 2 of 5 now

Needed a human more often:

- `case-002`: 0 of 5 runs before, 2 of 5 now (only errors or no result)

Needed a human less often:

- `case-010`: 4 of 5 runs before, 1 of 5 now

This check would usually notice if 1 case broke, out of the 27 that passed all 5 runs before, or if 2 cases needed a human in all 5 runs now, out of the 29 that needed none in the 5 runs before. A drop of the pass rate of less than 8.0 points can look like noise when it is spread over many cases. A rise of the cost per finished task of less than 0.000062 USD can look like noise. A rise of the human intervention rate of less than 9.4 points can look like noise when it is spread over many cases.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan d291afba at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
