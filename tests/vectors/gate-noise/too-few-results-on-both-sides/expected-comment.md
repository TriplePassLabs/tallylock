### TallyLock: only 1 of the 5 runs gave results, so the check fails

An answer needs at least 3 runs with results on each side, and there are 2 before and 1 now. In 3 of 5 runs now, the results file `.latest_run_full.json` was missing, was older than the run, or could not be read. In 1 of 5 runs now, the results file `.latest_run_full.json` did not pass its check (import_malformed_json). In 2 of 5 runs before, the results file `.latest_run_full.json` was missing, was older than the run, or could not be read. In 1 of 5 runs before, the results file `.latest_run_full.json` was missing, was older than the run, or could not be read, and the command ended with exit code 137.

Next: open the log of this check. It says for each run what was wrong. Repair it and push again, or run the workflow again if it was an outage.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not enough runs | 100.0% | 100.0% |
| cost per finished task | not enough runs | 0.001000 | 0.001000 |
| human help | not enough runs | 0.0% | 0.0% |

<details><summary>More: the runs, the commits, and the receipt</summary>

2 runs before and 1 now, with 16 cases each.

Before (the baseline): the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan 3602af60 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
