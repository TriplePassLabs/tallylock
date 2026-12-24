### TallyLock: only 2 of the 5 runs gave results, so the check fails

An answer needs at least 3 runs with results on each side, and there are 5 before and 2 now. In 3 of 5 runs now, the results file `.latest_run_full.json` was missing, was older than the run, or could not be read.

Next: open the log of this check. It says for each run what was wrong. Repair it and push again, or run the workflow again if it was an outage.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not enough runs | 98.8% | 96.9% |
| cost per finished task | not enough runs | 0.001013 | 0.001032 |
| human help | not enough runs | 0.0% | 0.0% |

<details><summary>More: the runs, cases that moved, the commits, and the receipt</summary>

5 runs before and 2 now, with 16 cases each.

Cases that moved. One case alone can move by chance.

Passed less often:

- `case-016`: 4 of 5 runs before, 1 of 2 now

Before (the baseline): the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan 3602af60 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
