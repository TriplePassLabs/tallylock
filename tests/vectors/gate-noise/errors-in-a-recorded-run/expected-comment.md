### TallyLock: every case ended in an error in all 3 runs, so the check fails

The eval got no answer or no score there. That can be the key, the service, a version that stops at these cases, or a pass rule in the lock that asks for another score.

Next: open the log of this check. It holds what your eval printed. These runs stay in the stored record when the workflow runs again, so repair it and make a new commit.

<details><summary>More: the commits and the receipt</summary>

The candidate: plan e647459e at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
