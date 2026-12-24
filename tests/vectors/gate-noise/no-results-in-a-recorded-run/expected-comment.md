### TallyLock: no results from any of the 5 runs, so the check fails

In 5 of 5 runs, the results file `results.jsonl` was missing, was older than the run, or could not be read, and the command ended with exit code 127.

That file needs one line for each case, for example `{"case": "arith-1", "pass": true}`.

Next: open the log of this check. It says for each run what was wrong. Repair it and push again, or run the workflow again if it was an outage.

<details><summary>More: the commits and the receipt</summary>

The candidate: plan 8aa4c761 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
