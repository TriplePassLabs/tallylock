### TallyLock: not compared, so the check fails

- Fails the check: 2 of the 7 runs of this version failed, and none may fail. In 2 of 7 runs, the results file `.latest_run_full.json` was missing, was older than the run, or could not be read. If that was an outage, run the workflow again.
- Fails the check: The lock changed since the baseline \(1 case is gone\), so nothing was compared. That can hide a drop, so a person has to decide.

Case that is gone since the baseline (1):

- `case-016`

Your 15 cases ran 5 times: 100.0% passed.

If the change of the lock is meant, accept this lock and no other. For that, add this line:

```yaml
on-lock-change: accept:92c05f36da08062d92f0cf7d43958041d24dd5c37dacbc2224b2fd371cbc0e85
```

The line can stay in the file: it accepts this lock only, also later. Or let somebody who may bypass the check merge it. The next run of the base branch then records the new baseline.

To let 2 failed runs pass, add this line:

```yaml
max-failed-runs: 2
```

Then up to 2 failed runs pass in every later pull request too.

<details><summary>More: the commits and the receipt</summary>

Before (the baseline): the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan a48e3984 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
