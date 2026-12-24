### TallyLock: most results are missing (70 of 80), so the check fails

The results file had no result for these cases. That can be a run that stopped early or ran only some of the cases.

Next: open the log of this check. It holds what your eval printed. Repair it and push again, or run the workflow again if it was an outage.

If the lock names other cases than this eval has, run your eval once, write a new lock with these commands, and commit it in this pull request:

```sh
pipx install --force 'tallylock==0.0.0'
tallylock lock new --replace --profile 'deepeval-test-run-v1' --cases-from 'RESULTS_FILE' --name 'golden set' --pass-rule 'PASS_RULE_FILE' --cost 'COST_FILE' --interventions 'INTERVENTIONS_FILE' --out 'LOCK_FILE'
```

Put your own values in place of `RESULTS_FILE`, `PASS_RULE_FILE`, `COST_FILE`, `INTERVENTIONS_FILE` and `LOCK_FILE`. The second command says which cases are gone and which are new. Look at those that are gone: after a run that stopped halfway, a new lock would lose the rest. Without pipx, `uv tool install` works as well, or `pip install` in a virtual environment.

When `main` has results with the old lock, a second step follows, and it fits into the same commit: nothing can be compared with the old lock then, so the next check fails until the new lock is accepted. For that, add this line:

```yaml
on-lock-change: accept:DIGEST
```

The second command prints this line with the digest of the new lock in place of `DIGEST`.

<details><summary>More: the commits and the receipt</summary>

The candidate: plan 3602af60 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
