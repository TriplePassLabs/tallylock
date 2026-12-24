### TallyLock: not enough runs, so the check fails

Too few runs to judge: 5 completed runs before and 0 now, and each side needs at least 3. Both sides are one plan, so only its later runs count as now. Record 5 runs of each version.

- Warning: The baseline and the candidate are the same plan 137cb9af: the plan is compared with its own longer ledger.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not enough runs | 90.7% | none |
| cost per finished task | not enough runs | 0.001103 | none |
| human help | not enough runs | 0.0% | none |

<details><summary>More: the runs, the commits, and the receipt</summary>

5 runs before and 0 now, with 30 cases each.

Before (the baseline): release `v1.3.0` at commit c0c0c0c0. Now (the candidate): plan 137cb9af at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
