### TallyLock: no results from any of the 5 runs, so the check fails

In 5 of 5 runs, the command ended with exit code 1.

An eval that prints its score must end with exit code 0, also when cases fail.

Next: open the log of this check. It says what was wrong in each run that it made. These runs stay in the stored record when the workflow runs again, so repair it and make a new commit.

<details><summary>More: the commits and the receipt</summary>

The candidate: plan 68447c3a at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
