### TallyLock: only 2 of the 5 runs gave results, so the check fails

An answer needs at least 3 runs with results on each side. In 3 of 5 runs, the results file `.latest_run_full.json` was missing, was older than the run, or could not be read.

Next: open the log of this check. It says for each run what was wrong. Repair it and push again, or run the workflow again if it was an outage.

- Warning: There is no receipt recorded by this repository's own run on main for this gate, so nothing was compared.

<details><summary>More: the commits and the receipt</summary>

The candidate: plan 3602af60 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
