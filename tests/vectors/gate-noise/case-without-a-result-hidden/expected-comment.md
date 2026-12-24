### TallyLock: no clear change overall, but 1 case has no result, and the check passes

1 of 20 cases passed all 5 runs before and none of the 5 runs now, more than chance explains. The pass rate did not fall, because other cases improved, so this is only a warning. Look at this case.

The cost per finished task could not be compared: the cost now is only a lower bound, because some tasks have no recorded cost.

Broken case (1). It passed all 5 runs before and none of the 5 runs now:

- `case-001`: no result now

1 case passed none of the 5 runs before and all 5 runs now: `case-002`.

1 case has no result now. Did you take it out on purpose? Then look first whether anything else got worse, because a new lock would hide that. After that, run your eval once, write a new lock with these commands, and commit it in this pull request:

```sh
pipx install --force 'tallylock==0.0.0'
tallylock lock new --replace --profile 'deepeval-test-run-v1' --cases-from 'RESULTS_FILE' --name 'golden set' --pass-rule 'PASS_RULE_FILE' --cost 'COST_FILE' --out 'LOCK_FILE'
```

Put your own values in place of `RESULTS_FILE`, `PASS_RULE_FILE`, `COST_FILE` and `LOCK_FILE`. The second command says which cases are gone and which are new. Look at those that are gone: after a run that stopped halfway, a new lock would lose the rest. Without pipx, `uv tool install` works as well, or `pip install` in a virtual environment.

A second step follows, and it fits into the same commit: nothing can be compared with the old lock then, so the next check fails until the new lock is accepted. For that, add this line:

```yaml
on-lock-change: accept:DIGEST
```

The second command prints this line with the digest of the new lock in place of `DIGEST`.

A drop of the pass rate of less than 9.0 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 3.3 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 95.0% | 95.0% |
| cost per finished task | unknown | 0.001053 | at least 0.001000 |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 20 cases each.

This check would usually notice if 1 case broke, out of the 19 that passed all 5 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 79b5cfde at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
