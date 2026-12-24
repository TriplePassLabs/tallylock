### TallyLock: no results from any of the 5 runs before, so the check fails

There is nothing to compare with. In 5 of 5 runs before, the results file `.latest_run_full.json` was missing, was older than the run, or could not be read.

Your 16 cases ran 5 times: 98.8% passed.

Next: record the baseline again, or compare with another one.

<details><summary>More: the commits and the receipt</summary>

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 3602af60 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
