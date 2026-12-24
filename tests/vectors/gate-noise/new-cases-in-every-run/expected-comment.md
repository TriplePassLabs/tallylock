### TallyLock: no clear change, so the check passes, but 2 new cases are not in the lock

No average got worse.

No case broke. 15 of 16 cases passed all 5 runs before, and each of them passed all 5 runs now.

A drop of the pass rate of less than 8.8 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 2.9 points. A rise of the cost per finished task of less than 0.000064 USD can look like noise. A rise of the human intervention rate of less than 11.3 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 2.9 points.

- Warning: 2 cases in the results are not in the lock, so they were not compared. The log of this check says which.

To count the 2 cases that are not in the lock, run your eval once, write a new lock with these commands, and commit it in this pull request:

```sh
pipx install --force 'tallylock==0.0.0'
tallylock lock new --replace --profile 'deepeval-test-run-v1' --cases-from '.deepeval/.latest_run_full.json' --name 'golden set' --pass-rule 'PASS_RULE_FILE' --cost 'COST_FILE' --interventions 'INTERVENTIONS_FILE' --out 'evals/lock.json'
```

Put your own values in place of `PASS_RULE_FILE`, `COST_FILE` and `INTERVENTIONS_FILE`. The second command says which cases are gone and which are new. Look at those that are gone: after a run that stopped halfway, a new lock would lose the rest. Without pipx, `uv tool install` works as well, or `pip install` in a virtual environment.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 98.8% | 98.8% |
| cost per finished task | not worse | 0.001013 | 0.001013 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 16 cases each.

5 runs now gave the same results as a run before, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.

This check would usually notice if 1 case broke, out of the 15 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 16 that needed none in the 5 runs before.

Before (the baseline): the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan 3602af60 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
