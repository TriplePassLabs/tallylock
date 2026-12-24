### TallyLock: no case passed or failed in any of the 5 runs that finished, so the check fails

The eval got no answer or no score there. That can be the key, the service, a version that stops at these cases, or a pass rule in the lock that asks for another score. In 1 of 6 runs, the results file `.latest_run_full.json` was missing, was older than the run, or could not be read.

Next: open the log of this check. It holds what your eval printed. Repair it and push again, or run the workflow again if it was an outage.

<details><summary>More: the commits and the receipt</summary>

The candidate: plan d1dbbd38 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
