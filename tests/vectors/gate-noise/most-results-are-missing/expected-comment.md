### TallyLock: most results are missing (70 of 80), so the check fails

The results file had no result for these cases. That can be a run that stopped early or ran only some of the cases. If the others were taken out of the eval or have another name now, write a new lock.

Next: open the log of this check. It holds what your eval printed. Repair it and push again, or run the workflow again if it was an outage.

<details><summary>More: the commits and the receipt</summary>

The candidate: plan 3602af60 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
